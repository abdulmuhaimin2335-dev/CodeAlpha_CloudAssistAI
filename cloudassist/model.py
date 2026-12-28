"""Sparse retrieval engine. Train from examples once, then reuse for each message."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import isfinite, log, sqrt

from .evidence import goals, outside, resolve
from .language import normalize, words, Speller
from .context import Counterexamples, contextualize, fragment, mixed
from .boundaries import guard, prepare, clean_query

# Generic context should not overwhelm more diagnostic words.
_BACKGROUND = set("""
order bag parcel delivery pay support service customer when how what where
which why way details number before after during ordered normal standard policy
style instead out but receive no never not see yesterday yet give use take getting
allow send back through credit says shows keeps more different working new entered
employee request date things without find online check first latest today
go went going next business look place placed currently
weeks last since while make problem issue assistance far proof sent
""".split())
_FOCUS = set("""
hello thanks helpful cancel edit confirmation receipt tracking delivered international
destination postcode exchange refund cost free stock available restock failed damage
faulty break representative manager person escalate hours weekend stuck late
cash cod rupees upi cards contact steps eligible window credited email
""".split())


@dataclass(frozen=True)
class Settings:
    floor: float = 0.35
    gap: float = 0.025
    bigram: float = 0.5
    spelling: bool = True
    coverage: float = 0.5
    centroid: float = 0.
    character: float = 0.
    context: bool = False
    scope: bool = False
    negative: float = 0.
    evidence: float = 0.
    require_goal: bool = False
    resolve: bool = False

    def __post_init__(self):
        for value in (self.floor, self.gap, self.bigram, self.coverage, self.centroid, self.character, self.negative, self.evidence):
            if type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= 1:
                raise ValueError("Invalid scoring configuration")
        if any(type(flag) is not bool for flag in (self.spelling, self.context, self.scope, self.require_goal, self.resolve)):
            raise ValueError("Invalid feature flag")


@dataclass(frozen=True)
class Match:
    label: str | None
    score: float
    gap: float
    reason: str

    def decide(self, settings):
        if not self.label:
            return None, self.reason
        if self.score < settings.floor:
            return None, "fallback"
        if self.gap == 0 or self.gap < settings.gap:
            return None, "clarify"
        return self.label, "answer"


def features(tokens):
    return Counter(tokens + [a + " " + b for a, b in zip(tokens, tokens[1:])])


def vector(counts, idf, bigram):
    """Sublinear TF, smoothed IDF, configurable feature priors and L2 normalization."""
    weighted = {}
    for key, count in counts.items():
        if key in idf:
            weight = .32 if key in _BACKGROUND else 1.55 if key in _FOCUS else 1.
            if " " in key:
                weight = bigram
            if key in {"stuck", "late", "failed", "refund", "damage", "rupees", "eligible", "hours"}:
                weight = 2.4
            weighted[key] = weight * (1 + log(count)) * idf[key]
    norm = sqrt(sum(v * v for v in weighted.values()))
    return {key: val / norm for key, val in weighted.items() if val} if norm else {}


def unit(counts):
    length = sqrt(sum(x*x for x in counts.values()))
    return {key: value / length for key, value in counts.items()} if length else {}


def grams(tokens):
    """Within-word character trigrams with boundary markers."""
    for token in tokens:
        padded = "^" + token + "$"
        for i in range(len(padded) - 2):
            yield padded[i:i+3]


class Profiles:
    """One normalized TF-IDF vector per intent, with sparse lookup."""
    def __init__(self, groups):
        df = Counter(term for counts in groups.values() for term in counts)
        self.idf = {k: 1 + log((1 + len(groups)) / (1 + f)) for k, f in df.items()}
        self.index = defaultdict(list)
        for label, counts in groups.items():
            for term, weight in self.transform(counts).items():
                self.index[term].append((label, weight))

    def transform(self, counts):
        return unit({k: self.idf[k] * (1 + log(count)) for k, count in counts.items()
                     if k in self.idf})

    def scores(self, tokens):
        scores = Counter()
        for term, value in self.transform(Counter(grams(tokens))).items():
            for label, weight in self.index.get(term, ()):
                scores[label] += value * weight
        return scores


class Retriever:
    def __init__(self, training: dict, settings: Settings = Settings(), negatives: dict | None = None):
        if not isinstance(training, dict) or not training:
            raise ValueError("Expected labeled training examples")
        self.settings = settings
        self.labels, documents, seen = [], [], set()
        frequencies = Counter()
        char_counts = defaultdict(Counter)
        self.topics = defaultdict(set)
        for label, examples in training.items():
            if not isinstance(label, str) or not label.strip() or not isinstance(examples, list) or not examples:
                raise ValueError("Invalid label or pattern group")
            for text in examples:
                normal = normalize(text)
                tokens = prepare(words(normal))
                if settings.context:
                    tokens = contextualize(normal, tokens)
                if not tokens or normal in seen:
                    raise ValueError(f"Empty or duplicate pattern in {label}")
                seen.add(normal)
                self.labels.append(label)
                if settings.character:
                    char_counts[label].update(grams(tokens))
                doc = features(tokens)
                documents.append(doc)
                frequencies.update(doc.keys())
                for word in tokens:
                    self.topics[word].add(label)
        n = len(documents)
        self.idf = {term: 1 + log((n + 1) / (df + 1)) for term, df in frequencies.items()}
        self.postings = defaultdict(list)
        sums = defaultdict(Counter)
        for index, doc in enumerate(documents):
            for term, value in vector(doc, self.idf, settings.bigram).items():
                self.postings[term].append((index, value))
                if settings.centroid:
                    sums[self.labels[index]][term] += value
        self.centers = defaultdict(list)
        for label, counts in sums.items():
            for term, weight in unit(counts).items():
                self.centers[term].append((label, weight))
        self.characters = Profiles(char_counts) if char_counts else None
        if settings.negative and not negatives:
            raise ValueError("Missing scope training data")
        self.negatives = Counterexamples(training, negatives) if settings.negative else None
        self.speller = Speller(self.topics) if settings.spelling else None

    def rank(self, text: str) -> Match:
        normal = normalize(text)
        raw = words(normal)
        tokens = [self.speller.correct(t) for t in raw] if self.speller else raw
        tokens = clean_query(tokens)
        suggestions = set()
        if self.settings.evidence:
            if outside(normal):
                return Match(None, 0., 0., "fallback")
            suggestions = goals(normal, tokens)
            if self.settings.resolve:
                suggestions = resolve(normal, tokens, suggestions)
            if len(suggestions) > 1:
                return Match(None, 0., 0., "clarify")
            if not suggestions and self.settings.require_goal:
                vague = not tokens or fragment(normal, set(tokens)) or (
                    not set(tokens) & {"order", "parcel", "bag", "pay", "delivery"}
                    and len(tokens) < 5 and any(w in normal.split() for w in ("it", "my", "that", "this")))
                return Match(None, 0., 0., "clarify" if vague and normal else "fallback")
        if self.settings.scope and mixed(normal, set(tokens)):
            return Match(None, 0., 0., "clarify")
        if self.negatives:
            score, kind = self.negatives.nearest(raw)
            if score >= self.settings.negative:
                return Match(None, 0., 0., kind)
        if self.settings.scope and fragment(normal, set(tokens)):
            return Match(None, 0., 0., "clarify")
        tokens = prepare(tokens)
        if self.settings.context:
            tokens = contextualize(normal, tokens)
        known = set(tokens).intersection(self.topics)
        reason = guard(normal, set(tokens), known)
        if reason and (not suggestions or not known):
            return Match(None, 0., 0., reason)
        if suggestions:
            return self.score(tokens, known, suggestions)
        return self.score(tokens, known)

    def score(self, tokens: list[str], known: set[str], suggestions: set[str] | None = None) -> Match:
        query = vector(features(tokens), self.idf, self.settings.bigram)
        scores = defaultdict(float)
        for term, weight in query.items():
            for i, coordinate in self.postings.get(term, ()):
                scores[i] += weight * coordinate
        per_label = {}
        for i, score in scores.items():
            label = self.labels[i]
            per_label[label] = max(score, per_label.get(label, 0.))
        if self.centers:
            centers = Counter()
            for term, value in query.items():
                for label, weight in self.centers.get(term, ()):
                    centers[label] += value * weight
            for label in per_label:
                w = self.settings.centroid
                per_label[label] = (1 - w) * per_label[label] + w * centers[label]
        if self.characters:
            chars = self.characters.scores(tokens)
            for label in per_label:
                w = self.settings.character
                per_label[label] = (1 - w) * per_label[label] + w * chars[label]
        # Boost only a supported candidate that shares actual training features.
        if suggestions:
            w = self.settings.evidence
            for candidate, value in per_label.items():
                per_label[candidate] = (1 - w) * value + w * (candidate in suggestions)
            if self.settings.require_goal and not suggestions.intersection(per_label):
                return Match(None, 0., 0., "fallback")
        if not per_label:
            return Match(None, 0., 0., "fallback")
        ranked = sorted(per_label.items(), key=lambda pair: (-pair[1], pair[0]))
        label, top = ranked[0]
        runner = ranked[1][1] if len(ranked) > 1 else 0.
        # Cosine alone ignores unknown vocabulary. Discount poorly covered queries.
        evidence = max(1, len(known - _BACKGROUND))
        coverage = evidence / (evidence + len(set(tokens) - known))
        confidence = min(top, 1.) * (coverage ** self.settings.coverage)
        return Match(label, confidence, top - runner, "ranked")

    def classify(self, text: str) -> tuple[str | None, str]:
        return self.rank(text).decide(self.settings)
