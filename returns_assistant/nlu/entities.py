"""Rule-based entity (slot) extraction.

Extracts every slot it can find in one message, so a user can give several details at once:
order ID, phone, return ID, return reason, resolution, pickup date, size, item reference.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date

from .dates import parse_date

# ----------------------------------------------------------------------------- lexicons
# Ordered: more specific patterns first ("sent the wrong size" is wrong_item, not size_fit).
REASON_PATTERNS: list[tuple[str, str]] = [
    ("wrong_item", r"\bwrong (item|product|colou?r|model|one)\b|\bwrong size (was )?(sent|delivered|shipped)\b|\bnot what i ordered\b|\bdifferent (item|product) (was )?(delivered|sent|arrived)\b|\bsent (me )?(the )?wrong\b|\breceived (the )?wrong\b|\bsomeone else'?s\b"),
    ("damaged", r"\bdamaged\b|\bbroken\b|\bcracked\b|\btorn\b|\bscratch(ed|es)?\b|\bdented\b|\bshattered\b|\bchipped\b|\barrived (broken|damaged)\b|\bripped\b"),
    ("defective", r"\bdefective\b|\bnot working\b|\bdoes not work\b|\bdid not work\b|\bstopped working\b|\bfaulty\b|\bmalfunction\w*\b|\bwill not (turn|switch) on\b|\bno sound\b|\bdead on arrival\b|\bnot charging\b|\bdoes not charge\b"),
    ("size_fit", r"\btoo (small|big|large|tight|loose|short|long)\b|\bdoes not fit\b|\bdid not fit\b|\bnot fit(ting)?\b|\bsize (issue|problem)\b|\bfit (issue|problem)\b|\bwrong size\b|\bsmaller than expected\b|\bbigger than expected\b|\bneed (a )?(bigger|smaller|larger|different) size\b"),
    ("not_as_described", r"\bnot as described\b|\bdifferent from (the )?(picture|photo|image|description|website)\b|\blooks different\b|\bpoor quality\b|\bbad quality\b|\bcheap quality\b|\bmisleading\b|\bnot as (shown|pictured|advertised)\b|\bfake\b"),
    ("changed_mind", r"\bchanged my mind\b|\bchange of mind\b|\bdo not (need|want|like) (it|this|them|these|that)\b|\bno longer (need|want)\b|\bordered by mistake\b|\bby mistake\b|\bfound (it )?cheaper\b|\bdo not need\b|\bnot needed\b|\bdo not like\b"),
]

RESOLUTION_PATTERNS: list[tuple[str, str]] = [
    ("store_credit", r"\bstore credit\b|\bwallet\b|\bvoucher\b|\bcoupon\b|\bcredit (note|it)\b|\bas credit\b|\bin credit\b"),
    ("exchange", r"\bexchange\b|\breplace(ment|d)?\b|\bswap\b|\b(different|another|bigger|smaller|larger) size\b|\bnew (one|pair)\b|\bsize (up|down)\b"),
    ("refund", r"\brefund\b|\bmoney back\b|\bmy money\b|\breimburse\w*\b|\bpay me back\b|\bcash back\b"),
]

NEGATION_RE = re.compile(r"\b(not|no|never|without|instead of|rather than)(?:\W+(?:a|an|the|any|my|for))?\W*$")

ORDER_RE = re.compile(r"\bord(?:er)?[\s#:\-]*(?:(?:id|no\.?|number|num)[\s#:\-]*)?(?:is[\s:]*)?(\d{5})\b")
ORDER_BAD_RE = re.compile(r"\bord[\s#:\-]*(\d{1,4}|\d{6,})\b")
RETURN_RE = re.compile(r"\bret[\s#:\-]*(\d{6})\b")
PHONE_RE = re.compile(r"(?<![\d-])(?:\+?91[\s-]?)?([6-9]\d{4}[\s-]?\d{5})(?!\d)")
PHONE_BAD_RE = re.compile(r"\b(?:phone|mobile|number|no\.?)\b[^\d]{0,15}(\d[\d\s-]{3,14}\d)")
NO_ORDER_ID_RE = re.compile(r"\b(do not|cannot|can not|could not|did not) (have|know|find|remember|get)\b.*\b(order|id|number)\b|\blost (the|my) (order|receipt)|\bno order (id|number)\b")
# Numeric sizes need an explicit "size"/"uk" cue so dates like "to 10 dec" are not read as sizes.
SIZE_NUM_RE = re.compile(r"\b(?:size|uk)\s*(?:uk\s*)?(\d{1,2})\b")
SIZE_RE = re.compile(r"\b(?:size|in a|in an|in|to a|to an|to|for a|for an|for)\s+(xxl|xl|xs|s|m|l|extra large|small|medium|large)\b(?!\s+(?:size )?(?:pickup|day))")
SIZE_STANDALONE_RE = re.compile(r"\b(xxl|xl|xs|uk\s*\d{1,2})\b")
SIZE_UP_RE = re.compile(r"\b(bigger|larger|one size up|size up|a size bigger|one size bigger|one size larger)\b")
SIZE_DOWN_RE = re.compile(r"\b(smaller|one size down|size down|a size smaller|one size smaller)\b")
CORRECTION_RE = re.compile(r"\b(actually|instead|change (it|that|this|the|my)|make it|switch (it|to)|rather|no wait|i meant|sorry,? i|update (it|the)|correction|scratch that|on second thought)\b")
ORDINALS = {"first": 1, "1st": 1, "one": 1, "second": 2, "2nd": 2, "two": 2, "third": 3, "3rd": 3, "three": 3,
            "last": -1, "latest": 1, "recent": 1, "newest": 1, "older": -1, "oldest": -1}
ORDINAL_RE = re.compile(r"\b(?:the |option |number |no\.? |#)?(first|1st|second|2nd|third|3rd|last|latest|most recent|newest|oldest|older)\b(?: one| order| item)?")
CHOICE_NUMBER_RE = re.compile(r"^\s*(?:option |number |no\.? |#)?([1-9])\s*\.?\s*$")

ITEM_SYNONYMS = {
    "headphones": ["headphone", "headphones", "earphones", "headset", "soundwave", "audio"],
    "t-shirt": ["t-shirt", "t shirt", "tshirt", "tee", "crew-neck", "crew neck"],
    "shoes": ["shoe", "shoes", "sneakers", "trainers", "running"],
    "shirt": ["shirt", "formal"],
    "jacket": ["jacket", "denim"],
    "speaker": ["speaker", "boombox"],
    "smartwatch": ["watch", "smartwatch"],
    "mat": ["mat", "yoga"],
    "knife": ["knife", "knives", "chefpro"],
    "dinner set": ["dinner", "plates", "crockery", "ceramic"],
    "innerwear": ["innerwear", "underwear", "briefs", "vests"],
}


@dataclass
class Entities:
    order_id: str | None = None
    order_id_invalid: str | None = None
    phone: str | None = None
    phone_invalid: str | None = None
    return_id: str | None = None
    reason: str | None = None
    resolution: str | None = None
    negated_resolutions: list[str] = field(default_factory=list)
    pickup_date: date | None = None
    pickup_date_raw: str | None = None
    pickup_date_invalid: str | None = None
    size: str | None = None
    size_relative: int | None = None
    ordinal: int | None = None
    choice_number: int | None = None
    is_correction: bool = False
    lacks_order_id: bool = False

    def slot_values(self) -> dict:
        """Only the user-facing slots that were found (used for logging and evaluation)."""
        d = asdict(self)
        keep = ["order_id", "phone", "return_id", "reason", "resolution", "pickup_date", "size"]
        out = {k: d[k] for k in keep if d[k] is not None}
        if "pickup_date" in out:
            out["pickup_date"] = out["pickup_date"].isoformat()
        return out


def _first_match(patterns: list[tuple[str, str]], text: str) -> str | None:
    best: tuple[int, str] | None = None
    for label, pat in patterns:
        m = re.search(pat, text)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), label)
    return best[1] if best else None


def extract_reason(text: str) -> str | None:
    # Order of REASON_PATTERNS is the priority; the first label that matches anywhere wins.
    for label, pat in REASON_PATTERNS:
        if re.search(pat, text):
            return label
    return None


def extract_resolution(text: str) -> tuple[str | None, list[str]]:
    """Returns (chosen resolution, resolutions the user explicitly rejected)."""
    chosen: list[tuple[int, str]] = []
    negated: list[str] = []
    for label, pat in RESOLUTION_PATTERNS:
        for m in re.finditer(pat, text):
            if NEGATION_RE.search(text[: m.start()]):
                negated.append(label)
            else:
                chosen.append((m.start(), label))
    # "too big, I need a bigger size" style phrases imply exchange only when no explicit refund/credit wins.
    chosen = [c for c in chosen if c[1] not in negated]
    if not chosen:
        return None, sorted(set(negated))
    # When several are mentioned positively, the last one stated is usually the final preference
    # ("refund... actually make it store credit").
    return max(chosen)[1], sorted(set(negated))


def extract(text: str, today: date) -> Entities:
    """Extract all entities from normalised text."""
    e = Entities()
    m = ORDER_RE.search(text)
    if m:
        e.order_id = f"ORD-{m.group(1)}"
    else:
        bad = ORDER_BAD_RE.search(text)
        if bad:
            e.order_id_invalid = bad.group(0).upper()
    m = RETURN_RE.search(text)
    if m:
        e.return_id = f"RET-{m.group(1)}"
    m = PHONE_RE.search(text)
    if m:
        e.phone = re.sub(r"\D", "", m.group(1))
    else:
        bad = PHONE_BAD_RE.search(text)
        if bad and not re.search(r"\b(order|ord|ret)\b", text):
            e.phone_invalid = bad.group(1)

    e.reason = extract_reason(text)
    e.resolution, e.negated_resolutions = extract_resolution(text)

    dp = parse_date(text, today)
    if dp:
        if dp.valid:
            e.pickup_date, e.pickup_date_raw = dp.value, dp.raw
        else:
            e.pickup_date_invalid = dp.raw

    m = SIZE_NUM_RE.search(text) or SIZE_RE.search(text)
    if m:
        e.size = m.group(1).upper()
    else:
        m = SIZE_STANDALONE_RE.search(text)
        if m:
            e.size = m.group(1).upper().replace("UK", "").strip()
    if SIZE_UP_RE.search(text):
        e.size_relative = 1
    elif SIZE_DOWN_RE.search(text) and not re.search(r"\bsmaller than expected\b", text):
        e.size_relative = -1

    m = ORDINAL_RE.search(text)
    if m:
        word = m.group(1)
        e.ordinal = ORDINALS.get(word, 1 if word in ("most recent",) else None)
    m = CHOICE_NUMBER_RE.match(text)
    if m:
        e.choice_number = int(m.group(1))

    e.is_correction = bool(CORRECTION_RE.search(text))
    e.lacks_order_id = bool(NO_ORDER_ID_RE.search(text)) and e.order_id is None
    return e


def match_items(text: str, items: list[dict]) -> list[dict]:
    """Resolve a free-text item reference ("the headphones") against candidate items.
    Returns every item whose name, category or synonym appears in the text."""
    matched = []
    for item in items:
        name = item["name"].lower()
        vocab = set(re.findall(r"[a-z0-9-]+", name)) | {item["category"]}
        for key, syns in ITEM_SYNONYMS.items():
            if any(s in name for s in syns):
                vocab |= set(syns) | {key}
        vocab -= {"of", "the", "a", "pack", "3", "12", "pc", "set", "classic", "cotton", "x2", "mini"}
        if any(re.search(rf"\b{re.escape(v)}\b", text) for v in vocab if len(v) > 2):
            matched.append(item)
    return matched
