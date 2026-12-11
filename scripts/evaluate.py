"""Reproducible evaluation: NLU, policy retrieval, end-to-end task success and latency.

    python scripts/evaluate.py --repeats 5

Writes reports/eval_results.json (all numbers) and reports/eval_summary.md (tables for the report).
"""
from __future__ import annotations

import argparse
import importlib.metadata as md
import json
import platform
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from returns_assistant.config import get_settings  # noqa: E402
from returns_assistant.nlu.parser import NLU  # noqa: E402
from returns_assistant.policy.retriever import PolicyRetriever  # noqa: E402
from returns_assistant.scenarios import load_scenarios, run_scenario  # noqa: E402


def environment() -> dict:
    def ver(p):
        try:
            return md.version(p)
        except md.PackageNotFoundError:
            return "not installed"
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                                text=True, timeout=5).stdout.strip() or "uncommitted"
    except Exception:
        commit = "n/a"
    s = get_settings()
    return {
        "timestamp": datetime.now().isoformat(timespec="seconds"), "git_commit": commit,
        "python": sys.version.split()[0], "platform": platform.platform(), "machine": platform.machine(),
        "packages": {p: ver(p) for p in ["fastapi", "uvicorn", "pydantic", "pytest", "httpx"]},
        "reference_date": s.reference_date.isoformat(), "llm_provider": s.llm_provider,
        "nlu": "rule-based (regex lexicons + precedence intent rules)", "retrieval": "BM25 (k1=1.5, b=0.75), extractive",
        "model_quantization": "n/a (no neural model in the default configuration)", "batch_size": 1,
    }


def eval_nlu(today) -> dict:
    nlu = NLU(today)
    rows = [json.loads(l) for l in (ROOT / "data/eval/nlu_testset.jsonl").read_text().splitlines() if l.strip()]
    tp = fp = fn = 0
    per_intent = defaultdict(lambda: Counter())
    errors, frame_ok, intent_ok = [], 0, 0
    for r in rows:
        out = nlu.parse(r["text"]).to_dict()
        gold, pred = r["entities"], out["entities"]
        g, p = set(gold.items()), set(pred.items())
        tp += len(g & p); fp += len(p - g); fn += len(g - p)
        ok_i = out["intent"] == r["intent"]
        intent_ok += ok_i
        frame_ok += ok_i and g == p
        per_intent[r["intent"]]["support"] += 1
        per_intent[r["intent"]]["tp"] += ok_i
        per_intent[out["intent"]]["pred"] += 1
        if not ok_i or g != p:
            errors.append({"text": r["text"], "gold_intent": r["intent"], "pred_intent": out["intent"],
                           "gold": gold, "pred": pred})
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1s = []
    for c in per_intent.values():
        if c["support"] == 0:
            continue
        pi = c["tp"] / c["pred"] if c["pred"] else 0.0
        ri = c["tp"] / c["support"]
        f1s.append(2 * pi * ri / (pi + ri) if pi + ri else 0.0)
    return {
        "n": len(rows), "intent_accuracy": intent_ok / len(rows), "intent_macro_f1": statistics.mean(f1s),
        "slot_precision": prec, "slot_recall": rec, "slot_f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
        "frame_exact_match": frame_ok / len(rows), "errors": errors,
    }


def eval_retrieval() -> dict:
    s = get_settings()
    r = PolicyRetriever(s.data_dir / "policy" / "returns_policy.md")
    rows = [json.loads(l) for l in (ROOT / "data/eval/policy_qa.jsonl").read_text().splitlines() if l.strip()]
    top1 = top2 = refuse_ok = answerable = unanswerable = 0
    errors = []
    for row in rows:
        ans = r.answer(row["q"])
        if row["clause"] is None:
            unanswerable += 1
            refuse_ok += not ans["found"]
            if ans["found"]:
                errors.append({"q": row["q"], "gold": None, "pred": ans["clause"]})
            continue
        answerable += 1
        hits = [c for c, _ in ans["hits"]]
        top1 += ans["found"] and ans["clause"] == row["clause"]
        top2 += row["clause"] in hits[:2]
        if not (ans["found"] and ans["clause"] == row["clause"]):
            errors.append({"q": row["q"], "gold": row["clause"], "pred": ans.get("clause"), "hits": ans["hits"]})
    return {"n_answerable": answerable, "n_unanswerable": unanswerable, "top1_accuracy": top1 / answerable,
            "recall_at_2": top2 / answerable, "correct_refusal_rate": refuse_ok / unanswerable if unanswerable else None,
            "errors": errors}


def pct(values, q):
    vs = sorted(values)
    k = (len(vs) - 1) * q
    f, c = int(k), min(int(k) + 1, len(vs) - 1)
    return vs[f] + (vs[c] - vs[f]) * (k - f)


