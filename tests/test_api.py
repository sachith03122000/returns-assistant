"""HTTP API and NLG tests (Member 4)."""
from fastapi.testclient import TestClient

from returns_assistant.api.server import app
from returns_assistant.nlg.templates import money, render

client = TestClient(app)


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def test_chat_keeps_session_context():
    r1 = client.post("/api/chat", json={"message": "ORD-10002"}).json()
    r2 = client.post("/api/chat", json={"message": "the headphones", "session_id": r1["session_id"]}).json()
    assert r2["state"]["order_id"] == "ORD-10002"
    assert r2["state"]["item"] == "SoundWave X2 wireless headphones"


def test_input_validation_rejects_oversized_message():
    assert client.post("/api/chat", json={"message": "x" * 1001}).status_code == 422
    assert client.post("/api/chat", json={"message": "hi", "session_id": "../etc"}).status_code == 422


def test_return_lookup_endpoint():
    assert client.get("/api/returns/RET-500001").json()["order_id"] == "ORD-10010"
    assert client.get("/api/returns/RET-999999").status_code == 404
    assert client.get("/api/returns/bad").status_code == 422


def test_nlg_renders_every_value_from_the_act():
    text = render({"act": "order_not_found", "order_id": "ORD-55555"})
    assert "ORD-55555" in text
    assert money(3450) == "Rs 3,450"
    assert render({"act": "unknown_act"}) == ""
