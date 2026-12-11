# Ownership and Git workflow (solo submission)

Author: **SACHIDANANDA C (2025AA05391)**, sole owner of every module. The other members allocated to Group 158 did not respond, so this is a one-person submission.

The brief describes four-member teams, so confirm with the faculty that a one-person submission is accepted, and mention it in the report (section 10 already does).

Marks for individual contribution come from your GitHub history, so commit the project in meaningful, module-by-module steps from your own account rather than as one big upload. Only commit what you have read, run and can explain.

| Step | Commit | Files |
|---|---|---|
| 1 | Skeleton | `README.md`, `requirements.txt`, `.env.example`, `.gitignore`, `returns_assistant/__init__.py`, `returns_assistant/config.py` |
| 2 | Synthetic data and policy | `data/orders.json`, `inventory.json`, `pickup_slots.json`, `returns_seed.json`, `data/policy/*` |
| 3 | Mock services | `returns_assistant/services/*` |
| 4 | Policy engine and BM25 retrieval | `returns_assistant/policy/*`, `tests/test_services_policy.py` |
| 5 | NLU | `returns_assistant/nlu/*`, `tests/test_nlu.py`, `data/eval/nlu_testset.jsonl` |
| 6 | Dialogue manager | `returns_assistant/dialogue/*`, `tests/test_dialogue.py` |
| 7 | NLG, facade, API, web UI, CLI | `returns_assistant/nlg/*`, `assistant.py`, `api/*`, `web/*`, `cli.py`, `tests/test_api.py`, `tests/conftest.py` |
| 8 | Scenarios and evaluation | `returns_assistant/scenarios.py`, `data/eval/scenarios.json`, `data/eval/policy_qa.jsonl`, `scripts/*`, `tests/test_scenarios.py` |
| 9 | Generated evidence | `reports/*`, `docs/*` (after regenerating, see below) |

```bash
git init && git branch -M main
git add README.md requirements.txt .env.example .gitignore returns_assistant/__init__.py returns_assistant/config.py
git commit -m "Project skeleton and configuration"
# ... one commit per row above ...
git remote add origin <your-repo-url>
git push -u origin main
```

Before tagging, regenerate everything so the report's git commit field matches:

```bash
python -m pytest -v
python scripts/evaluate.py --repeats 5
python scripts/run_scenarios.py
python scripts/capture_screenshots.py
python scripts/build_report.py
git add -A && git commit -m "Regenerate evaluation, transcripts and report"
git tag -a assignment-1 -m "Phase I submission"
git push origin main --tags
```

Keep the repository private and add the faculty as collaborators. Never commit `.env`, `runtime/` or credentials.
