"""Hand calculations, controlled experiment and private-file boundary tests."""
from dataclasses import asdict
import unittest
from unittest.mock import patch

from cloudassist import Assistant, Settings
from cloudassist.model import Match, Retriever
from evaluation import evaluate
from evaluation.bench import timing
from evaluation.candidates import build
from evaluation.datasets import HERE, read, development
from evaluation.metrics import interval, prediction, summary, reliability
from evaluation.tune import choose


class EvaluationTests(unittest.TestCase):
    def test_metrics_and_rejection_cost(self):
        cases = [("a", "a"), ("a", "b"), ("b", "fallback"), ("multi", "clarify"),
                 ("unsupported", "b"), ("ambiguous", "fallback")]
        outcomes = [(dict(id=str(i), label=x, typo=False), Match("a", .6, .2, "ranked"), y, .7)
                    for i,(x,y) in enumerate(cases)]
        s = summary(outcomes)
        self.assertAlmostEqual(s["accuracy"], 1/3)
        self.assertEqual(s["counts"]["wrong_intent"], 1)
        self.assertEqual(s["counts"]["unnecessary"], 1)
        self.assertAlmostEqual(s["fallback_precision"], 2/3)
        self.assertAlmostEqual(s["fallback_recall"], 2/3)
        self.assertEqual(s["ood_far"], 1)
        self.assertEqual(s["clarification_recall"], .5)
        self.assertEqual(s["clarification_precision"], 1)
        self.assertAlmostEqual(s["macro_f1"], 1/3)
        self.assertEqual(s["strict_accuracy"], 2/6)
        self.assertIsNone(s["typo_accuracy"])

    def test_wilson_and_reliability(self):
        self.assertIsNone(interval(0,0))
        self.assertAlmostEqual(interval(0,10)[1], .27754, places=4)
        hit = Match("x", .49, .2, "ranked")
        self.assertAlmostEqual(reliability([({"label":"x"}, hit)])[2], 2/3)
        self.assertEqual(reliability([]), [.5]*5)

    def test_percentile(self):
        result = timing([i * 1_000_000 for i in range(100, 0, -1)])
        self.assertEqual(result["median"], 50.5)
        self.assertEqual(result["p95"], 95)
        self.assertEqual(result["p99"], 99)

    def test_holdout_closed_on_verification_failure(self):
        with patch("evaluation.evaluate.verify", side_effect=ValueError), patch.object(
                evaluate.Path, "read_bytes") as reader:
            with self.assertRaises(ValueError):
                evaluate.run(evaluate.Path("unused"))
            reader.assert_not_called()

    def test_malformed_private_inputs(self):
        for data in (b"", b"x,y,z", b"author,group,label,typo,text\na,g,surprise,0,hi",
                     b"author,group,label,typo,text\na,g,greeting,0,"):
            with self.assertRaises(ValueError):
                evaluate.parse(data)

    def test_fixed_selection_matches_sweep(self):
        lock = evaluate.verify()
        model = Assistant().model
        study = read(HERE / "results/v3_final_study.json")["candidates"][lock["selected"]]
        rows = [(r,model.rank(r["text"])) for r in development()]
        self.assertEqual(choose(rows), (model.settings.floor, model.settings.gap))
        self.assertEqual(reliability(rows), study["probabilities"])
        self.assertEqual(lock["reliability"], study["probabilities"])
        for r, m in rows:
            intent, kind = m.decide(model.settings)
            self.assertEqual(intent or kind, prediction(m, model.settings.floor, model.settings.gap))

    def test_statistical_controls(self):
        for name in ("bayes", "bm25"):
            control = build(name)
            self.assertEqual(control.rank("What is your return policy?").label, "return_eligibility")
            self.assertIsNone(control.rank("ZZZZZ").label)

    def test_policy_boundaries(self):
        bot = Assistant()
        for text, intent in [
            ("I entered the wrong shipping address", "change_order"),
            ("My parcel is missing after delivery", "missing_parcel"),
            ("Is international shipping available?", "shipping_regions"),
            ("My payment failed", "payment_failed"),
            ("The zip is broken", "damaged_item"),
            ("Can I exchange my bag?", "exchange"),
            ("What is your return policy?", "return_eligibility"),
            ("How do I start a return?", "start_return"),
        ]:
            with self.subTest(topic=intent):
                self.assertEqual(bot.answer(text).intent, intent)
        for text in ("Where is my food delivery?", "Do you give a student discount?",
                     "What time is my train?", "How can I change my password?"):
            self.assertEqual(bot.answer(text).kind, "fallback")

    def test_candidate_routing_and_configuration(self):
        with self.assertRaises(ValueError):
            Retriever({"x":["abc"]},Settings(negative=.6))
        with self.assertRaises(ValueError):
            Settings(evidence=2)
        self.assertEqual(build("required_negative").rank("How can I join your mailing list").reason,
                         "fallback")
