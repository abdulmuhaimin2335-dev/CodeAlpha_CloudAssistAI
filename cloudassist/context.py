"""Context features and abstention for a single standalone question."""
from collections import Counter, defaultdict
from math import log, sqrt
import re

from .language import normalize, words

# A support topic alone rarely specifies a request.
_FRAGMENT = set("""
something thing about that this anything options what when how much more problem issue
please bag order parcel delivery checkout pay question details service need help other
any policy request why getting any another give it mine time today earlier not yet now
there still working choice see possible method option where check wrong late can next
""".split())

# Each group describes a distinct problem. Coordinate only genuine requests.
_CUES = {
    "cancel": {"cancel"}, "edit": {"edit", "amend"}, "track": {"tracking", "status"},
    "return": {"return", "eligible"}, "exchange": {"exchange"}, "refund": {"refund"},
    "charge": {"cost", "free"}, "where": {"international", "areas", "postcode", "destination"},
    "method": {"pay", "cards", "cash", "upi", "cod"}, "failure": {"failed"},
    "person": {"person", "representative", "manager", "escalate"},
    "contact": {"contact", "email", "call"}, "hours": {"hours", "weekend", "open", "close"},
    "stock": {"stock", "restock"}, "damage": {"damage", "break", "faulty"},
    "receipt": {"receipt", "confirmation"}, "late": {"late", "stuck"},
}
_COORD = re.compile(r"\b(?:and|also|plus|or|then|as well as)\b")
_DURATION = re.compile(r"\b(?:how (?:long|soon|fast|quickly)|when|how many days|time)\b")
_SHIPPING = {"delivery", "parcel", "bag", "order", "courier", "dispatch", "shipped"}
_PARTS = {"handle", "strap", "zip", "buckle", "fabric", "stitching", "seam", "clasp"}
_PAYMENT = {"transaction", "checkout", "pay", "cards", "upi", "bank"}


def mixed(normal: str, tokens: set[str]) -> bool:
    if not _COORD.search(normal):
        return False
    found = {name for name, cues in _CUES.items() if tokens & cues}
    if "failure" in found and tokens & _PAYMENT:
        found.discard("method")
    if "refund" in found and "method" in found and not tokens & {"cash", "cod"}:
        found.discard("method")
    if "receipt" in found and not tokens & {"contact", "call"}:
        found.discard("contact")
    if "edit" in found and tokens & {"address", "call", "postcode"}:
        found -= {"contact", "where"}
    if "charge" in found and _DURATION.search(normal) and tokens & _SHIPPING:
        found.add("duration")
    if found == {"exchange", "return"} and " or " not in normal:
        return False
    if found == {"method", "charge"} and "pay" in tokens and "delivery" in tokens:
        return bool(tokens & {"cash", "cards", "upi"})
    return len(found) > 1


def contextualize(normal: str, tokens: list[str]) -> list[str]:
    """Preserve the head of the question when surface terms have several meanings."""
    t = set(tokens)
    raw = set(normal.split())
    add, drop = set(), set()
    if t & {"money", "credited", "refund", "reimbursement"} and t & {"back", "return", "refund", "approval"}:
        add.add("refund")
        drop |= {"eligible", "steps"}
    if "return" in t and t & {"time", "deadline", "eligible", "accept", "days", "used", "allowed"}:
        add.add("eligible")
    before = t & {"before", "dispatch", "checkout", "packing"}
    if t & {"size", "color", "different", "style"} and raw & {
            "instead", "replace", "replacement", "switch", "prefer", "larger", "smaller"}:
        if before:
            add.add("edit")
            drop.add("exchange")
        elif not t & {"wrong", "ordered", "edit"}:
            add.add("exchange")
            drop |= {"return", "steps", "eligible"}
    if t & _PARTS and t & {"failed", "break", "wrong", "damage", "faulty"} and not t & _PAYMENT:
        add.add("damage")
        drop.add("failed")
    if t & _PAYMENT and "not" in t and t & {"pay", "complete", "through", "accept", "working"}:
        add.add("failed")
    if t & {"open", "close", "hours", "weekend", "evening", "morning", "night"} and t & {
            "support", "customer", "service", "employee", "call", "contact", "chat"}:
        add.add("hours")
    if t & {"digital", "contact", "customer", "service"} and raw & {"emailing", "emails", "mailing"}:
        add.add("email")
    if t & _SHIPPING:
        if t & {"cost", "free", "postage", "waive"}:
            drop |= {"tracking", "eligible", "estimated"}
        if raw & {"near", "coverage", "covered", "cover", "serve", "district", "region", "abroad"}:
            add.add("destination")
        if t & {"postponed", "past", "overdue", "stuck", "missed", "delay", "ago"}:
            add.add("late")
        if "delivered" in t and t & {"missing", "proof", "signature", "nothing", "not", "door"}:
            drop |= {"tracking", "estimated", "late"}
        if before and t & {"number", "postcode", "address", "edit"}:
            add.add("edit")
            drop -= {"edit"}
    if t & {"stock", "restock", "inventory", "batch"}:
        add.add("stock")
        drop |= {"late", "estimated"}
    return [w for w in tokens if w not in drop] + sorted(add - t)


def fragment(normal: str, tokens: set[str]) -> bool:
    if not tokens:
        return False
    if tokens <= _FRAGMENT:
        if tokens & _SHIPPING and tokens & {"where", "late"}:
            return False
        if "pay" in tokens and tokens & {"method", "how"}:
            return False
        return True
    return False


class Counterexamples:
    """Nearest negative TF-IDF similarity. Shared terms alone are insufficient."""
    def __init__(self, training: dict, negatives: dict):
        self.postings = defaultdict(list)
        self.kinds = []
        all_text = [q for groups in (training, negatives) for qs in groups.values() for q in qs]
        df = Counter(w for q in all_text for w in set(words(normalize(q))))
        self.idf = {w: 1 + log((len(all_text) + 1) / (n + 1)) for w, n in df.items()}
        for label, examples in negatives.items():
            for example in examples:
                self.kinds.append("clarify" if label in {"multi", "ambiguous"} else "fallback")
                for word, value in self.vector(words(normalize(example))).items():
                    self.postings[word].append((len(self.kinds) - 1, value))

    def vector(self, tokens: list[str]) -> dict[str, float]:
        weights = {t: self.idf.get(t, 6.) for t in tokens}
        scale = sqrt(sum(w*w for w in weights.values()))
        return {w: v/scale for w, v in weights.items()}

    def nearest(self, tokens: list[str]) -> tuple[float, str]:
        sims = Counter()
        for word, value in self.vector(tokens).items():
            for i, weight in self.postings.get(word, ()):
                sims[i] += value * weight
        if not sims:
            return 0., "fallback"
        i, score = sims.most_common(1)[0]
        return score, self.kinds[i]
