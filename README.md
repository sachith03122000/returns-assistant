# Kartly Returns & Refund Assistant (Group 158)

Author: **SACHIDANANDA C (2025AA05391)**, solo submission.

- Video demonstration (Microsoft Stream): https://wilpbitspilaniacin0-my.sharepoint.com/:v:/g/personal/2025aa05391_wilp_bits-pilani_ac_in/IQCcbVS7mQ1ESbUREbMBZxBIAV-__Z0lq__aNdzsy1bUWTc?e=CGYHWy
- Phase I snapshot: tag `assignment-1`

A task-oriented conversational assistant for an online store's returns desk, built for **Conversational AI (S1-26_AIMLCZG521), Assignment 1, Phase I**. A customer states what they want to return in natural language. The assistant finds the order, checks the item against a sample returns policy, explains refund, exchange and store-credit options with policy citations, collects a pickup date, asks for confirmation, and only then creates a mock return (RMA) and reports the real result.

All data is synthetic and every back-end is a mock. No real customer data, credentials or external actions are used.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

| What | Command |
|---|---|
| Web chat + API | `uvicorn returns_assistant.api.server:app --port 8000`, then open http://localhost:8000 |
| Replay a use case in the browser | http://localhost:8000/?demo=UC3 (UC1 to UC7) |
| Terminal chat | `python -m returns_assistant.cli --debug` |
| All tests | `python -m pytest -v` |
| Transcripts of the 7 use cases | `python scripts/run_scenarios.py` → `docs/transcripts/` |
| Evaluation (NLU, retrieval, task success, latency) | `python scripts/evaluate.py --repeats 5` → `reports/` |
| Screenshots of each use case | `python scripts/capture_screenshots.py` → `docs/screenshots/` (needs Chrome/Chromium) |
| Technical report (HTML + PDF) | `python scripts/build_report.py` → `docs/report/` |

No configuration is required. Optional settings are in `.env.example` (copy it to `.env`). The default "today" is fixed at **2026-12-11** so return windows and pickup dates, and therefore every result, are reproducible.

### API

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/chat` | `{"message": "...", "session_id": null}` → reply, dialogue acts, state, NLU result, latency |
| POST | `/api/session` | new session ID |
| GET | `/api/session/{id}` | current request summary and corrections |
| GET | `/api/returns/{RET-id}` | verify that a return ID quoted by the assistant exists in the mock back-end |
| GET | `/api/scenarios` | scripted turns of UC1–UC7 (used by the demo replay) |
| GET | `/health` | status, reference date, whether the LLM fallback is on |

## Synthetic test data

| Try | What happens |
|---|---|
| `ORD-10001` | Running shoes (UK 9), delivered 6 days ago. Normal return, size exchange |
| `ORD-10002` / phone `9000000001` | Two items in one order; the phone number has two orders (disambiguation) |
| `ORD-10003` | Delivered 52 days ago, so outside the return window (RP-1) |
| `ORD-10004` | Not delivered yet (RP-3) |
| `ORD-10005` | Innerwear, non-returnable unless damaged or wrong item (RP-2) |
| `ORD-10006` | Electronics, outside the 10-day window |
| `ORD-10007` | Dinner set; replacement out of stock, so no exchange offered |
| `ORD-10008` | Shirt; size M out of stock, S and XL available |
| `ORD-10009` | Returns service simulates an outage (error handling) |
| `ORD-10010` / `RET-500001` | Already has an open return (duplicate check, status lookup) |
| Pickup days | Sun 13 Dec: no service; Tue 15 Dec: fully booked |

## Repository layout

```
returns_assistant/
  nlu/          preprocess.py, dates.py, entities.py, intent.py, parser.py, llm_extractor.py
  dialogue/     state.py (frame + dependency graph), manager.py (dialogue policy)           
  services/     orders.py, inventory.py, pickup.py, returns.py, errors.py, backend.py       
  policy/       engine.py (rules with clause IDs), retriever.py (BM25 over the policy)      
  nlg/          templates.py (dialogue acts → text)                                         
  api/server.py, web/index.html, cli.py, assistant.py, scenarios.py                         
  config.py
data/           orders.json, inventory.json, pickup_slots.json, returns_seed.json, policy/, eval/
scripts/        evaluate.py, run_scenarios.py, capture_screenshots.py, build_report.py
tests/          test_nlu.py, test_dialogue.py, test_services_policy.py, test_api.py, test_scenarios.py
docs/           report/, transcripts/, screenshots/, diagrams/, CONTRIBUTIONS.md, VIDEO_SCRIPT.md
```

## How it works (one turn)

1. **NLU** normalises the text, extracts every slot it can find (order ID, phone, reason, resolution, date, size, item reference, correction cue), and classifies the intent with ordered rules.
2. The **dialogue manager** reads the NLU result in the context of the last question it asked, handles global intents (policy question, out of scope, restart, track a return), applies slot updates and corrections, and invalidates anything that depended on a changed answer.
3. `_advance()` re-runs the checks in order: order lookup → item → policy pre-check → reason → full eligibility → resolution (exchange only if in stock) → pickup capacity. It then asks the next question or shows the confirmation summary.
4. Only an explicit "yes" triggers the write: book the pickup slot, then `ReturnsService.create_return`. The assistant reports the real record, or the real error.
5. **NLG** renders the dialogue acts with templates, so every ID, amount and date in a reply comes from validated state or a service response.

## Optional LLM fallback

Set `RA_LLM_PROVIDER=anthropic` (and install `anthropic`, plus credentials: `ant auth login` or `ANTHROPIC_API_KEY`) to call an LLM **only** when the rules understand nothing in a message. The LLM returns schema-constrained JSON, and its values pass through the same validators and mock lookups, so it cannot add orders, prices or policy. The reported results use the default offline mode (`none`).

## Tagging the Phase I submission

```bash
git tag -a assignment-1 -m "Phase I submission"
git push origin assignment-1
```