def eval_dialogue(repeats: int) -> dict:
    scenarios = load_scenarios()
    per = {}
    latencies = []
    for sc in scenarios:
        runs = []
        for _ in range(repeats):
            t0 = time.perf_counter()
            run = run_scenario(sc)
            wall = (time.perf_counter() - t0) * 1000
            lat = [t["latency_ms"] for t in run.turns]
            latencies += lat
            runs.append({"passed": run.passed, "checks_passed": sum(run.checks.values()), "checks_total": len(run.checks),
                         "turns": len(run.turns), "corrections": run.corrections, "wall_ms": wall, "lat": lat,
                         "failed": [k for k, v in run.checks.items() if not v]})
        per[sc["id"]] = {
            "title": sc["title"], "success_rate": sum(r["passed"] for r in runs) / repeats,
            "checks": f"{runs[0]['checks_passed']}/{runs[0]['checks_total']}", "turns": runs[0]["turns"],
            "corrections": runs[0]["corrections"], "failed_checks": runs[0]["failed"],
            "mean_turn_latency_ms": statistics.mean(l for r in runs for l in r["lat"]),
            "mean_scenario_wall_ms": statistics.mean(r["wall_ms"] for r in runs),
        }
    succ = [v["success_rate"] for v in per.values()]
    return {
        "repeats": repeats, "scenarios": per, "task_success_rate": statistics.mean(succ),
        "avg_turns": statistics.mean(v["turns"] for v in per.values()),
        "latency_ms": {"n_turns": len(latencies), "mean": statistics.mean(latencies), "p50": pct(latencies, 0.5),
                       "p95": pct(latencies, 0.95), "max": max(latencies)},
    }


def to_markdown(res: dict) -> str:
    e, n, r, d = res["environment"], res["nlu"], res["retrieval"], res["dialogue"]
    L = ["# Evaluation summary", "", f"Generated {e['timestamp']} · commit `{e['git_commit']}` · Python {e['python']} · {e['platform']}", "",
         "## Environment", "", "| Item | Value |", "|---|---|"]
    for k in ["reference_date", "llm_provider", "nlu", "retrieval", "model_quantization", "batch_size"]:
        L.append(f"| {k} | {e[k]} |")
    L.append(f"| packages | {', '.join(f'{k} {v}' for k, v in e['packages'].items())} |")
    L += ["", "## NLU (labelled set, n=%d)" % n["n"], "", "| Metric | Value |", "|---|---|",
          f"| Intent accuracy | {n['intent_accuracy']:.3f} |", f"| Intent macro-F1 | {n['intent_macro_f1']:.3f} |",
          f"| Slot precision | {n['slot_precision']:.3f} |", f"| Slot recall | {n['slot_recall']:.3f} |",
          f"| Slot F1 | {n['slot_f1']:.3f} |", f"| Frame exact match | {n['frame_exact_match']:.3f} |", "",
          "NLU errors:", ""]
    for err in n["errors"]:
        L.append(f"- \"{err['text']}\": gold {err['gold_intent']} {err['gold']} / predicted {err['pred_intent']} {err['pred']}")
    L += ["", f"## Policy retrieval (answerable n={r['n_answerable']}, unanswerable n={r['n_unanswerable']})", "",
          "| Metric | Value |", "|---|---|", f"| Top-1 clause accuracy | {r['top1_accuracy']:.3f} |",
          f"| Recall@2 | {r['recall_at_2']:.3f} |", f"| Correct refusal (unanswerable) | {r['correct_refusal_rate']:.3f} |", ""]
    for err in r["errors"]:
        L.append(f"- Miss: \"{err['q']}\" gold {err['gold']} predicted {err['pred']}")
    L += ["", f"## End-to-end scenarios ({d['repeats']} repeats each)", "",
          "| ID | Scenario | Success rate | Checks | Turns | Corrections | Mean turn latency (ms) |", "|---|---|---|---|---|---|---|"]
    for sid, v in d["scenarios"].items():
        L.append(f"| {sid} | {v['title']} | {v['success_rate']:.0%} | {v['checks']} | {v['turns']} | {v['corrections']} | {v['mean_turn_latency_ms']:.3f} |")
    lat = d["latency_ms"]
    L += ["", f"Task success rate: **{d['task_success_rate']:.0%}** · average turns per scenario: {d['avg_turns']:.1f}", "",
          f"Per-turn latency over {lat['n_turns']} turns (in-process, excludes HTTP): mean {lat['mean']:.3f} ms, "
          f"p50 {lat['p50']:.3f} ms, p95 {lat['p95']:.3f} ms, max {lat['max']:.3f} ms.", ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=5)
    args = ap.parse_args()
    s = get_settings()
    res = {"environment": environment(), "nlu": eval_nlu(s.reference_date), "retrieval": eval_retrieval(),
           "dialogue": eval_dialogue(args.repeats)}
    out = ROOT / "reports"
    out.mkdir(exist_ok=True)
    (out / "eval_results.json").write_text(json.dumps(res, indent=2, default=str))
    (out / "eval_summary.md").write_text(to_markdown(res))
    print(to_markdown(res))


if __name__ == "__main__":
    main()
