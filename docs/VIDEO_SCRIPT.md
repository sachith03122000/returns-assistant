# Microsoft Stream video plan (solo, target 16 minutes, allowed 12–20)

Presenter: **SACHIDANANDA C (2025AA05391)**. For each module: show the files and your commits on GitHub, explain one design decision, run it or its tests, and describe one challenge and how you resolved it. After recording, put the real timestamps into section 10 of the report.

Before recording: on BITS Prayogshala, `pip install -r requirements.txt` and check that `python -m pytest` passes. Restart the server between demos that reuse an order, because the mock back-end resets on restart.

| Time | Segment | What to show |
|---|---|---|
| 00:00–01:00 | Introduction | Your name and registration number; that this is a solo submission; Group 158, returns and refund assistant; the 7 use cases. |
| 01:00–02:00 | Repository and start-up | Repository on GitHub (tag `assignment-1`, commit history); `uvicorn returns_assistant.api.server:app --port 8000`; open http://localhost:8000. |
| 02:00–05:00 | NLU | See below |
| 05:00–08:30 | Dialogue manager | See below |
| 08:30–11:30 | Back-end, policy, retrieval | See below |
| 11:30–14:30 | Interfaces, NLG, evaluation | See below |
| 14:30–16:00 | Wrap-up | Full test run (`python -m pytest -v`), limitations, Phase II plan. |

## NLU (3 min)
- Show `nlu/entities.py` and `nlu/intent.py`.
- UC1 in the web UI: *"I want to return the running shoes from order ORD-10001, they're too small. I'd like a refund."* Point at the "Last turn" panel: one intent and three entities from one message.
- In `python -m returns_assistant.cli --debug`, try *"no, I want store credit instead of a refund"* to show negation handling.
- **Design decision:** rules plus ordered intent precedence instead of a trained classifier (closed slot values, explainable, offline, under 1 ms). The optional LLM fallback only fires when the rules find nothing, and its output is re-validated.
- **Challenge:** "change the pickup to 10 dec" was read as size 10, so numeric sizes now need a "size/UK" cue (`test_numeric_date_not_read_as_size`).
- `python -m pytest tests/test_nlu.py -v`; quote intent accuracy and slot F1 from `reports/eval_summary.md`.

## Dialogue manager (3.5 min)
- Show `dialogue/state.py` (the frame, `DEPENDENCIES`) and `dialogue/manager.py` (`_apply_updates`, `_advance`, `_execute`).
- UC3 live: *"ORD-10001 the shoes don't fit, I need a bigger size"* → *"Monday"* → *"actually make it Friday instead"* → *"actually I'd prefer a refund"* → *"hmm, they are actually defective"* → *"yes"*. Point at each correction and the re-computed fee.
- UC2 quickly with `/?demo=UC2` (phone lookup → two orders → two items).
- **Design decision:** frame plus dependency graph; the write happens only on an explicit "yes" in `await_confirmation`.
- **Challenge:** stale values after corrections, fixed with `_invalidate()` and re-running every check in `_advance()`; exchange removed from the options when out of stock.
- `python -m pytest tests/test_dialogue.py -v`.

## Back-end, policy, retrieval (3 min)
- Show `services/` (typed errors, fault injection in `returns_seed.json`), `policy/engine.py`, `policy/retriever.py`, `data/policy/returns_policy.md`.
- UC5: *"I want to return ORD-10003"* (window, RP-1) → *"ok what about ORD-10005"* → *"I changed my mind"* (RP-2) → *"actually it arrived torn"* → *"store credit"* → *"15 dec"* (full) → *"16 dec"* → *"yes"*.
- UC6 outage: *"ORD-10009 I don't like the yoga mat"* → *"store credit"* → *"tomorrow"* → *"yes"*: no return ID is issued. Open `/api/returns/RET-500002` to show how a quoted ID is verified.
- **Design decision:** deterministic rules with clause IDs for money and eligibility; extractive BM25 answers for policy questions, so no invented policy.
- **Challenge:** BM25 picked the size/fit clause for a fee question; fixed with title boosting, half-weight synonyms, and quoting a second clause when it scores close.
- `python -m pytest tests/test_services_policy.py -v`.

## Interfaces, NLG, evaluation (3 min)
- Show `nlg/templates.py`, `api/server.py`, `web/index.html`, `scripts/evaluate.py`.
- UC7 (`/?demo=UC7`): return-status lookup, then an out-of-stock size and an exchange for XL.
- API docs at http://localhost:8000/docs.
- `python scripts/evaluate.py --repeats 5`: walk through task success, NLU, retrieval and latency.
- **Design decision:** template NLG over dialogue acts, so every number and ID in a reply comes from state or a service.
- **Challenge:** scenario runs interfered through shared mock state, fixed with a fresh back-end per run and deterministic IDs.
