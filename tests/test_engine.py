"""Offline model, policy, and data-boundary checks. No held-out predictions."""
import json
from math import log, sqrt
from unittest import TestCase
from unittest.mock import patch

from cloudassist import Assistant, Settings
from cloudassist.assistant import _unique, load, render
from cloudassist.language import normalize, words, one_edit, Speller
from cloudassist.model import Match, Retriever, features, vector
from evaluation.datasets import DATA, HERE, ROOT, audit, digest, read, development, training_rows, verify_data


class TextTests(TestCase):
    def test_normalization(self):
        self.assertEqual(normalize("  ＨＩ,\n I can’t! "), "hi i can not")
        self.assertIn("not", words(normalize("My parcel hasn't arrived.")))
        self.assertEqual(words(normalize("send it back")), ["return"])

    def test_bounds(self):
        self.assertEqual(len(normalize("x" * 500)), 500)
        for bad in ("", "   ", "a" * 501, "ß" * 251, "x\x00y", "\ud800", "y\u202ez"):
            with self.subTest(bad=repr(bad)), self.assertRaises(ValueError):
                normalize(bad)
        for bad in ([], 1, None, False):
            with self.assertRaises(TypeError):
                normalize(bad)

    def test_edit_distance_and_collisions(self):
        for typo in ("traking", "traciking", "tracjing", "trakcing"):
            self.assertTrue(one_edit(typo, "tracking"))
        self.assertFalse(one_edit("trikng", "tracking"))
        self.assertEqual(Speller(["games", "gates"]).correct("gapes"), "gapes")
        self.assertEqual(Speller(["cash"]).correct("wash"), "wash")


class RetrievalTests(TestCase):
    def test_weights_and_unit_length(self):
        counts = features(["red", "red", "blue"])
        self.assertEqual(counts["red blue"], 1)
        v = vector(counts, {"red": 1, "blue": 2, "red blue": 3}, .5)
        self.assertAlmostEqual(v["red"] / v["blue"], (1 + log(2)) / 2)
        self.assertAlmostEqual(v["red blue"] / v["blue"], .75)
        self.assertAlmostEqual(sum(x*x for x in v.values()), 1.)
        self.assertEqual(vector(counts, {}, .5), {})

    def test_idf_and_cosine(self):
        m = Retriever({"a": ["red blue"], "b": ["red green"]}, Settings(bigram=0))
        self.assertEqual(m.idf["red"], 1.)
        rare = 1 + log(3 / 2)
        self.assertAlmostEqual(m.idf["blue"], rare)
        self.assertAlmostEqual(m.rank("blue").score, rare / sqrt(1 + rare**2))
        self.assertEqual(m.classify("red"), (None, "clarify"))
        self.assertEqual(m.classify("zzzz"), (None, "fallback"))

    def test_runner_up_is_a_distinct_label(self):
        model = Retriever({"a": ["blue red", "blue green"], "b": ["purple"]})
        self.assertEqual(model.classify("blue"), ("a", "answer"))

    def test_gates(self):
        settings = Settings(floor=.4, gap=.1)
        for score, gap, kind in ((.4, .1, "answer"), (.399, .2, "fallback"), (.9, .099, "clarify")):
            self.assertEqual(Match("x", score, gap, "ranked").decide(settings)[1], kind)
        for value in (True, -1, float("nan"), 1.1):
            with self.assertRaises(ValueError):
                Settings(floor=value)

    def test_invalid_training_data(self):
        for bad in ({}, {"z": []}, {"x": ["?"]}, {"x": ["Hi"], "y": ["hi!!"]}, {"x": "hello"}):
            with self.assertRaises(ValueError):
                Retriever(bad)
        with self.assertRaises(ValueError):
            json.loads('{"x": 1, "x": 2}', object_pairs_hook=_unique)


class AssistantTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bot = Assistant()

    def test_runtime_reads_only_its_own_inputs(self):
        with patch("cloudassist.assistant.load", wraps=load) as loader:
            Assistant()
        self.assertEqual({c.args[0] for c in loader.call_args_list},
                         {"training.json", "settings.json", "responses.json", "policies.json"})
        self.assertNotIn("negatives.json", {c.args[0] for c in loader.call_args_list})

    def test_replies_and_intents(self):
        training = load("training.json")
        self.assertEqual(len(training), 22)
        self.assertEqual(len(self.bot.model.labels), 550)
        self.assertEqual(len(self.bot.replies), 24)
        for label, examples in training.items():
            with self.subTest(label=label):
                self.assertEqual(self.bot.answer(examples[0]).intent, label)
                self.assertNotIn("{", self.bot.replies[label])

    def test_policy(self):
        facts = {
            "shipping_cost": ("India", "₹79", "₹1,500"),
            "delivery_time": ("3–7 business days after dispatch",),
            "shipping_regions": ("India only",),
            "return_eligibility": ("Unused", "14 days"),
            "refund_time": ("5–7 business days after refund approval",),
            "payment_methods": ("cards and UPI", "INR"),
            "contact": ("help@foldwell.example", "fictional, unmonitored",
                        "Monday–Friday", "9 am–6 pm IST"),
            "track_order": ("can’t see individual orders",),
            "human_help": ("can’t connect",),
            "availability": ("don’t have live inventory",),
        }
        for label, fragments in facts.items():
            for value in fragments:
                self.assertIn(value, self.bot.replies[label])

    def test_invalid_templates(self):
        train, policy = load("training.json"), load("policies.json")
        for bad in ("", "{password}", "{fee.real}", "{fee!r}"):
            templates = load("responses.json")
            templates["fallback"] = bad
            with self.assertRaises(ValueError):
                render(train, templates, policy)
        with self.assertRaises(ValueError):
            render({}, load("responses.json"), policy)

    def test_short_phrases_and_typos(self):
        for question, intent in (("Where is my order?", "track_order"),
                                 ("What paymnt options are there?", "payment_methods"),
                                 ("What’s the normal shipping duration?", "delivery_time")):
            self.assertEqual(self.bot.answer(question).intent, intent)

    def test_safe_abstention(self):
        for q in ("???", "Can I buy a gift card?", "Who is the president of France?"):
            self.assertEqual(self.bot.answer(q).kind, "fallback")
        self.assertEqual(self.bot.answer("My parcel").kind, "clarify")
        self.assertEqual(self.bot.answer("Change it or cancel it?").kind, "clarify")

    def test_determinism_and_no_query_retention_in_index(self):
        m = self.bot.model
        before = (len(m.topics), len(m.postings), len(m.speller.index))
        first = self.bot.answer("What is your return policy?")
        for i in range(20):
            self.assertNotIn("private", self.bot.answer(f"<private-{i}>hello").reply)
        self.assertEqual(first, self.bot.answer("What is your return policy?"))
        self.assertEqual(before, (len(m.topics), len(m.postings), len(m.speller.index)))


class RevisionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bot = Assistant()

    def test_policy_files_unchanged(self):
        baseline = HERE / "baseline" / "cloudassist" / "data"
        self.assertEqual(digest(DATA / "policies.json"), digest(baseline / "policies.json"))
        self.assertEqual(load("responses.json")["answers"], read(baseline / "responses.json")["answers"])

    def test_domain_overlap(self):
        for text in ("I want to cancel my train ticket", "What time does the train arrive?",
                     "Can you track my lost mobile using its number?", "Can I buy a gift card?"):
            with self.subTest(text=text):
                self.assertIsNone(self.bot.answer(text).intent)

    def test_alternatives_and_distinct_requests(self):
        self.assertEqual(self.bot.answer("Do you take cards or UPI?").intent, "payment_methods")
        for text in ("Please track my order and tell me your returns policy",
                     "When are you open and how much is postage?", "Change it or cancel it?"):
            self.assertEqual(self.bot.answer(text).kind, "clarify")

    def test_different_stages_of_delivery(self):
        for text, label in [
            ("The courier gave me a date last week and I'm still waiting", "delayed_delivery"),
            ("Tracking is frozen at the depot, what do I do?", "delayed_delivery"),
            ("Where is my order?", "track_order"),
            ("Tracking shows delivered, no bag anywhere", "missing_parcel"),
            ("What’s the normal shipping duration?", "delivery_time"),
        ]:
            with self.subTest(label=label):
                self.assertEqual(self.bot.answer(text).intent, label)

    def test_character_profiles(self):
        from cloudassist.model import grams, Profiles
        from collections import Counter
        profiles = Profiles({"one": Counter(grams(["letter"])), "two": Counter(grams(["other"]))})
        self.assertAlmostEqual(profiles.scores(["letter"])["one"], 1.)
        self.assertGreater(profiles.scores(["lettar"])["one"], profiles.scores(["lettar"])["two"])
        self.assertEqual(profiles.scores(["zzz"]), {})

    def test_profile_weights_and_no_evidence(self):
        for field in ("character", "centroid"):
            with self.assertRaises(ValueError):
                Settings(**{field: 1.1})
        self.assertIsNone(self.bot.answer("Which option should I choose?").intent)
        self.assertEqual(self.bot.answer("x" * 500).kind, "fallback")


class SplitTests(TestCase):
    def test_hashes_and_cross_split_overlap(self):
        verify_data()
        self.assertFalse(audit())
        self.assertEqual(len(list(training_rows())), 598)
        self.assertEqual(len(list(development())), 272)

    def test_lexical_collisions(self):
        train = {tuple(words(normalize(r["text"]))) for r in training_rows()}
        for row in development():
            self.assertNotIn(tuple(words(normalize(row["text"]))), train)

    def test_no_group_is_split(self):
        folds = {}
        for row in development():
            group = row["id"].rsplit("/", 1)[0]
            self.assertEqual(folds.setdefault(group, row["fold"]), row["fold"])
        self.assertEqual(len(folds), 136)
