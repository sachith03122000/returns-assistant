"""FastAPI server: JSON chat API + the static web chat page.

Run:  uvicorn returns_assistant.api.server:app --port 8000
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..assistant import Assistant
from ..scenarios import load_scenarios
from ..services.errors import NotFound, ValidationFailed

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(title="Kartly Returns & Refund Assistant", version="1.0.0")
assistant = Assistant(persist=True, log_turns=True)


class ChatRequest(BaseModel):
    message: str = Field(..., max_length=1000)
    session_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]*$")


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    acts: list[str]
    state: dict
    nlu: dict
    latency_ms: float


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "reference_date": assistant.settings.reference_date.isoformat(),
            "llm_fallback": assistant.nlu.llm is not None}


@app.post("/api/session")
def new_session() -> dict:
    return {"session_id": assistant.new_session()}


@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    r = assistant.chat(req.message, req.session_id or None)
    return ChatResponse(session_id=r.session_id, reply=r.text, acts=[a["act"] for a in r.acts],
                        state=r.state, nlu=r.nlu, latency_ms=r.latency_ms)


@app.get("/api/session/{session_id}")
def get_session(session_id: str) -> dict:
    st = assistant.sessions.get(session_id)
    return {"summary": st.summary(), "corrections": st.corrections, "turns": st.turn}


@app.get("/api/returns/{return_id}")
def get_return(return_id: str) -> dict:
    """Lets a reviewer verify that a return ID quoted by the assistant really exists in the mock backend."""
    try:
        return assistant.backend.returns.get_return(return_id)
    except ValidationFailed as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except NotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/scenarios")
def scenarios() -> dict:
    """Scripted user turns of each use case (used by the web demo replay: /?demo=UC1)."""
    return {sc["id"]: sc["turns"] for sc in load_scenarios(assistant.settings)}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
