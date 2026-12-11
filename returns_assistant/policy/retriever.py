"""Lexical retrieval over the sample returns policy (BM25, implemented from scratch).

Used to answer free-form policy questions ("how long do I have to return headphones?")
extractively: the answer is the text of the best clause, quoted with its clause ID.
Nothing is generated, so the assistant cannot invent policy.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

STOPWORDS = set("""a an the is are was were be been to of and or for in on at by with from it its this that
i me my we our you your do does did can could will would should how what when where which who why if
as so any there their them they get got have has had about not no yes please tell want know""".split())

# Query expansion: maps everyday words to the vocabulary used in the policy document.
SYNONYMS = {
    "money": ["refund"], "back": ["refund"], "reimburse": ["refund"], "refunded": ["refund"],
    "long": ["window", "days"], "days": ["window"], "deadline": ["window"], "late": ["window"],
    "headphones": ["electronics"], "headphone": ["electronics"], "phone": ["electronics"], "laptop": ["electronics"],
    "speaker": ["electronics"], "watch": ["electronics"], "smartwatch": ["electronics"], "gadget": ["electronics"],
    "shoes": ["footwear"], "shoe": ["footwear"], "sneakers": ["footwear"], "shirt": ["apparel"], "clothes": ["apparel"],
    "jacket": ["apparel"], "dress": ["apparel"], "underwear": ["innerwear", "non-returnable"], "socks": ["innerwear"], "innerwear": ["non-returnable"],
    "hygiene": ["non-returnable"],
    "charge": ["fee"], "charges": ["fee"], "cost": ["fee"], "deducted": ["fee"], "free": ["fee"],
    "courier": ["pickup"], "collect": ["pickup"], "pick": ["pickup"], "sunday": ["sundays"],
    "swap": ["exchange"], "replace": ["exchange"], "replacement": ["exchange"],
    "wallet": ["credit"], "voucher": ["credit"], "cod": ["cash", "delivery"],
    "broken": ["damaged"], "faulty": ["defective"], "working": ["defective"],
    "mind": ["change"], "tags": ["condition", "tags"], "used": ["unused", "condition"],
}


def _stem(tok: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if len(tok) > 4 and tok.endswith(suf):
            return tok[: -len(suf)]
    return tok


def tokenize(text: str) -> list[str]:
    toks = [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]
    return [_stem(t) for t in toks]


def expand_query(text: str, synonym_weight: float = 0.5) -> dict[str, float]:
    """Query terms with weights: original words weigh 1.0, synonym expansions weigh less
    so that they help recall without overriding what the user actually wrote."""
    raw = [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]
    weights: dict[str, float] = {}
    for t in raw:
        weights[_stem(t)] = 1.0
    for t in raw:
        for syn in SYNONYMS.get(t, []):
            for s in tokenize(syn):
                weights.setdefault(s, synonym_weight)
    return weights


@dataclass
class Passage:
    clause: str
    title: str
    text: str


@dataclass
class Hit:
    passage: Passage
    score: float


class PolicyRetriever:
    def __init__(self, policy_path: Path, k1: float = 1.5, b: float = 0.75):
        self.passages = self._split(Path(policy_path).read_text(encoding="utf-8"))
        self.k1, self.b = k1, b
        # Title words are repeated so a clause heading ("Fees", "Pickup scheduling") outweighs passing mentions.
        self._docs = [tokenize((p.title + " ") * 3 + p.text) for p in self.passages]
        self._tf = [Counter(d) for d in self._docs]
        self._avgdl = sum(len(d) for d in self._docs) / len(self._docs)
        df = Counter(t for d in self._docs for t in set(d))
        n = len(self._docs)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    @staticmethod
    def _split(md: str) -> list[Passage]:
        """One passage per clause heading (## RP-x or ### RP-x.y). Parent clauses with sub-clauses keep only their own text."""
        passages: list[Passage] = []
        current: Passage | None = None
        for line in md.splitlines():
            m = re.match(r"^#{2,3}\s+(RP-[\d.]+)\s+(.*)$", line)
            if m:
                if current and current.text.strip():
                    passages.append(current)
                current = Passage(m.group(1), m.group(2).strip(), "")
            elif current is not None and line.strip():
                current.text += (" " if current.text else "") + line.strip()
        if current and current.text.strip():
            passages.append(current)
        return passages

    def get(self, clause: str) -> Passage | None:
        for p in self.passages:
            if p.clause == clause:
                return p
        return None

    def search(self, query: str, k: int = 2) -> list[Hit]:
        q = expand_query(query)
        hits = []
        for p, tf, doc in zip(self.passages, self._tf, self._docs):
            score = 0.0
            for t, w in q.items():
                if t not in tf:
                    continue
                f = tf[t]
                score += w * self._idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(doc) / self._avgdl))
            if score > 0:
                hits.append(Hit(p, round(score, 3)))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]

    def answer(self, query: str, min_score: float = 2.0) -> dict:
        """Extractive answer: best clause text + citation, or found=False when nothing relevant scores high enough."""
        hits = self.search(query, k=2)
        if not hits or hits[0].score < min_score:
            return {"found": False, "query": query, "hits": [(h.passage.clause, h.score) for h in hits]}
        top = hits[0]
        out = {"found": True, "clause": top.passage.clause, "title": top.passage.title, "text": top.passage.text,
               "score": top.score, "hits": [(h.passage.clause, h.score) for h in hits], "also": None}
        # If the runner-up clause scores almost as high, quote it too rather than silently dropping it.
        if len(hits) > 1 and hits[1].score >= 0.8 * top.score and hits[1].score >= min_score:
            second = hits[1].passage
            out["also"] = {"clause": second.clause, "title": second.title, "text": second.text}
        return out
