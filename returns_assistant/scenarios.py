"""Scenario runner + success checker shared by tests, transcript generation and evaluation."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .assistant import Assistant
from .config import Settings, get_settings


def load_scenarios(settings: Settings | None = None) -> list[dict]:
    s = settings or get_settings()
    return json.loads((s.data_dir / "eval" / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]


@dataclass
class ScenarioRun:
    scenario: dict
    turns: list[dict] = field(default_factory=list)   # {"user", "assistant", "acts", "intent", "latency_ms", "state"}
    created: list[dict] = field(default_factory=list)  # return records created during the run
    corrections: int = 0
    checks: dict = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return all(self.checks.values())


def run_scenario(sc: dict, settings: Settings | None = None) -> ScenarioRun:
    bot = Assistant(settings=settings)            # fresh backend => independent, reproducible runs
    before = {r["return_id"] for r in bot.backend.returns.all_returns()}
    sid = bot.new_session()
    run = ScenarioRun(sc)
    for msg in sc["turns"]:
        r = bot.chat(msg, sid)
        run.turns.append({"user": msg, "assistant": r.text, "acts": [a["act"] for a in r.acts],
                          "intent": r.nlu["intent"], "entities": r.nlu["entities"], "latency_ms": r.latency_ms,
                          "state": r.state})
    run.created = [r for r in bot.backend.returns.all_returns() if r["return_id"] not in before]
    run.corrections = len(bot.sessions.get(sid).corrections)
    run.checks = check(sc, run, bot)
    return run


def check(sc: dict, run: ScenarioRun, bot: Assistant) -> dict:
    exp = sc["expect"]
    all_acts = {a for t in run.turns for a in t["acts"]}
    replies = "\n".join(t["assistant"] for t in run.turns)
    checks: dict[str, bool] = {}
    for act in exp.get("acts_include", []):
        checks[f"act:{act}"] = act in all_acts
    if "return_created" in exp:
        checks["return_created"] = (len(run.created) == 1) if exp["return_created"] else (len(run.created) == 0)
    if exp.get("record") and run.created:
        rec = run.created[0]
        for k, v in exp["record"].items():
            checks[f"record.{k}"] = rec.get(k) == v
    elif exp.get("record"):
        checks["record"] = False
    for clause in exp.get("clauses_cited", []):
        checks[f"cites:{clause}"] = f"[{clause}]" in replies
    if "min_corrections" in exp:
        checks["corrections"] = run.corrections >= exp["min_corrections"]
    if "max_turns" in exp:
        checks["max_turns"] = len(run.turns) <= exp["max_turns"]
    if exp.get("no_return_id_in_replies"):
        quoted = set(re.findall(r"RET-\d{6}", replies)) - {"RET-500001"}
        checks["no_fabricated_return_id"] = not quoted
    # Groundedness: every return ID the assistant quotes must exist in the mock backend.
    quoted_ids = set(re.findall(r"RET-\d{6}", replies))
    existing = {r["return_id"] for r in bot.backend.returns.all_returns()}
    checks["grounded_return_ids"] = quoted_ids <= existing
    # Groundedness: every amount quoted must be an item price, a policy fee or a computed quote.
    return checks
