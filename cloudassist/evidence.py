"""Policy-bound evidence for a single-turn FAQ assistant.

Extract possible customer goals independently of retrieval scores. A cue can
strengthen a retrieved label. A missing or competing goal can force abstention.
"""
import re
from .boundaries import _CONFLICT, _OUTSIDE, _UNSUPPORTED

# Additional domain boundaries, applied before lexical compression.
_OFF_TOPIC = re.compile(
    r"\b(?:reservations?|booked|tickets?|insurance|pharmacy|medical|medicine\w*|prescription|"
    r"tuition|university|college|school fees|banking|savings|rent|utility|bill payment|"
    r"electronics|speaker|television|appliance|javascript|syntax|flight|hotel booking|"
    r"rain|forecast|write|compose|draft|recruit\w*|hire|vacanc\w*|careers?)\b")
_NO_POLICY = re.compile(
    r"\b(?:express|overnight|guarantee\w*|same day|personalise|custom\w*ise|embroider\w*|"
    r"print\w*|promo|voucher|gift wrapp\w*|packaging options|factory|"
    r"sustainab\w*|material\w*|waterproof|care instructions|outlet|membership|"
    r"profile|account settings|stored|delete|save my|subscribe|mailing list|sms|whatsapp)\b")
_JOIN = re.compile(r"\b(?:and|also|plus|or|then|another question)\b")


def outside(normal: str) -> bool:
    raw = set(normal.split())
    if "backpack" in raw or "bag" in raw:
        raw.discard("laptop")
    return bool(raw & (_OUTSIDE | _UNSUPPORTED) or _CONFLICT.search(normal)
                or _OFF_TOPIC.search(normal) or _NO_POLICY.search(normal))


def shipping_goals(raw, t, normal):
    goals = set()
    parcel = t & {"order", "ordered", "parcel", "courier", "delivery", "dispatch", "tracking",
                  "arrive", "shipped", "delivered", "transit", "estimated"}
    duration = t & {"time", "estimated", "days", "fast", "when", "wait", "weeks"}
    if t & {"international", "areas", "destination", "countries", "postcode", "india"} or (
            raw & {"district", "postcode", "serviceable", "geographical", "coverage"}
            or parcel and raw & {"cover", "countries", "world", "states"}
            or re.search(r"\b(?:ship|deliver|shipping|send|delivery)\b.{0,34}\b(?:to|outside|in)\b", normal)
            or "where" in t and raw & {"ship", "deliver"}):
        goals.add("shipping_regions")
    if not parcel:
        return goals
    if t & {"cost", "free"} or raw & {"charging", "waived", "surcharge", "postage"} or (
            "pay" in raw and "for shipping" in normal):
        goals.add("shipping_cost")
    handover = t & {"signature", "signed", "proof", "delivered", "notification", "accepted"}
    if handover and (t & {"not", "nothing", "missing", "no", "never", "else", "door", "wrong"}
                     or raw & {"stranger", "empty", "signature", "signed", "gone"}):
        goals.add("missing_parcel")
    elif (t & {"late", "stuck", "missed", "postponed", "overdue", "slipping"}
          or raw & {"since", "past", "promised", "due", "behind", "ago", "ages"}
          or raw & {"never", "without", "nothing", "still", "no", "not"} and
          t & {"days", "weeks", "arrive", "arrived", "tracking", "transit", "come", "update"}):
        goals.add("delayed_delivery")
    elif duration or raw & {"ahead", "lead", "eta", "soon"}:
        goals.add("delivery_time")
    elif t & {"tracking", "status", "update", "shipped", "dispatch", "packing", "progress"} or (
            "where" in t and t & {"parcel", "order", "bag"}) or "courier" in t:
        goals.add("track_order")
    return goals


