"""Development-only comparators. Common normalization, spelling, guard and labels."""
from collections import Counter, defaultdict
from dataclasses import replace
from math import exp, log

from cloudassist.assistant import load
from cloudassist.boundaries import prepare
from cloudassist.language import normalize, words
from cloudassist.model import Match, Retriever, Settings
from .datasets import ROOT, read

ARCHIVE = ROOT / "archive" / "v2" / "cloudassist" / "data"
V2 = Settings(**read(ARCHIVE / "settings.json"))
SCOPE = replace(V2, scope=True)
HYBRID = replace(SCOPE, context=True)
FULL = replace(HYBRID, negative=.64)
CONFIGS = {
    "v2": V2,
    "expanded": V2,
    "word": replace(V2, character=0),
    "no_centroid": replace(V2, centroid=0),
    "no_spelling": replace(V2, spelling=False),
    "bm25": replace(V2, centroid=0, character=0),
    "bayes": replace(V2, centroid=0, character=0),
    "scope": SCOPE,
    "context_only": replace(V2, context=True),
    "hybrid": HYBRID,
    "hybrid_word": replace(HYBRID, character=0),
    "negative_only": replace(V2, negative=.64),
    "full": FULL,
    "full_word": replace(FULL, character=0),
    "consensus": FULL,
    "soft": replace(V2, evidence=.48),
    "required": replace(V2, evidence=.48, require_goal=True),
    "required_word": replace(V2, evidence=.48, require_goal=True, character=0),
    "required_no_spell": replace(V2, evidence=.48, require_goal=True, spelling=False),
    "required_negative": replace(V2, evidence=.48, require_goal=True, negative=.64),
    "required_scope": replace(SCOPE, evidence=.48, require_goal=True),
    "required_context": replace(HYBRID, evidence=.48, require_goal=True),
    "resolved": replace(V2, evidence=.48, require_goal=True, resolve=True),
    "resolved_word": replace(V2, character=0, evidence=.48, require_goal=True, resolve=True),
    "resolved_soft": replace(V2, evidence=.48, resolve=True),
    "resolved_no_spell": replace(V2, spelling=False, evidence=.48, require_goal=True, resolve=True),
    "resolved_weak": replace(V2, evidence=.28, require_goal=True, resolve=True),
    "weak_boost": replace(V2, evidence=.28, require_goal=True),
}


class Alternative(Retriever):
    """Use the same query pipeline. No word or trigram retrieval at query time."""
    def __init__(self, training, settings, method):
        super().__init__(training, settings)
        self.method = method
        self.postings.clear()
        self.counts = defaultdict(Counter)
        docs = [Counter(prepare(words(normalize(q)))) for qs in training.values() for q in qs]
        self.lengths = [d.total() for d in docs]
        n = len(docs)
        self.average = sum(self.lengths) / n
        for i, doc in enumerate(docs):
            if method == "bm25":
                for w, tf in doc.items():
                    self.postings[w].append((i, tf))
            else:
                self.counts[self.labels[i]].update(doc)
        self.bm_idf = {w: log((n + 1)/(len(hits) + .5)) for w, hits in self.postings.items()}
        self.denoms = {k: c.total() + .25 * len(self.topics) for k, c in self.counts.items()}

    def bm25(self, known):
        # k1=1.2, b=.75, unique query words. Normalize by total query IDF.
        hits = Counter()
        total = 0.
        for w in sorted(known):
            total += self.bm_idf[w]
            for i, tf in self.postings[w]:
                length = .25 + .75 * self.lengths[i] / self.average
                hits[i] += self.bm_idf[w] * tf * 2.2 / (tf + 1.2 * length)
        scores = Counter()
        for i, value in hits.items():
            label = self.labels[i]
            scores[label] = max(scores[label], value / total)
        return scores

    def bayes(self, tokens):
        # Equal class priors, additive smoothing and log-space evaluation.
        scores = {k: sum(log((c[t] + .25) / self.denoms[k]) for t in tokens if t in self.topics)
                  for k, c in self.counts.items()}
        peak = max(scores.values())
        weights = {k: exp(v - peak) for k, v in scores.items()}
        total = sum(weights.values())
        return Counter({k: v/total for k, v in weights.items()})

    def score(self, tokens, known):
        scores = self.bm25(known) if self.method == "bm25" else self.bayes(tokens)
        top = scores.most_common(2)
        label, value = top[0]
        gap = value - (top[1][1] if len(top) > 1 else 0.)
        coverage = len(known) / len(set(tokens))
        return Match(label, min(1., value) * coverage**.5, gap, "ranked")


class Consensus:
    def __init__(self, first, second):
        self.first, self.second = first, second

    def rank(self, text):
        match = self.first.rank(text)
        if match.label and self.second.rank(text).label != match.label:
            return replace(match, score=match.score * .65, gap=match.gap * .5)
        return match


def build(name):
    training = read(ARCHIVE / "training.json") if name == "v2" else load("training.json")
    settings = CONFIGS[name]
    if name in ("bm25", "bayes"):
        return Alternative(training, settings, name)
    model = Retriever(training, settings, load("negatives.json") if settings.negative else None)
    if name == "consensus":
        return Consensus(model, Alternative(training, CONFIGS["bayes"], "bayes"))
    return model
