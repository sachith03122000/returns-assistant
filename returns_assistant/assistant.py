"""Assistant facade used by the API, CLI, tests and evaluation scripts.

Wires NLU + dialogue manager + NLG + mock backend + session store, and logs every turn
(JSONL) with latency so behaviour can be audited and measured.
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from .config import Settings, get_settings
from .dialogue.manager import DialogueManager
from .dialogue.state import DialogueState
from .nlg.templates import render_all
from .nlu.llm_extractor import build_llm_extractor
from .nlu.parser import NLU
from .services.backend import Backend


@dataclass
class Reply:
    session_id: str
    text: str
    acts: list[dict]
    state: dict
    nlu: dict
    latency_ms: float


class SessionStore:
    """In-memory sessions, optionally snapshotted to runtime/sessions/<id>.json after every turn."""

    def __init__(self, directory: Path | None = None):
        self._mem: dict[str, DialogueState] = {}
        self.dir = directory
        if directory:
            directory.mkdir(parents=True, exist_ok=True)

    def get(self, session_id: str) -> DialogueState:
        if session_id in self._mem:
            return self._mem[session_id]
        if self.dir and (self.dir / f"{session_id}.json").exists():
            st = DialogueState.from_dict(json.loads((self.dir / f"{session_id}.json").read_text()))
        else:
            st = DialogueState(session_id=session_id)
        self._mem[session_id] = st
        return st

    def save(self, st: DialogueState) -> None:
        self._mem[st.session_id] = st
        if self.dir:
            (self.dir / f"{st.session_id}.json").write_text(json.dumps(st.to_dict(), indent=1, default=str))

    def reset(self, session_id: str) -> DialogueState:
        st = DialogueState(session_id=session_id)
        self.save(st)
        return st


class Assistant:
    def __init__(self, settings: Settings | None = None, persist: bool = False, log_turns: bool = False):
        self.settings = settings or get_settings()
        self.backend = Backend.from_settings(self.settings, persist=persist)
        llm = build_llm_extractor(self.settings.llm_provider, self.settings.llm_model, self.settings.llm_timeout_s)
        self.nlu = NLU(self.settings.reference_date, llm_extractor=llm)
        self.dm = DialogueManager(self.backend, self.nlu)
        self.sessions = SessionStore(self.settings.runtime_dir / "sessions" if persist else None)
        self._log_path = (self.settings.runtime_dir / "logs" / "turns.jsonl") if log_turns else None
        if self._log_path:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)

    def new_session(self) -> str:
        sid = uuid.uuid4().hex[:12]
        self.sessions.reset(sid)
        return sid

    def chat(self, message: str, session_id: str | None = None) -> Reply:
        sid = session_id or self.new_session()
        state = self.sessions.get(sid)
        t0 = time.perf_counter()
        acts, nlu = self.dm.handle(state, message)
        text = render_all(acts)
        latency = (time.perf_counter() - t0) * 1000
        state.history[-1]["assistant"] = text
        self.sessions.save(state)
        reply = Reply(sid, text, acts, state.summary(), nlu.to_dict(), round(latency, 3))
        if self._log_path:
            with self._log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"session": sid, "turn": state.turn, "user": message, "assistant": text,
                                    "acts": [a["act"] for a in acts], "nlu": reply.nlu, "state": reply.state,
                                    "latency_ms": reply.latency_ms}, default=str) + "\n")
        return reply
