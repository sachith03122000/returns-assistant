# Evaluation summary

Generated 2026-12-11T21:22:42 · commit `b2b0551` · Python 3.13.9 · macOS-26.6.2-arm64-arm-64bit-Mach-O

## Environment

| Item | Value |
|---|---|
| reference_date | 2026-12-11 |
| llm_provider | none |
| nlu | rule-based (regex lexicons + precedence intent rules) |
| retrieval | BM25 (k1=1.5, b=0.75), extractive |
| model_quantization | n/a (no neural model in the default configuration) |
| batch_size | 1 |
| packages | fastapi 0.128.0, uvicorn 0.40.0, pydantic 2.12.3, pytest 9.0.2, httpx 0.28.1 |

## NLU (labelled set, n=50)

| Metric | Value |
|---|---|
| Intent accuracy | 0.960 |
| Intent macro-F1 | 0.988 |
| Slot precision | 0.953 |
| Slot recall | 1.000 |
| Slot F1 | 0.976 |
| Frame exact match | 0.920 |

NLU errors:

- "can you replace it": gold start_return {'resolution': 'exchange'} / predicted inform {'resolution': 'exchange'}
- "when will I get my refund?": gold policy_question {} / predicted policy_question {'resolution': 'refund'}
- "what's the weather today": gold out_of_scope {} / predicted out_of_scope {'pickup_date': '2026-12-11'}
- "I need to return the t-shirt from ORD-10002 because it's too big, can I swap it for a smaller size on wednesday?": gold start_return {'order_id': 'ORD-10002', 'reason': 'size_fit', 'resolution': 'exchange', 'pickup_date': '2026-12-16'} / predicted inform {'order_id': 'ORD-10002', 'reason': 'size_fit', 'resolution': 'exchange', 'pickup_date': '2026-12-16'}

## Policy retrieval (answerable n=14, unanswerable n=2)

| Metric | Value |
|---|---|
| Top-1 clause accuracy | 1.000 |
| Recall@2 | 1.000 |
| Correct refusal (unanswerable) | 0.500 |

- Miss: "who won the cricket match yesterday?" gold None predicted RP-8

## End-to-end scenarios (5 repeats each)

| ID | Scenario | Success rate | Checks | Turns | Corrections | Mean turn latency (ms) |
|---|---|---|---|---|---|---|
| UC1 | Several details in one message, refund with pickup fee | 100% | 14/14 | 3 | 0 | 0.087 |
| UC2 | Multi-turn: lookup by phone, order and item disambiguation, exchange | 100% | 16/16 | 9 | 0 | 0.066 |
| UC3 | User corrections after a slot is offered (date, resolution, reason) | 100% | 13/13 | 6 | 3 | 0.066 |
| UC4 | Policy questions answered from the policy document with citations | 100% | 7/7 | 4 | 0 | 0.070 |
| UC5 | Ineligible items explained with policy, then recovery | 100% | 13/13 | 8 | 0 | 0.055 |
| UC6 | Failures: out of scope, unknown order, invalid ID, service outage | 100% | 7/7 | 8 | 0 | 0.047 |
| UC7 | Return status lookup, then an exchange where the requested size is out of stock | 100% | 10/10 | 5 | 0 | 0.062 |

Task success rate: **100%** · average turns per scenario: 6.1

Per-turn latency over 215 turns (in-process, excludes HTTP): mean 0.062 ms, p50 0.058 ms, p95 0.107 ms, max 0.266 ms.
