"""Small English normalizer. No intent IDs or response routing live here."""
import re
import unicodedata

_CONTRACTIONS = {
    "i'm": "i am", "i'd": "i would", "i've": "i have", "it's": "it is",
    "what's": "what is", "where's": "where is", "there's": "there is",
    "won't": "will not", "can't": "can not", "cannot": "can not",
}
# Function words are ignored for retrieval only. Keep question words and negation.
_STOP = frozenset("""
a an the to at of with about than as and or for please i my mine me we us our
you yours your foldwell it its is are am be been was were this that these those
in on by from do does did will would have has had having can could may should
like really very tell let get want need some any just also now one
there so if then still again someone something other bit info information help
s u re m them anyone somebody anybody otherwise already well right really much stuff even actually seems wondering possible possibly thing put makes lot sort oh indeed yes current truly kind later best
know explain regarding related assistant bot team store company shop folks everyone
""".split())
# Lexical equivalences are domain-wide. None maps a sentence to an answer.
_GROUPS = """
hello hi hey hiya howdy hii greetings heya helloo hellooo
thanks thank cheers appreciate appreciated thankyou grateful
helpful helped useful
order orders purchase purchases booking
ordered bought purchased
bag bags tote totes item items handbag handbags backpack backpacks product products model models suitcase sling luggage pouch
parcel parcels package packages shipment shipments box
tracking track trace locate tracing
door doorstep porch gate
else neighbour neighbor
arrive arrival arrives arriving reach reaches
arrived came reached
receive received got
delivery deliver shipping ship postage ships freight
cost price charge charges fee fees rates rate prices costs surcharge
days day
time times duration timeframe
normal usual typical average generally
shipped dispatched
fast quickly soon speed quick
areas area region regions town village city state states rural locations
countries country destinations
india nationwide domestic domestically
international overseas abroad worldwide globally internationally
postcode pincode pincodes
late overdue delayed delay delays slipping
stuck stalled frozen sitting stopped
updated movement moved
update updates
missing lost
wrong incorrect mistaken mistake mismatch
edit amend modify change changing correct corrected fix amended modified revise revision redirect adjust
address addr surname
details detail
cancel stop cancellation cancellations cancelled withdraw void undo cancelling canceled
confirmation acknowledgement acknowledgment confirming
email mail inbox
link url reference
courier carrier couriers driver
dispatch warehouse
estimated estimate estimates eta expected
wait waiting
weeks week fortnight
timeout hangs freezes
left remaining
rupees inr currency currencies rupee dollars
receipt receipts
support helpdesk
employee staff member
agentless automated chatbot
collect collection pickup
more enough
fabric material lining
proof photo picture
return returns returning
eligible eligibility qualify qualifies conditions condition restrictions
used wearing worn tried opened
window deadline period cutoff
begin initiate start started submit submitted apply arrange arranged
status whereabouts progress location
steps process procedure instructions
exchange exchanges swap trade swaps exchanging swapped trading
different another
size sizes bigger smaller larger small medium large roomier
color colours colors colour
refund refunds refunded
credited crediting reversed reversal
damage damaged ripped stain cracked torn tear split
faulty defective defect malfunction
break broken snapped broke
zip zipper zips
pay paying payment payments
cards card visa mastercard
method methods ways options option choice choices
failed fails fail failing declined rejected refused unsuccessful failure denied timedout
available availability carry stocked
restock restocked restocking replenish
hours hour timings timing
working work
open opens opening
close closed closing
weekend weekends saturday sunday weekday weekdays holiday holidays
contact contacting touch
live real
call ring helpline hotline telephone phone
service care desk
person human
representative agent specialist rep agents executive adviser advisor
manager supervisor
escalate escalation escalated
talk speak
"""
_ALIASES = {word: row.split()[0] for row in _GROUPS.strip().splitlines() for word in row.split()}


def normalize(text: str) -> str:
    if not isinstance(text, str):
        raise TypeError("Message must be a string")
    if not 1 <= len(text) <= 500 or not text.strip():
        raise ValueError("Expected 1–500 characters")
    if any(unicodedata.category(ch) in {"Cc", "Cs", "Cf"} and ch not in "\t\n\r" for ch in text):
        raise ValueError("Invalid control character")
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    if len(text) > 500:
        raise ValueError("Normalized input too long")
    text = re.sub(r"[^\W_]+(?:'[^\W_]+)?",
                  lambda m: _CONTRACTIONS.get(m[0], m[0]), text)
    text = re.sub(r"n['’]t\b", " not", text)
    text = " ".join(re.findall(r"[^\W_]+", text))
    if len(text) > 500:
        raise ValueError("Expanded input too long")
    return text


