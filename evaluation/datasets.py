"""Grouped development and holdout validation. No training from evaluation files."""
from collections import Counter
from difflib import SequenceMatcher
from hashlib import sha256
from pathlib import Path
import json
import random
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "evaluation"
DATA = ROOT / "cloudassist" / "data"
NEGATIVE = {"ambiguous", "multi", "unsupported", "unrelated"}
SEED = 24017


def read(path: Path):
    return json.loads(path.read_text(encoding="utf8"))


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(text: str) -> str:
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold()
                               .replace("’", "").replace("'", "")))


def development():
    groups = read(HERE / "groups.json")
    check(set(groups) == set(read(DATA / "training.json")) | NEGATIVE, "Development labels")
    rng = random.Random(SEED)
    for label, families in groups.items():
        check(len(families) == (12 if label in NEGATIVE else 4), "Development family count")
        order = list(range(len(families)))
        rng.shuffle(order)
        for i, family in enumerate(families):
            check(len(family) == 2, "Expected a pair of utterances")
            for j, text in enumerate(family):
                yield dict(id=f"{label}/{i+1}/{j+1}", label=label, fold=order[i] % 4,
                           typo=text.startswith("~"), text=text.removeprefix("~"))


def training_rows():
    for file in ("training.json", "negatives.json"):
        for label, examples in read(DATA / file).items():
            for i, text in enumerate(examples):
                yield dict(id=f"train/{label}/{i+1}", label=label, text=text)


def overlaps(rows):
    """Flag normalized equality, near-identical wording and conflicting labels."""
    checked = []
    for row in rows:
        text = canonical(row["text"])
        check(text and len(row["text"]) <= 500, "Invalid example " + row["id"])
        tokens = set(text.split())
        for ref, old, terms in checked:
            if text == old:
                yield ref, row["id"], "exact"
                continue
            if min(len(old), len(text)) < .65 * max(len(old), len(text)):
                continue
            common = len(terms & tokens)
            if common < .42 * min(len(terms), len(tokens)):
                continue
            if common / len(terms | tokens) >= .78 or SequenceMatcher(None, old, text).ratio() >= .85:
                yield ref, row["id"], "near"
        checked.append((row["id"], text, tokens))


def verify_data():
    for name, expected in read(HERE / "v3_study_inputs.json").items():
        source = ROOT / name
        if name == "cloudassist/data/responses.json":
            # The two abstention messages were edited after calibration.
            original = ROOT / "archive" / "v2" / name
            check(read(source)["answers"] == read(original)["answers"], "Policy text drift")
            source = original
        check(digest(source) == expected, f"Data drift in {name}")


def audit():
    train, dev = list(training_rows()), list(development())
    issues = list(overlaps(train + dev))
    print(len(train), "training rows,", len(dev), "development rows")
    print("Folds", Counter(row["fold"] for row in dev))
    for issue in issues:
        print(*issue)
    return issues


if __name__ == "__main__":
    audit()
