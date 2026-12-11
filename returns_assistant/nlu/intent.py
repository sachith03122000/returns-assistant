"""Rule-based intent classifier with explicit precedence.

Each intent has a list of patterns. The classifier evaluates intents in priority order and
returns the first match with its matched pattern (for explainability). Affirm/deny are reported
as separate flags because they combine with other content ("yes, but make it Friday").
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .entities import Entities

OUT_OF_SCOPE = [
    r"\bcancel (my |the |this )?order\b", r"\btrack (my |the )?(order|package|parcel|shipment)\b",
    r"\bwhere is my (order|package|parcel)\b", r"\bdelivery status\b", r"\bchange (my |the )?(delivery )?address\b",
    r"\b(buy|purchase|place an order|add to cart)\b", r"\bweather\b", r"\bjoke\b", r"\bnews\b", r"\bcricket\b",
    r"\bmovie\b", r"\bpayment (failed|issue|problem)\b", r"\bcharged twice\b", r"\bdiscount code\b",
    r"\b(write|code|poem|recipe)\b", r"\bloan\b", r"\bstock market\b",
]
HUMAN = [r"\b(talk|speak|connect)( me)? (to|with) (a |an )?(human|agent|person|representative|someone)\b",
         r"\b(human|live) agent\b", r"\bcustomer (care|support)\b"]
RESTART = [r"\bstart over\b", r"\brestart\b", r"\breset\b", r"\bnew return\b", r"\b(another|a different) (return|item|order)\b",
           r"\breturn (something|another thing) else\b"]
CANCEL_FLOW = [r"\bcancel (this|the|my)? ?(return|request)\b", r"\bnever ?mind\b", r"\bforget (it|about it)\b",
               r"\bdo not (want|need) to return\b", r"\bstop\b$", r"\babort\b", r"\bdo not return\b"]
TRACK_RETURN = [r"\bstatus of (my )?return\b", r"\btrack (my )?return\b", r"\bwhere is my refund\b",
                r"\breturn status\b", r"\bcheck (on )?(my )?return\b"]
START_RETURN = [r"\breturn\b", r"\brefund\b", r"\bexchange\b", r"\bsend (it |them |this )?back\b", r"\breplace\w*\b",
                r"\bgive (it |them )?back\b", r"\bmoney back\b"]
POLICY_KEYWORDS = [r"\bpolicy\b", r"\bwindow\b", r"\bhow (long|many days|soon)\b", r"\bfee\b", r"\bcharges?\b", r"\bcost\b",
                   r"\bsunday\b", r"\btags?\b", r"\bstore credit\b", r"\bcash on delivery\b", r"\bcod\b",
                   r"\bnon-?returnable\b", r"\bwhen will i (get|receive)\b", r"\beligible\b", r"\ballowed\b",
                   r"\bcan i (return|exchange|get)\b", r"\bdo you (pick|collect|accept|allow|offer)\b", r"\bis there\b",
                   r"\bwhat (is|are) (the|your)\b", r"\bhow do(es)? (refunds?|exchanges?|returns?|pickups?|store credit)\b",
                   r"\bhow do i check\b", r"\bdays?\b.*\breturn\b"]
QUESTION = r"(\?\s*$)|^(how|what|when|where|which|why|can|could|do|does|is|are|will|would)\b"
GREET = [r"^(hi|hello|hey|hiya|good (morning|afternoon|evening)|namaste)\b"]
THANKS = [r"\b(thanks|thank you|thx|cheers)\b"]
GOODBYE = [r"\b(bye|goodbye|see you|that is all|that is it|nothing else|done for now)\b"]
HELP = [r"^(help|what can you do|options|menu)\b", r"\bwhat can you (do|help)\b"]
AFFIRM = r"^(yes|yeah|yep|yup|ya|sure|ok|okay|confirm(ed)?|go ahead|please do|correct|right|that is right|do it|book it|proceed|sounds good|perfect|great|fine|alright|absolutely|y)\b"
DENY = r"^(no|nope|nah|not really|wrong|incorrect|wait|hold on|do not)\b"


@dataclass
class IntentResult:
    intent: str
    confidence: float
    matched: str | None
    is_affirm: bool
    is_deny: bool
    is_question: bool


def _any(patterns: list[str], text: str) -> str | None:
    for p in patterns:
        if re.search(p, text):
            return p
    return None


def classify(text: str, ents: Entities) -> IntentResult:
    is_affirm = bool(re.search(AFFIRM, text))
    is_deny = bool(re.search(DENY, text)) and not is_affirm
    is_question = bool(re.search(QUESTION, text))
    has_slot = any(v is not None for v in (ents.order_id, ents.phone, ents.reason, ents.resolution,
                                            ents.pickup_date, ents.size, ents.order_id_invalid,
                                            ents.phone_invalid, ents.pickup_date_invalid))

    def res(intent: str, conf: float, matched: str | None) -> IntentResult:
        return IntentResult(intent, conf, matched, is_affirm, is_deny, is_question)

    if (p := _any(HUMAN, text)):
        return res("human_handoff", 0.9, p)
    if (p := _any(OUT_OF_SCOPE, text)) and not ents.order_id_invalid:
        # "cancel my order" is out of scope, but "cancel the return" is a flow command (checked below)
        if not _any(CANCEL_FLOW, text):
            return res("out_of_scope", 0.9, p)
    if ents.return_id or (p := _any(TRACK_RETURN, text)):
        return res("track_return", 0.95 if ents.return_id else 0.85, "return_id" if ents.return_id else p)
    if (p := _any(RESTART, text)):
        return res("restart", 0.85, p)
    if (p := _any(CANCEL_FLOW, text)):
        return res("cancel_flow", 0.85, p)
    transactional = any(v is not None for v in (ents.order_id, ents.phone, ents.size, ents.pickup_date))
    if is_question and not transactional and (p := _any(POLICY_KEYWORDS, text)):
        return res("policy_question", 0.8, p)
    if (p := _any(START_RETURN, text)) and not is_question:
        return res("start_return", 0.85, p)
    if has_slot:
        return res("inform", 0.8, "entities")
    if is_affirm:
        return res("affirm", 0.9, AFFIRM)
    if is_deny:
        return res("deny", 0.9, DENY)
    if (p := _any(GREET, text)):
        return res("greet", 0.9, p)
    if (p := _any(GOODBYE, text)):
        return res("goodbye", 0.9, p)
    if (p := _any(THANKS, text)):
        return res("thanks", 0.9, p)
    if (p := _any(HELP, text)):
        return res("help", 0.9, p)
    if is_question:
        return res("policy_question", 0.5, "question_form")
    if (p := _any(START_RETURN, text)):
        return res("start_return", 0.7, p)
    return res("unknown", 0.0, None)
