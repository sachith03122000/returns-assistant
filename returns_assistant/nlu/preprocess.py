"""Input preprocessing: normalisation, contraction expansion and common typo repair."""
from __future__ import annotations

import re
import unicodedata

MAX_INPUT_CHARS = 1000

CONTRACTIONS = {
    "don't": "do not", "doesn't": "does not", "didn't": "did not", "can't": "cannot", "won't": "will not",
    "isn't": "is not", "wasn't": "was not", "i'm": "i am", "it's": "it is", "i'd": "i would",
    "i've": "i have", "that's": "that is", "they're": "they are", "what's": "what is", "wouldn't": "would not",
}

# Frequent misspellings seen in support chats; kept small and explicit so behaviour stays predictable.
TYPOS = {
    "refnd": "refund", "refud": "refund", "reufnd": "refund", "retrun": "return", "retun": "return",
    "exhange": "exchange", "exchnage": "exchange", "damged": "damaged", "damagd": "damaged",
    "defectve": "defective", "tshirt": "t-shirt", "tee": "t-shirt",
    "tmrw": "tomorrow", "tmr": "tomorrow", "tommorow": "tomorrow", "tomorow": "tomorrow",
    "pls": "please", "plz": "please", "earphones": "headphones", "headset": "headphones",
}


def normalise(text: str) -> str:
    """Return a lower-cased, cleaned copy of the user text used by all extractors."""
    if text is None:
        return ""
    t = unicodedata.normalize("NFKC", str(text))[:MAX_INPUT_CHARS]
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = t.lower()
    t = re.sub(r"[\u0000-\u001f]", " ", t)
    for k, v in CONTRACTIONS.items():
        t = re.sub(rf"\b{re.escape(k)}\b", v, t)
    t = re.sub(r"\b([a-z]+)\b", lambda m: TYPOS.get(m.group(1), m.group(1)), t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def is_empty(text: str) -> bool:
    return not re.search(r"[a-z0-9]", normalise(text))
