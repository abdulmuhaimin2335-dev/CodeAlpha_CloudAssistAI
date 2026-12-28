"""Sequential benchmark and bounded stress checks. Reports contain no messages."""
from collections import Counter
import gc
import io
import json
from math import ceil
import platform
import random
from statistics import median
from time import perf_counter_ns
import tracemalloc
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from cloudassist import Assistant
from .datasets import HERE, ROOT, SEED, check, development, verify_data
from .metrics import prediction, reliability, bin_id, summary


def timing(durations):
    vals = sorted(durations)
    return dict(n=len(vals), median=median(vals)/1e6, p95=vals[ceil(.95*len(vals))-1]/1e6,
                p99=vals[ceil(.99*len(vals))-1]/1e6, maximum=max(vals)/1e6)


def size():
    files = sorted(p for p in (ROOT/"cloudassist").rglob("*") if p.suffix in {".json", ".py"})
    stream = io.BytesIO()
    with ZipFile(stream, "w") as bundle:
        for path in files:
            info = ZipInfo(path.relative_to(ROOT).as_posix())
            bundle.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED)
    return dict(files=len(files), bytes=sum(p.stat().st_size for p in files),
                zip_bytes=len(stream.getvalue()))


def stress(bot, questions, longest):
    expected = bot.replies
    unexpected = Counter()
    valid = questions + longest + ["???", "🍃", "返品できますか", "ＵＰＩ", "<tag>", "a\tb\nc",
                                   "naïve", "hi" * 250, "x" * 500, "مرحبا"]
    invalid = [None, [], 5, {}, False, "", " ", "\x00", "a"*501, "\u202e", "ß"*251,
               "\ud800", "can't " * 80, "\n"*500]
    for i in range(4000):
        try:
            result = bot.answer(valid[i % len(valid)])
            if result.reply != expected[result.intent or result.kind]:
                unexpected["response"] += 1
        except Exception as exc:
            unexpected[type(exc).__name__] += 1
    for i in range(1000):
        try:
            bot.answer(invalid[i % len(invalid)])
            unexpected["accepted_invalid"] += 1
        except (ValueError, TypeError):
            pass
        except Exception as exc:
            unexpected[type(exc).__name__] += 1
    return dict(valid=4000, invalid=1000, unexpected=dict(unexpected), errors=unexpected.total())


def run():
    verify_data()
    rng = random.Random(SEED)
    cases = list(development())
    questions = [q["text"] for q in cases]
    longest = [((" ".join(rng.choices(["bag", "not", "new", "where", "shipping", "cash",
                                       "example", "exchange", "order", "long", "support"], k=150)))[:500])
               for _ in range(50)]
    longest += ["".join(rng.choices("abcdefghijklmnopqrstuvwxyz   ", k=500)) for _ in range(50)]
    check(all(len(q) == 500 for q in longest), "Stress length")
    start = perf_counter_ns()
    bot = Assistant()
    init = (perf_counter_ns()-start)/1e6
    for q in questions[:20]:
        bot.answer(q)
    ordinary, maximum = [], []
    for i in range(2000):
        limit = (i % 10 == 9)
        text = longest[(i//10) % len(longest)] if limit else questions[len(ordinary) % len(questions)]
        start = perf_counter_ns()
        bot.answer(text)
        (maximum if limit else ordinary).append(perf_counter_ns()-start)
    stress_result = stress(bot, questions, longest)
    gc.collect()
    tracemalloc.start()
    try:
        other = Assistant()
        retained, fit = tracemalloc.get_traced_memory()
        tracemalloc.reset_peak()
        for text in questions + longest:
            other.answer(text)
        query_peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    cfg = bot.model.settings
    ranks = [(r, bot.model.rank(r["text"])) for r in cases]
    bins = reliability(ranks)
    curve = []
    for floor in sorted({.0, .2, cfg.floor, .35, .5, .65, .8}):
        rows = [(r,m,prediction(m,floor,cfg.gap),bins[bin_id(m.score)]) for r,m in ranks]
        metrics = summary(rows)
        curve.append(dict(floor=floor, coverage=metrics["coverage"],
                          accuracy=metrics["answered_accuracy"], counts=metrics["counts"]))
    return dict(python=platform.python_version(), system=platform.platform(), seed=SEED,
                init_ms=init, warm_ms=timing(ordinary+maximum), ordinary_ms=timing(ordinary),
                limit_ms=timing(maximum), retained_bytes=retained, fit_peak_bytes=fit,
                query_peak_bytes=query_peak, package=size(), stress=stress_result, curve=curve)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