# Normalize recurring commercial expressions before stop-word removal.
# These map phrases to shared concepts, never directly to an intent.
_PHRASES = (
    (r"money (?:be )?returned", "refund"),
    (r"pay(?:ment)? on delivery|pay (?:the )?(?:driver|courier)", "cash on delivery"),
    (r"timing out|timed out", "timeout"),
    (r"(?:help|assistance) (?:this|in the)", "support this"),
    (r"get(?:ting)? in touch|reach out", "contact"),
    (r"out for delivery|on the way|gone out|left the warehouse", "shipped"),
    (r"change(?:d)? (?:my |the )?mind", "reconsider"),
    (r"(?:e|electronic) mail", "email"),
    (r"(?:check|look up|show) (?:the |my )?status", "status"),
    (r"how (?:much )?(?:time|long) (?:do |have )?i (?:still )?have", "window"),
    (r"(?:turn|show)(?:ed)? up|get(?:s)? here|get to me", "arrive"),
    (r"back out|call (?:\w+ ){0,4}off", "cancel"),
    (r"get hold of|reach (?:you|the team|customer)", "contact"),
    (r"take over|put (?:me )?through", "transfer"),
    (r"send (?:it )?to|shipping to|deliveries to", "delivery destination"),
    (r"ship(?:ping)? (?:over|beyond|outside)|outside (?:the )?country", "international"),
    (r"no cost|complimentary|waive(?:d)?", "free"),
    (r"money back|paid back|pay me back|money (?:to be )?credited", "refund"),
    (r"does not work|not working|not (?:go|going) through|not (?:finish|complete)", "failed"),
    (r"round the clock|after hours|office hours", "hours"),
    (r"how late", "what time"),
    (r"not (?:been )?(?:moving|updated|changed|moved)|behind schedule|held up", "stuck"),
    (r"past due|longer than|by now|for ages|too long|taking ages|not here yet", "late"),
    (r"still waiting", "late"),
    (r"never (?:came|arrived)|not (?:yet )?(?:arrived|turned up)", "not late"),
    (r"(?:delivery|drop off) (?:proof|picture|photo|notification)|handed (?:over|to)|signed for", "delivered proof"),
    (r"(?:marked|marking) (?:as |the order )?complete", "delivered"),
    (r"coming (?:apart|off|undone)", "damage"),
    (r"out of stock|sold out", "stock"),
    (r"how long|how quickly", "duration"),
)
_COMPILED = [(re.compile(r"\b(?:" + expr + r")\b"), replacement)
             for expr, replacement in _PHRASES]


def words(normal: str) -> list[str]:
    for pattern, replacement in _COMPILED:
        normal = pattern.sub(replacement, normal)
    # Keep short phrases whose meaning is lost by dropping function words.
    normal = re.sub(r"\b(?:past|beyond) (?:the )?due\b", "overdue", normal)
    normal = re.sub(r"\b(?:no movement|not moving|not changed|not updated)\b", "stalled", normal)
    normal = re.sub(r"\bshipped to\b", "ship to", normal)
    normal = re.sub(r"\bhow much\b", "cost", normal)
    normal = re.sub(r"\bhow many days\b", "long days", normal)
    normal = re.sub(r"\b(?:send|sent|go|sending) (?:(?:it|this|them|my|the|a|bag|purchase|order) ){0,3}back\b", "return", normal)
    normal = re.sub(r"\b(?:ship|ships|deliver|send) (?:a |the |my )?(?:parcel |bag )?to\b", "ship destination", normal)
    normal = re.sub(r"\b(?:pin|postal|zip) code\b", "postcode", normal)
    normal = re.sub(r"\b(?:order|purchase) email\b", "order confirmation email", normal)
    normal = re.sub(r"\b(?:your|support|customer service) (?:e ?mail|mail)(?: address)?\b",
                    "support email address", normal)
    normal = re.sub(r"\b(?:no|missing|never got|never received) (?:an? )?(?:mail|email)\b",
                    "missing confirmation email", normal)
    normal = re.sub(r"\b(?:empty inbox|nothing in (?:my |the )?inbox)\b", "missing confirmation email", normal)
    normal = re.sub(r"\b(?:picked up|collected) (?:by )?(?:the )?courier\b", "shipped", normal)
    normal = re.sub(r"\b(?:courier|carrier) (?:picked up|collected)\b", "shipped", normal)
    normal = re.sub(r"\btime frame\b", "time", normal)
    tokens = [_ALIASES.get(w, w) for w in normal.split()
              if w not in _STOP and not re.fullmatch(r"\d+(?:th|st|nd|rd)?", w)]
    return tokens


def deletions(word):
    return {word[:i] + word[i+1:] for i in range(len(word))}


def one_edit(x, y):
    """At most one deletion, insertion, substitution or adjacent transposition."""
    if abs(len(x) - len(y)) == 1:
        short, long = sorted((x, y), key=len)
        return short in deletions(long)
    if len(x) != len(y):
        return False
    diffs = [i for i in range(len(x)) if x[i] != y[i]]
    if len(diffs) <= 1:
        return True
    if len(diffs) == 2:
        i, j = diffs
        return j == i + 1 and x[i] == y[j] and x[j] == y[i]
    return False


class Speller:
    """Conservative one-edit lookup against training words and their aliases."""
    def __init__(self, vocabulary):
        self.known = set(vocabulary)
        self.index = {}
        for word in self.known | set(_ALIASES):
            if 4 <= len(word) <= 24 and word.isalpha() and _ALIASES.get(word, word) in self.known:
                for fragment in deletions(word) | {word}:
                    self.index.setdefault(fragment, set()).add(word)

    def correct(self, word):
        if word in self.known or not 4 <= len(word) <= 24 or not word.isascii() or not word.isalpha():
            return word
        candidates = set()
        inserts = set()
        for fragment in deletions(word) | {word}:
            for variant in self.index.get(fragment, ()):
                # Short substitutions often replace real words (wash -> cash).
                if word[0] != variant[0] or (len(word) == len(variant) <= 5 and
                                             sorted(word) != sorted(variant)):
                    continue
                if one_edit(word, variant):
                    value = _ALIASES.get(variant, variant)
                    candidates.add(value)
                    if len(variant) > len(word):
                        inserts.add(value)
        if len(inserts) == 1:
            return next(iter(inserts))
        return next(iter(candidates)) if len(candidates) == 1 else word