def purchase_goals(raw, t, normal):
    goals = set()
    pre = raw & {"packing", "packed", "before", "pending", "placed", "checkout", "dispatch"}
    explicit_refund = t & {"refund", "reimbursement", "credited"} or (
        t & {"money", "amount", "credit"} and raw & {"returned", "back", "approved", "return"})
    if explicit_refund:
        goals.add("refund_time")
    if t & {"confirmation", "receipt", "acknowledgement"} or (
            "email" in t and t & {"order", "ordered", "checkout", "paid", "missing", "spam"}):
        goals.add("missing_confirmation")
    if "cancel" in t or re.search(r"\b(?:opt out|back out|call off|revoke)\b", normal):
        goals.add("cancel_order")
    if t & {"edit", "addressee", "recipient", "quantity", "redirect"} or (
            pre and t & {"switch", "different", "exchange", "wrong", "add", "reduce", "address"}):
        goals.add("change_order")
    if not pre and (t & {"exchange", "switch"} or (
            t & {"size", "color", "design", "version", "replacement"} and
            raw & {"instead", "replace", "rather", "prefer", "different", "swap", "replacement"})):
        goals.add("exchange")
    if "return" in t or re.search(r"\b(?:go|give|send|take)\b.{0,20}\bback\b", normal):
        rules = t & {"allowed", "accept", "used", "unused", "eligible", "window", "days", "weeks",
                     "policy", "tags", "time", "rules", "limit", "condition", "last", "after"}
        goals.add("return_eligibility" if rules or raw & {"can", "may", "possible"} and
                  not t & {"how", "where", "steps", "collect", "begin", "label"} else "start_return")
    if t & {"damage", "faulty", "break", "rip", "torn"} or (
            not pre and t & {"receive", "sent", "delivery", "arrived", "parcel", "delivered"} and
            t & {"wrong", "different", "mistake"}) or (
            t & {"zip", "strap", "handle", "buckle", "fabric"} and t & {"failed", "off", "cut"}):
        goals.add("damaged_item")
    return goals


def goals(normal: str, tokens: list[str]) -> set[str]:
    raw, t = set(normal.split()), set(tokens)
    ship = shipping_goals(raw, t, normal)
    found = purchase_goals(raw, t, normal)
    if t & {"stock", "inventory", "restock", "available", "left", "batch"}:
        found.add("availability")
    if t & {"pay", "upi", "cards", "transaction", "checkout", "bank", "cod", "cash", "rupees"}:
        if t & {"failed", "error", "timeout", "unable", "stuck"} or (
                "not" in t and t & {"complete", "proceed", "accept", "working", "through", "pay"}):
            found.add("payment_failed")
        elif t & {"method", "cards", "upi", "cash", "rupees", "cod"} or "pay" in t and not found:
            found.add("payment_methods")
    support = t & {"customer", "service", "support", "call", "office", "employee", "contact", "representative"}
    if "hours" in t or t & {"weekend", "open", "close"} and not t & {"account", "bag"} or support and (
            t & {"time", "when", "days", "early", "evening", "night", "after", "before"}):
        found.add("business_hours")
    if t & {"call", "contact", "email", "dial", "landline"} or (
            support and t & {"number", "arrive", "message", "channel"}):
        found.add("contact")
    if t & {"representative", "person", "manager", "escalate", "transfer", "agentless"} or (
            t & {"talk", "chat", "live"} and support):
        found.add("human_help")

    # Suppress incidental context when it only qualifies another request.
    joined = _JOIN.search(normal)
    if "refund_time" in found:
        found -= {"payment_methods", "return_eligibility", "start_return"}
    if "missing_confirmation" in found:
        found.discard("contact")
    if "exchange" in found and "or" not in raw:
        found -= {"return_eligibility", "start_return"}
    if "change_order" in found:
        ship.discard("shipping_regions")
        found.discard("contact")
    if "business_hours" in found and support:
        found -= {"human_help", "availability"}
        if not joined:
            found.discard("contact")
    if "missing_parcel" in ship and "delivery" in raw:
        found.discard("missing_confirmation")
    if "shipping_cost" in ship and not joined:
        found -= {"payment_methods", "payment_failed", "cancel_order"}
    if found and not joined:
        if "shipping_regions" in ship and found <= {"payment_methods"}:
            return {"shipping_regions"}
        return found
    if not joined and ship & {"shipping_regions", "shipping_cost"}:
        ship -= {"track_order", "delivery_time"}
    if "track_order" in ship and found and "where" not in raw and "tracking" not in t:
        ship.discard("track_order")
    if "delivery_time" in ship and found and not t & {"delivery", "dispatch", "arrive"}:
        ship.discard("delivery_time")
    if not found and not ship:
        if t & {"thanks", "helpful"}:
            return {"thanks"}
        if t & {"hello", "morning", "evening", "afternoon"}:
            return {"greeting"}
    return found | ship


