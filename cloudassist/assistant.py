"""Local Foldwell policy renderer. No HTTP, logging or storage."""
import json
from dataclasses import dataclass
from pathlib import Path
from string import Formatter

from .model import Retriever, Settings

DATA = Path(__file__).resolve().parent / "data"


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"), object_pairs_hook=_unique)


def render(training, templates, policy):
    if set(templates) != {"answers", "fallback", "clarify"} or set(templates["answers"]) != set(training):
        raise ValueError("Response labels do not match training labels")
    if policy["fictional"] is not True or not policy["email"].endswith(".example"):
        raise ValueError("This demonstration must use a fictional contact")
    fields = {
        "country": policy["country"], "currency": policy["currency"],
        "fee": f"₹{policy['standard_fee_inr']:,}", "minimum": f"₹{policy['free_from_inr']:,}",
        "delivery": "–".join(map(str, policy["delivery_business_days"])),
        "returns": policy["unused_return_days"], "refund": "–".join(map(str, policy["refund_business_days"])),
        "payments": " and ".join(policy["payments"]), "hours": policy["support_hours"],
        "days": policy["support_days"], "contact": policy["email"] + " (fictional, unmonitored)",
    }
    replies = {}
    for key, text in {**templates["answers"], **{k: templates[k] for k in ("fallback", "clarify")}}.items():
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Empty response")
        for _, field, fmt, conv in Formatter().parse(text):
            if field is not None and (field not in fields or fmt or conv):
                raise ValueError("Invalid policy reference")
        replies[key] = text.format_map(fields)
    return replies


@dataclass(frozen=True)
class Answer:
    kind: str
    intent: str | None
    reply: str


class Assistant:
    def __init__(self, settings=None):
        training = load("training.json")
        self.replies = render(training, load("responses.json"), load("policies.json"))
        config = settings or Settings(**load("settings.json"))
        self.model = Retriever(training, config, load("negatives.json") if config.negative else None)

    def answer(self, message: str) -> Answer:
        intent, kind = self.model.classify(message)
        return Answer(kind, intent, self.replies[intent or kind])
