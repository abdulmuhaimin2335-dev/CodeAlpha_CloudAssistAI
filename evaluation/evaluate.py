"""Verify the frozen selection before opening any explicitly supplied evaluation file."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import io
import json
from pathlib import Path

from cloudassist import Assistant
from .datasets import (DATA, HERE, ROOT, NEGATIVE, canonical, check, development,
                       digest, overlaps, read, training_rows, verify_data)
from .metrics import bin_id, prediction, summary


def verify():
    lock = read(HERE / "v3_final_lock.json")
    files = {p.relative_to(ROOT).as_posix() for p in (ROOT/"cloudassist").rglob("*")
             if p.suffix in (".py", ".json")}
    check(files == set(lock["runtime"]), "Unexpected runtime file list")
    for group in ("runtime", "protocol"):
        for name, value in lock[group].items():
            check(digest(ROOT/name) == value, f"Frozen file changed: {name}")
    verify_data()
    return lock


def parse(data: bytes):
    stream = io.StringIO(data.decode("utf-8-sig"), newline="")
    reader = csv.DictReader(stream, strict=True)
    check(reader.fieldnames == ["author", "group", "label", "typo", "text"], "CSV schema")
    allowed = set(read(DATA / "training.json")) | NEGATIVE
    cases, groups, authors = [], set(), set()
    for i, row in enumerate(reader, 2):
        check(None not in row and all(v and v.strip() for v in row.values()), f"Empty/extra field at row {i}")
        k, message = row["label"].strip(), row["text"].strip()
        check(k in allowed and row["typo"] in ("0", "1"), f"Bad annotation at row {i}")
        check(len(message) <= 500 and canonical(message), f"Bad message at row {i}")
        authors.add(row["author"].strip())
        groups.add((k, row["group"].strip()))
        cases.append(dict(id=f"row/{i}", label=k, typo=row["typo"] == "1", text=message))
    totals = Counter(r["label"] for r in cases)
    families = Counter(k for k, _ in groups)
    for k in sorted(allowed):
        check(totals[k] >= (15 if k in NEGATIVE else 5) and families[k] >= 5,
              f"Insufficient coverage for {k}")
    check(sum(r["typo"] and r["label"] not in NEGATIVE for r in cases) >= 10, "Too few supported typos")
    return cases, len(authors), len(groups)


def check_overlap(cases):
    old = list(training_rows()) + list(development())
    for part in ("held_out", "fresh", "development", "additional_dev"):
        for k, examples in read(HERE / (part + ".json")).items():
            old.extend(dict(id=f"{part}/{k}/{j}", text=q) for j,q in enumerate(examples, 1))
    flagged = [(a,b,kind) for a,b,kind in overlaps(old+cases) if b.startswith("row/")]
    check(not flagged, f"Review possible contamination before scoring: {flagged[:20]}")


def measure(cases, lock):
    engine = Assistant()
    settings = engine.model.settings
    outcomes = []
    for row in cases:
        hit = engine.model.rank(row["text"])
        pred = prediction(hit, settings.floor, settings.gap)
        reply = engine.answer(row["text"])
        check((reply.intent or reply.kind) == pred and reply.reply == engine.replies[pred],
              "Runtime and scoring decision differ")
        outcomes.append((row, hit, pred, lock["reliability"][bin_id(hit.score)]))
    return summary(outcomes)


def run(path: Path | None):
    lock = verify()
    if path is None:
        return {"split": "development-rescore", "metrics": measure(list(development()), lock)}
    check(path.stat().st_size <= 4_000_000, "Evaluation input too large")
    data = path.read_bytes()
    checksum = sha256(data).hexdigest()
    cases, authors, groups = parse(data)
    check_overlap(cases)
    return dict(split="human-supplied", dataset_sha256=checksum, authors=authors,
                groups=groups, model_sha256=digest(HERE / "v3_lock.json"),
                metrics=measure(cases, lock))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--human", type=Path, help="Private, independently authored UTF-8 CSV")
    args = parser.parse_args()
    print(json.dumps(run(args.human), indent=2))