def resolve(normal: str, tokens: list[str], found: set[str]) -> set[str]:
    """Disambiguate stage, object and requested action before score fusion."""
    raw, t = set(normal.split()), set(tokens)
    issues = found.copy()
    joined = _JOIN.search(normal)
    shipping = t & {"parcel", "delivery", "order", "courier", "tracking", "shipped", "dispatch"}
    place = raw & {"house", "door", "flat", "address", "neighbour", "reception", "signature"}
    if "missing" in t and "delivery" in t and t & {"after", "parcel"}:
        issues -= {"track_order", "delivery_time"}
        issues.add("missing_parcel")
    if not joined and "availability" in issues and t & {"international", "countries", "destination", "areas", "postcode"} and t & {"delivery", "courier", "shipped"}:
        issues.discard("availability")
        issues.add("shipping_regions")
    if shipping and (
            t & {"signature", "proof", "signed", "dropped", "accepted", "delivered", "notification"}
            or "delivery confirmation" in normal) and (
            t & {"no", "not", "nothing", "missing", "else", "never", "wrong"} or place):
        if not t & {"damage", "faulty", "break"} and not (t & {"wrong"} and "bag" in t and not place):
            issues -= {"damaged_item", "missing_confirmation", "track_order",
                       "delayed_delivery", "delivery_time", "payment_methods"}
            issues.add("missing_parcel")
    if shipping and not issues & {"missing_parcel", "damaged_item", "missing_confirmation"}:
        if (raw & {"late", "overdue", "postponed", "delayed", "meant", "passed", "stalled"} or
                raw & {"without", "still", "since", "past", "never", "missed"} and
                t & {"weeks", "days", "due", "estimated", "update", "tracking"}):
            issues -= {"delivery_time", "track_order"}
            issues.add("delayed_delivery")
        elif not issues and t & {"follow", "way", "check", "progress", "packing", "status", "link"}:
            issues.add("track_order")
    if "order" in t and t & {"address", "recipient", "quantity", "number", "call"} and (
            t & {"wrong", "edit", "update", "entered", "change", "correct"} or "typo" in raw):
        issues -= {"damaged_item", "contact", "track_order", "shipping_regions"}
        issues.add("change_order")
    if "address" in t and "wrong" in t and not raw & {"delivered", "left", "dropped"}:
        issues -= {"damaged_item", "contact"}
        issues.add("change_order")
    if "cancel_order" in issues and "without" in raw and "change_order" in issues:
        issues.remove("cancel_order")
    if "order" in t and t & {"cancel", "reconsider"} and not joined:
        return {"cancel_order"}
    if not joined and issues & {"start_return", "return_eligibility"}:
        issues -= {"contact", "shipping_regions", "change_order"}
        if t & {"where", "steps", "how", "begin", "collect", "label"} and not t & {
                "days", "time", "used", "eligible", "window", "accept"}:
            return {"start_return"}
    if t & {"switch", "exchange", "replace", "replacement"} and t & {"color", "size", "style", "bag"}:
        if raw & {"packing", "before", "pending"}:
            issues.discard("exchange")
            issues.add("change_order")
        elif not joined and not issues & {"damaged_item", "change_order"}:
            return {"exchange"}
    if t & {"available", "stock"} and not joined and issues - {"availability"}:
        issues.discard("availability")
    if "delivery" in t and t & {"arrival", "arrive", "estimated", "days", "time"} and not joined:
        if not t & {"postcode", "destination", "international", "areas", "india"}:
            issues.discard("shipping_regions")
            if not issues:
                issues.add("delivery_time")
    if not joined and t & {"cards", "transaction", "pay", "upi", "checkout"}:
        if t & {"failed", "unable", "trouble", "error", "timeout", "declined"} or (
                "not" in t and t & {"process", "pay", "complete", "accept", "through", "working"}):
            return {"payment_failed"}
    if not issues and raw & {"credit", "debit"} and raw & {"accept", "use", "take"}:
        issues.add("payment_methods")
    if not issues and t & {"complaint", "write"}:
        issues.add("contact")
    if not issues and t & {"hole", "torn", "stain", "seam", "stitching"} and "bag" in t:
        issues.add("damaged_item")
    if not issues and raw & {"someone", "person", "member"} and "employee" in t:
        issues.add("human_help")
    if not issues and "solved" in raw and "not" not in t:
        issues.add("thanks")
    if not issues and "good day" in normal:
        issues.add("greeting")
    if not issues and t & {"expect", "wait"} and "when" in t:
        issues.add("delivery_time")
    if joined and "shipping_cost" in issues and t & {"time", "fast", "arrive", "when"}:
        issues.add("delivery_time")
    return issues
