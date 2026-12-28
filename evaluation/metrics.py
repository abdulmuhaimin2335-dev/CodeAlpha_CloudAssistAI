"""Shared scoring. Never include message text in reports."""
from collections import Counter, defaultdict
from math import sqrt
from statistics import mean

from .datasets import NEGATIVE

CLARIFY = {"multi", "ambiguous"}
OOD = NEGATIVE - CLARIFY


def ratio(n, d):
    return n / d if d else None


def interval(n, d):
    """Descriptive Wilson 95% interval under independent Bernoulli sampling."""
    if not d:
        return None
    p, z = n/d, 1.96
    center = p + z*z/(2*d)
    half = z*sqrt(p*(1-p)/d + z*z/(4*d*d))
    return [max(0., (center-half)/(1+z*z/d)), min(1., (center+half)/(1+z*z/d))]


def expected(label: str) -> str:
    if label in CLARIFY:
        return "clarify"
    return "fallback" if label in OOD else label


def prediction(match, floor: float, margin: float) -> str:
    if not match.label:
        return match.reason
    if match.score < floor:
        return "fallback"
    if not match.gap or match.gap < margin:
        return "clarify"
    return match.label


def bin_id(score):
    return min(4, int(score * 5))


def reliability(rows):
    """Estimate top-label correctness from ranked development cases only."""
    bins = [[1, 2] for _ in range(5)]
    for row, match in rows:
        if match.label:
            pair = bins[bin_id(match.score)]
            pair[0] += int(match.label == row["label"])
            pair[1] += 1
    return [n/d for n,d in bins]


def counts(rows):
    c = Counter()
    for row, match, pred, prob in rows:
        label = row["label"]
        accepted = pred not in {"fallback", "clarify"}
        negative = label in NEGATIVE
        correct = pred == label
        c["total"] += 1
        c["supported"] += not negative
        c["answered"] += accepted
        c["correct"] += correct
        c["negative"] += negative
        c["safe"] += negative and not accepted
        c["wrong_intent"] += accepted and not correct and not negative
        c["unnecessary"] += not negative and not accepted
        c["false_accept"] += negative and accepted
        c["clarifications"] += pred == "clarify"
        c["needs_clarification"] += label in CLARIFY
        c["correct_clarification"] += label in CLARIFY and pred == "clarify"
        c["strict"] += pred == expected(label)
        c["ood"] += label in OOD
        c["ood_accepted"] += label in OOD and accepted
        c["typos"] += row["typo"] and not negative
        c["typos_correct"] += row["typo"] and correct
        c["high_wrong"] += accepted and not correct and match.score >= .5
        c["high_answers"] += accepted and match.score >= .5
    return c


def summary(rows):
    c = counts(rows)
    metrics = {
        "accuracy": (c["correct"], c["supported"]),
        "fallback_recall": (c["safe"], c["negative"]),
        "fallback_precision": (c["safe"], c["total"]-c["answered"]),
        "clarification_recall": (c["correct_clarification"], c["needs_clarification"]),
        "clarification_precision": (c["correct_clarification"], c["clarifications"]),
        "ood_far": (c["ood_accepted"], c["ood"]),
        "strict_accuracy": (c["strict"], c["total"]),
        "typo_accuracy": (c["typos_correct"], c["typos"]),
        "coverage": (c["answered"], c["total"]),
        "answered_accuracy": (c["correct"], c["answered"]),
    }
    labels = sorted({row["label"] for row, *_ in rows} - NEGATIVE)
    matrix = {label: dict.fromkeys(labels + ["clarify", "fallback"], 0)
              for label in labels + sorted(NEGATIVE)}
    errors = []
    bins = defaultdict(list)
    for row, match, pred, prob in rows:
        k = row["label"]
        matrix[k][pred] += 1
        if expected(k) != pred:
            errors.append(dict(id=row["id"], expected=k, prediction=pred, score=round(match.score, 5)))
        if match.label:
            bins[bin_id(match.score)].append((match.label == k, prob))
    per = {}
    for label in labels:
        truth = sum(matrix[label].values())
        got = sum(v[label] for v in matrix.values())
        hit = matrix[label][label]
        per[label] = dict(support=truth, correct=hit, precision=ratio(hit, got),
                          recall=ratio(hit, truth), f1=ratio(2*hit, got+truth))
    reliability_rows = []
    for index, items in sorted(bins.items()):
        reliability_rows.append(dict(lower=index/5, count=len(items),
                                     observed=mean(y for y,p in items),
                                     estimated=mean(p for y,p in items)))
    n = sum(len(v) for v in bins.values())
    brier = ratio(sum((y-p)**2 for v in bins.values() for y,p in v), n)
    ece = ratio(sum(r["count"]*abs(r["observed"]-r["estimated"]) for r in reliability_rows), n)
    return {k:ratio(*pair) for k,pair in metrics.items()} | {
        "intervals": {k:interval(*pair) for k,pair in metrics.items()},
        "counts": dict(c), "matrix": matrix, "per_intent": per,
        "macro_f1": mean(v["f1"] for v in per.values()),
        "reliability": reliability_rows, "brier": brier, "ece": ece, "errors": errors}
