"""Scope and ambiguity gates. These can only abstain, never choose a reply."""
import re

# Known conflicts where words like "track", "stock", or "return" have another
# meaning. Check raw words before spelling correction or synonym folding.
_OUTSIDE = set("""
train airline ticket flight flights tickets bus taxi railway passport
restaurant pizza food grocery groceries shares stocks market markets
wifi mobile laptop software computer internet password tax taxes weather electricity
movie university museum library government sports cricket
football recipe programming python java codebase poem story
""".split())
_UNSUPPORTED = set("""
discount discounts coupon coupons voucher vouchers promotion wholesale bulk gst
invoice invoices warranty repairs repair cleaning wash washing monogram logo
weight capacity dimensions leather waterproof job jobs careers employment hiring internship
distributor marketing unsubscribe password profile login newsletter
instalment instalments installments emi subscription loyalty rewards points
""".split())
_CONFLICT = re.compile(
    r"\b(?:gift (?:card|wrap|certificate)|zip file|bank account online|"
    r"(?:which|best) bank|fix (?:my |a |the )?(?:zip|zipper|strap|handle)|"
    r"book (?:a )?courier|exchange rate|made (?:of|in)|tax (?:bill|refund)|"
    r"(?:sign|log) (?:in|up)|specific (?:hour|time)|(?:change|edit) my account)\b")
_SOCIAL = {"hello", "thanks", "helpful"}
_BUSINESS = set("""
order ordered bag parcel delivery courier delivered address checkout status tracking
support customer pay refund cancel international stock return exchange
""".split())
_GENERIC = set("""
what which how when where can why order bag parcel delivery support customer service
way request problem issue question anything allow details number date method
option choose take check see receive more give use other different late buy
that earlier possible changed allowed both once about confused service update latest explain another across tomorrow yesterday today up did
thing much getting find working give first out sent regular next go now
cost pay arrived arrive edit wrong no not never instead doing being left
""".split())


def prepare(tokens):
    """Enrich both documents and queries with the same contextual word senses."""
    t = set(tokens)
    add = []
    shipping = bool(t & {"parcel", "order", "bag", "delivery", "courier", "shipped", "estimated"})
    support = bool(t & {"customer", "service", "support", "employee", "talk", "call", "office", "contact"})
    if (support or "chat" in t) and t & {"evening", "night", "weekend", "today", "earliest", "latest",
                        "morning", "week", "afternoon", "weeks", "open", "close", "hours", "when"}:
        add.append("hours")
    region = t & {"areas", "destination", "india", "international", "countries"}
    if region and shipping and not t & {"cost", "rupees", "edit"}:
        add.append("destination")
    if (shipping or "transit" in t) and not t & {"confirmation", "receipt", "email", "return", "refund", "cancel"}:
        delayed = (t & {"past", "passed", "missed", "stuck", "late", "ago", "since", "behind"}
                   or t & {"nothing", "never", "not"} and t & {"arrive", "yet", "updated"}
                   or "transit" in t and t & {"weeks", "days", "ages"})
        if delayed:
            add.append("late")
        elif not region and not t & {"cash", "cost", "delivered", "stock", "available", "pay"}:
            if t & {"when", "arrive", "fast", "time", "estimated"}:
                add.append("estimated")
            elif "delivery" in t and "where" in t and not t & {"order", "bag", "parcel"}:
                add.append("destination")
            elif t & {"where", "far", "status", "shipped"} or {"order", "courier"} <= t:
                add.append("tracking")
    if not region and not t & {"return", "delivered", "receipt", "confirmation", "cancel"}:
        if t & {"ordered", "order", "dispatch", "checkout"} and t & {
                "update", "edit", "address", "instead", "switch"}:
            add.append("edit")
    if "different" in t and t & {"color", "size", "design", "style"} and not t & {"ordered", "wrong"}:
        add.append("exchange")
    if "return" in t:
        if t & {"weeks", "days", "used", "unused", "tags", "removed", "window", "allowed",
                "eligible", "policy", "long", "accept", "time"}:
            add.append("eligible")
        elif t & {"request", "apply", "begin", "how", "steps", "where", "who", "label"}:
            add.append("steps")
    if t & {"cards", "pay", "transaction", "upi", "checkout"} and (
            t & {"error", "failed", "timeout", "stuck", "unable"}
            or "not" in t and t & {"complete", "accept", "through", "working", "finish"}):
        add.append("failed")
    if not t & {"before", "edit", "instead", "switch", "address", "receipt", "email", "id", "confirmation"}:
        if ("wrong" in t and "bag" in t or
                t & {"sent", "arrived", "delivered", "receive"} and (
                    "different" in t and "ordered" in t or
                    "not" in t and t & {"chose", "ordered", "order"})):
            add.append("damage")
    if t & {"pay", "cards"} and t & {"delivery", "courier"}:
        add.append("method")
    if "stock" in t and t & {"when", "more", "back"}:
        add.append("restock")
    if "cost" in t and t & {"free", "delivery", "courier", "shipped"}:
        tokens = [word for word in tokens if word != "rupees"]
    if t & {"order", "ordered"} and t & {"email", "receipt", "id"} and not "support" in t:
        add.append("confirmation")
    if t & {"receipt", "confirmation", "cancel", "stock", "return", "refund"}:
        tokens = [word for word in tokens if word != "late"]
    return tokens + [word for word in add if word not in t]


def clean_query(tokens):
    present = set(tokens)
    if present & _SOCIAL and present & ((_BUSINESS - {"support"}) | {"problem", "issue"}):
        return [word for word in tokens if word not in _SOCIAL]
    return tokens


_REQUESTS = {
    "cancel": {"cancel"}, "edit": {"edit", "changed"}, "returns": {"return"},
    "exchange": {"exchange"}, "refund": {"refund"}, "tracking": {"tracking"},
    "fees": {"cost", "free"}, "hours": {"open", "close", "hours"},
    "payment": {"cards", "upi", "cash", "cod"}, "duration": {"time", "fast", "estimated"},
}
_COMPATIBLE = ({"hours", "duration"}, {"refund", "duration"}, {"returns", "duration"},
               {"refund", "payment"}, {"returns", "refund"})


def guard(normal, present, known):
    raw = set(normal.split())
    if raw & (_OUTSIDE | _UNSUPPORTED) or _CONFLICT.search(normal):
        return "fallback"
    if not known:
        return "fallback"

    # Separate requests, while allowing alternatives about the same policy.
    if raw & {"or", "and", "also", "plus"}:
        found = {topic for topic, cues in _REQUESTS.items() if cues & present}
        if (len(found) > 1 and found not in _COMPATIBLE) or (
                "refund" in present and "delivery" in present):
            return "clarify"

    # Require concrete evidence for pronoun-only or topic-only requests.
    if not known - _GENERIC:
        if "pay" in known and known & {"how", "method", "delivery"}:
            return None
        if "left" in known and known & {"bag", "order", "more"}:
            return None
        if "number" in known and known & {"order", "support", "service"}:
            return None
        if not (known & {"order", "parcel", "delivery", "bag"} and
                known & {"where", "arrive", "arrived", "late", "edit", "wrong", "cost", "way"}):
            return "fallback"
    if "cost" in known and not known & {"delivery", "courier", "free", "rupees", "delivered", "shipped", "send"}:
        return "fallback"
    if not known & (_BUSINESS | _SOCIAL) and known <= _GENERIC | {
            "begin", "write", "time", "arrive", "open", "long", "extra", "days"} and present - known:
        return "fallback"
    return None
