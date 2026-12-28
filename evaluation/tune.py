"""Sequential selection with four grouped development folds. No test reader."""
import argparse
from pathlib import Path
from dataclasses import asdict
import gc
from itertools import product
import json
from math import ceil
from statistics import median
from time import perf_counter_ns
import tracemalloc

from .candidates import CONFIGS, build
from .datasets import HERE, SEED, NEGATIVE, development, digest, verify_data
from .metrics import expected, summary, prediction, bin_id, reliability

FLOORS = (.12, .18, .24, .28, .32, .36, .40, .46, .52, .60)
MARGINS = (.005, .01, .025, .05, .08)


def choose(rows):
    """Utility favors correct answers, penalizing wrong advice more than abstention."""
    def quality(pair):
        floor, gap = pair
        good = bad = correct_route = 0
        for row, match in rows:
            label = row["label"]
            pred = prediction(match, floor, gap)
            if pred == label:
                good += 1
            elif pred not in {"clarify", "fallback"}:
                bad += 1
            elif label in NEGATIVE and pred == expected(label):
                correct_route += 1
        return (good - 1.5*bad + .25*correct_route, -bad, good, floor, gap)
    return max(product(FLOORS, MARGINS), key=quality)


def summarize_folds(rows, fixed=None):
    threshold = fixed or choose(rows)
    results, folds = [], []
    for i in range(4):
        others = [(r,m) for r,m in rows if r["fold"] != i]
        floor, gap = fixed or choose(others)
        table = reliability(others)
        held = [(r,m,prediction(m,floor,gap),table[bin_id(m.score)])
                for r,m in rows if r["fold"] == i]
        results.extend(held)
        stats = summary(held)
        folds.append(dict(fold=i, floor=floor, gap=gap, accuracy=stats["accuracy"],
                          recall=stats["fallback_recall"], counts=stats["counts"]))
    report = summary(results)
    return dict(crossfold=report, folds=folds, cutoff=threshold, probabilities=reliability(rows))


def elapsed(start):
    return (perf_counter_ns()-start)/1e6


def experiment(name, dev):
    gc.collect()
    start = perf_counter_ns()
    engine = build(name)
    init = elapsed(start)
    data, times = [], []
    for row in dev[:10]:
        engine.rank(row["text"])
    for row in dev:
        before = perf_counter_ns()
        match = engine.rank(row["text"])
        times.append(elapsed(before))
        data.append((row, match))
    fixed = (.28, .01) if name in {"v2", "expanded"} else None
    report = summarize_folds(data, fixed)
    if name == "expanded":
        report["recalibrated"] = summarize_folds(data)
    report["settings"] = asdict(CONFIGS[name])
    report["ms"] = dict(init=init, median=median(times), p95=sorted(times)[ceil(.95*len(times))-1],
                        elapsed=elapsed(start))
    del engine
    gc.collect()
    tracemalloc.start()
    try:
        fresh = build(name)
        report["fit_peak_bytes"] = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return report


def run():
    verify_data()
    dev = list(development())
    results = {}
    for name in CONFIGS:
        result = experiment(name, dev)
        results[name] = result
        s = result["crossfold"]
        c = s["counts"]
        print(name, result["cutoff"], *(c[k] for k in (
            "correct","safe","wrong_intent","correct_clarification","ood_accepted","high_wrong")),
            round(s["macro_f1"],3), round(result["ms"]["p95"],3), flush=True)
    return dict(seed=SEED, inputs=digest(HERE/"v3_study_inputs.json"), candidates=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = run()
    if args.output:
        with args.output.open("x", encoding="utf8") as stream:
            json.dump(report, stream, separators=(",", ":"))
