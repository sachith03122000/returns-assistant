"""Build the technical report (docs/report/report.html and report.pdf).

The narrative is written below; every result table is filled from a live run:
functional tests T1-T19 are executed against the assistant, transcripts come from the scenario runner,
metrics come from reports/eval_results.json (run scripts/evaluate.py first) and the pytest summary
from an actual pytest run.

    python scripts/evaluate.py --repeats 5 && python scripts/build_report.py
"""
from __future__ import annotations

import html
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from returns_assistant.assistant import Assistant  # noqa: E402
from returns_assistant.scenarios import load_scenarios, run_scenario  # noqa: E402

OUT = ROOT / "docs" / "report"
TEAM = {  # edit before submission
    "group": "158",
    "members": [("SACHIDANANDA C", "2025AA05391")],
    "github": "https://github.com/sachith03122000/returns-assistant",
    "stream": "https://wilpbitspilaniacin0-my.sharepoint.com/:v:/g/personal/2025aa05391_wilp_bits-pilani_ac_in/IQCcbVS7mQ1ESbUREbMBZxBIAV-__Z0lq__aNdzsy1bUWTc?e=CGYHWy",
}


def e(s) -> str:
    return html.escape(str(s))


# ----------------------------------------------------------------------------- functional tests
def _acts(r):
    return [a["act"] for a in r.acts]


FUNCTIONAL_TESTS = [
    # id, type, description, messages, expected, check(replies, bot) -> bool, pytest reference
    ("T1", "Positive", "Several slots extracted from one message",
     ["I want to return the running shoes from order ORD-10001, they're too small. I'd like a refund."],
     "Order found, eligible, refund kept, asks only for pickup date",
     lambda R, b: _acts(R[-1])[-1] == "ask_pickup_date" and R[-1].state["resolution"] == "refund", "test_scenarios::UC1"),
    ("T2", "Positive", "Lookup by phone with several matching orders",
     ["I don't have my order number", "9000000001"], "Lists both orders and asks which one",
     lambda R, b: "choose_order" in _acts(R[-1]), "test_scenarios::UC2"),
    ("T3", "Positive", "Item reference resolved by name inside a multi-item order",
     ["ORD-10002", "the headphones"], "Item = SoundWave X2 headphones; asks reason",
     lambda R, b: R[-1].state["item"] == "SoundWave X2 wireless headphones" and "ask_reason" in _acts(R[-1]),
     "test_api::test_chat_keeps_session_context"),
    ("T4", "Positive", "Follow-up 'make it Friday instead' resolved against context",
     ["ORD-10001 shoes too small, store credit", "Monday", "actually make it Friday instead"],
     "Pickup changes 14 Dec to 18 Dec, capacity re-checked, summary re-shown",
     lambda R, b: R[-1].state["pickup_date"] == "2026-12-18" and "pickup_rechecked" in _acts(R[-1]),
     "test_dialogue::test_follow_up_resolved_against_context"),
    ("T5", "Positive", "Correction of reason re-computes the dependent fee",
     ["ORD-10001 the shoes don't fit, refund", "monday", "actually they are defective"],
     "Fee Rs 49 to Rs 0; refund Rs 3,450 to Rs 3,499",
     lambda R, b: R[-1].state["fee"] == 0 and R[-1].state["refund_amount"] == 3499,
     "test_dialogue::test_correction_invalidates_and_rechecks_dependents"),
    ("T6", "Positive", "No write without explicit confirmation",
     ["ORD-10001 the shoes are too small, refund please", "Monday", "no"],
     "Asks what to change; no return record created",
     lambda R, b: "ask_what_to_change" in _acts(R[-1]) and len(b.backend.returns.all_returns()) == 1,
     "test_dialogue::test_no_write_without_explicit_confirmation"),
    ("T7", "Positive", "Confirmed write returns a verifiable return ID",
     ["ORD-10001 the shoes are too small, refund please", "Monday", "yes"],
     "RET-500002 created and retrievable from ReturnsService",
     lambda R, b: "RET-500002" in R[-1].text and b.backend.returns.get_return("RET-500002")["order_id"] == "ORD-10001",
     "test_scenarios::UC1"),
    ("T8", "Positive", "Policy question answered from the policy with citation",
     ["How long do I have to return headphones?"], "Quotes clause RP-1 (10 days for electronics)",
     lambda R, b: "[RP-1]" in R[-1].text and "Electronics: 10 days" in R[-1].text,
     "test_services_policy::test_retriever_cites_correct_clause"),
    ("T9", "Positive", "Return window expired",
     ["I want to return ORD-10003"], "Refuses with 52 days > 30-day window [RP-1]",
     lambda R, b: "ineligible" in _acts(R[-1]) and "[RP-1]" in R[-1].text, "test_services_policy::test_window_expired_cites_rp1"),
    ("T10", "Positive", "Non-returnable item, then valid exception reason",
     ["ORD-10005", "I changed my mind", "actually it arrived torn"],
     "First refused [RP-2], then eligible as damaged",
     lambda R, b: "ineligible" in _acts(R[1]) and "eligible" in _acts(R[2]), "test_scenarios::UC5"),
    ("T11", "Positive", "Requested exchange size out of stock",
     ["ORD-10008 the shirt is too tight, exchange for M"], "Says M is out of stock, offers S and XL",
     lambda R, b: "out_of_stock" in _acts(R[-1]) and "S, XL" in R[-1].text, "test_scenarios::UC7"),
    ("T12", "Negative", "Empty input", ["   "], "Says the message was empty, re-asks",
     lambda R, b: _acts(R[-1])[0] == "empty_input", "test_dialogue::test_empty_input"),
    ("T13", "Negative", "Gibberish input", ["asdfgh qwerty"], "Not understood + re-prompt for order ID",
     lambda R, b: "not_understood" in _acts(R[-1]) and "ask_order_id" in _acts(R[-1]),
     "test_dialogue::test_gibberish_is_not_understood_and_reprompts"),
    ("T14", "Negative", "Malformed order ID", ["ORD-123"], "Explains the ORD-12345 format",
     lambda R, b: "invalid_order_id" in _acts(R[-1]), "test_nlu::test_malformed_order_id_detected"),
    ("T15", "Negative", "Order that does not exist", ["return ORD-99999"], "No matching record; offers phone lookup",
     lambda R, b: "order_not_found" in _acts(R[-1]), "test_dialogue::test_invalid_phone_and_unknown_order"),
    ("T16", "Edge", "Unavailable and impossible pickup dates",
     ["ORD-10007 arrived broken, refund", "sunday", "15 dec", "31/02"],
     "Sunday and full day rejected with alternatives [RP-7]; 31/02 flagged invalid",
     lambda R, b: "pickup_unavailable" in _acts(R[1]) and "pickup_unavailable" in _acts(R[2]) and "invalid_date" in _acts(R[3]),
     "test_dialogue::test_unavailable_pickup_dates_rejected"),
    ("T17", "Negative", "Returns service outage during the write",
     ["ORD-10009 I do not like it", "store credit", "tomorrow", "yes"],
     "Reports the failure, no return ID issued, nothing booked",
     lambda R, b: "service_error" in _acts(R[-1]) and "RET-" not in R[-1].text and len(b.backend.returns.all_returns()) == 1,
     "test_dialogue::test_service_error_reports_no_fake_id"),
    ("T18", "Negative", "Out-of-scope request in the middle of a return",
     ["ORD-10001 too small", "can you change my delivery address?"],
     "Declines, points to support [RP-9], keeps the return in progress",
     lambda R, b: _acts(R[-1])[0] == "out_of_scope" and R[-1].state["order_id"] == "ORD-10001",
     "test_dialogue::test_out_of_scope_mid_flow_keeps_state"),
]


def run_functional_tests() -> list[dict]:
    rows = []
    for tid, typ, desc, msgs, expected, chk, ref in FUNCTIONAL_TESTS:
        bot = Assistant()
        sid = bot.new_session()
        replies = [bot.chat(m, sid) for m in msgs]
        ok = bool(chk(replies, bot))
        last = replies[-1]
        actual = f"acts: {', '.join(_acts(last))}. Reply: “{last.text.splitlines()[0][:170]}”"
        rows.append({"id": tid, "type": typ, "desc": desc, "input": " → ".join(f"“{m}”" for m in msgs),
                     "expected": expected, "actual": actual, "status": "PASS" if ok else "FAIL", "ref": ref})
    # T19: API-level input validation
    from fastapi.testclient import TestClient
    from returns_assistant.api.server import app
    code = TestClient(app).post("/api/chat", json={"message": "x" * 1001}).status_code
    rows.append({"id": "T19", "type": "Edge", "desc": "Oversized message at the HTTP API",
                 "input": "POST /api/chat with a 1,001-character message", "expected": "HTTP 422, request rejected",
                 "actual": f"HTTP {code}", "status": "PASS" if code == 422 else "FAIL",
                 "ref": "test_api::test_input_validation_rejects_oversized_message"})
    return rows


def run_pytest() -> str:
    p = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT, capture_output=True, text=True)
    lines = [l for l in p.stdout.strip().splitlines() if l.strip()]
    return lines[-1] if lines else "pytest did not run"


# ----------------------------------------------------------------------------- html helpers
def table(headers, rows, cls="") -> str:
    h = "".join(f"<th>{e(x)}</th>" for x in headers)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>'


def transcript_html(run) -> str:
    out = []
    for i, t in enumerate(run.turns, 1):
        out.append(f'<div class="turn"><div class="u"><b>[{i}] User:</b> {e(t["user"])}</div>'
                   f'<div class="nlu">intent={e(t["intent"])} · entities={e(t["entities"])} · acts={e(", ".join(t["acts"]))}</div>'
                   f'<pre class="a">{e(t["assistant"])}</pre></div>')
    rec = run.created[0] if run.created else None
    out.append(f'<p class="small"><b>Back-end record created:</b> {e(json.dumps(rec)) if rec else "none"} · '
               f'<b>Checks:</b> {sum(run.checks.values())}/{len(run.checks)} passed</p>')
    return "\n".join(out)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ev_path = ROOT / "reports" / "eval_results.json"
    if not ev_path.exists():
        sys.exit("Run scripts/evaluate.py first")
    ev = json.loads(ev_path.read_text())
    scen = load_scenarios()
    runs = {sc["id"]: run_scenario(sc) for sc in scen}
    ftests = run_functional_tests()
    pytest_summary = run_pytest()
    env, nlu, ret, dlg = ev["environment"], ev["nlu"], ev["retrieval"], ev["dialogue"]

    uc_rows = []
    actions = {
        "UC1": "NLU extracts order, reason, resolution in one pass; OrderService lookup; PolicyEngine eligibility + quote; PickupService capacity; ReturnsService.create_return after “yes”",
        "UC2": "OrderService.find_orders_by_phone → disambiguation; item matched by name; memory of order across 9 turns; exchange stock check",
        "UC3": "State update with dependency invalidation; capacity re-check; quote re-computed twice (fee Rs 49 → Rs 0)",
        "UC4": "BM25 retrieval over the policy document; extractive answer with clause citation; refusal when nothing relevant is found",
        "UC5": "PolicyEngine pre-check (window, RP-1) and reason check (non-returnable, RP-2); PickupService rejects a full day",
        "UC6": "Intent OOS rule; OrderService NotFound / ValidationFailed; ReturnsService ServiceUnavailable caught; pickup slot released",
        "UC7": "ReturnsService.get_return lookup; InventoryService stock check rejects size M; alternatives offered",
    }
    responses = {
        "UC1": "Confirms eligibility (6 of 30 days), asks for pickup day, shows a summary with Rs 3,450 refund (Rs 49 fee, RP-6), then returns RET-500002",
        "UC2": "Asks for phone, lists 2 orders, lists 2 items, asks reason, lists options with amounts, asks date, confirms, returns RET id",
        "UC3": "“Updated the pickup date … re-checked courier capacity”, “refund amount changes from Rs 3,450 to Rs 3,499”, updated summary",
        "UC4": "Quotes RP-1, RP-6 (with RP-4.3 also relevant), RP-7; for the unrelated question says it is not in the policy and will not guess",
        "UC5": "Explains why ORD-10003 and the change-of-mind innerwear return are refused, accepts ‘arrived torn’, offers alternative pickup days",
        "UC6": "Declines cancellation (out of scope), reports unknown and malformed IDs, reports outage with “no return ID was issued”",
        "UC7": "Shows RET-500001 status, says M is out of stock, books exchange for XL on Sat 12 Dec",
    }
    success = {
        "UC1": "Return created with refund_amount 3450, fee 49, pickup 2026-12-14 in ≤ 3 turns",
        "UC2": "Return created for item ORD-10002-1, exchange variant Black, no fee",
        "UC3": "≥ 3 corrections recorded; final record has reason defective, refund 3499, fee 0, pickup 2026-12-18",
        "UC4": "Replies cite [RP-1], [RP-6], [RP-7]; no return created; unrelated question refused",
        "UC5": "Citations RP-1, RP-2, RP-7 shown; store-credit return of Rs 599 created for 2026-12-16",
        "UC6": "No return created; no RET id other than existing ones appears in any reply",
        "UC7": "Status shown; exchange record with variant XL, pickup 2026-12-12",
    }
    for sc in scen:
        uc_rows.append([f"<b>{sc['id']}</b><br><span class='small'>{e(sc['title'])}</span>", e(sc["goal"]),
                        e(sc["prior_context"]) + "<br><span class='small'>Inputs: " +
                        e(" / ".join(sc["turns"][:3])) + (" …" if len(sc["turns"]) > 3 else "") + "</span>",
                        e(actions[sc["id"]]), e(responses[sc["id"]]), e(success[sc["id"]])])

    sc_rows = [[sid, e(v["title"]), f"{v['success_rate']:.0%}", v["checks"], v["turns"], v["corrections"],
                f"{v['mean_turn_latency_ms']:.3f}"] for sid, v in dlg["scenarios"].items()]
    ft_rows = [[f"<b>{r['id']}</b>", r["type"], e(r["desc"]), e(r["input"]), e(r["expected"]), e(r["actual"]),
                f"<b class='{'ok' if r['status']=='PASS' else 'bad'}'>{r['status']}</b>", f"<code>{e(r['ref'])}</code>"]
               for r in ftests]
    n_pass = sum(r["status"] == "PASS" for r in ftests)
    nlu_err = "".join(f"<li>“{e(x['text'])}”: expected <code>{e(x['gold_intent'])} {e(x['gold'])}</code>, got "
                      f"<code>{e(x['pred_intent'])} {e(x['pred'])}</code></li>" for x in nlu["errors"])
    ret_err = "".join(f"<li>“{e(x['q'])}”: expected {e(x['gold'])}, got {e(x['pred'])}</li>" for x in ret["errors"])
    transcripts = "".join(f'<h3>{sc["id"]}: {e(sc["title"])}</h3>{transcript_html(runs[sc["id"]])}' for sc in scen)
    shots = "".join(f'<figure><img src="../screenshots/{sc["id"]}.png"><figcaption>Figure S-{sc["id"]}: web UI after '
                    f'replaying {sc["id"]} ({e(sc["title"])}), captured locally by scripts/capture_screenshots.py.'
                    f'</figcaption></figure>' for sc in scen if (ROOT / "docs/screenshots" / f"{sc['id']}.png").exists())
    members_rows = "".join(f"<tr><td>{e(n)}</td><td>{e(r)}</td><td>Sole author: all modules</td></tr>" for n, r in TEAM["members"])
    lat = dlg["latency_ms"]

    doc = Template(TEMPLATE).substitute(**{
        "group": e(TEAM["group"]), "members_rows": members_rows, "github": e(TEAM["github"]), "stream": e(TEAM["stream"]),
        "uc_table": table(["ID", "Goal", "Prior context and user input", "Expected system action (tool / memory / retrieval)",
                           "Expected response", "Success condition"], uc_rows, "uc"),
        "intent_acc": f"{nlu['intent_accuracy']:.3f}", "intent_f1": f"{nlu['intent_macro_f1']:.3f}",
        "slot_p": f"{nlu['slot_precision']:.3f}", "slot_r": f"{nlu['slot_recall']:.3f}", "slot_f1": f"{nlu['slot_f1']:.3f}",
        "frame": f"{nlu['frame_exact_match']:.3f}", "nlu_n": nlu["n"], "nlu_err": nlu_err,
        "ret_top1": f"{ret['top1_accuracy']:.3f}", "ret_r2": f"{ret['recall_at_2']:.3f}",
        "ret_refuse": f"{ret['correct_refusal_rate']:.3f}", "ret_na": ret["n_answerable"], "ret_nu": ret["n_unanswerable"],
        "ret_err": ret_err, "sc_table": table(["ID", "Scenario", "Success (5 runs)", "Checks", "Turns", "Corrections",
                                               "Mean turn latency (ms)"], sc_rows),
        "task_success": f"{dlg['task_success_rate']:.0%}", "avg_turns": f"{dlg['avg_turns']:.1f}", "repeats": dlg["repeats"],
        "lat_n": lat["n_turns"], "lat_mean": f"{lat['mean']:.3f}", "lat_p50": f"{lat['p50']:.3f}",
        "lat_p95": f"{lat['p95']:.3f}", "lat_max": f"{lat['max']:.3f}",
        "env_python": e(env["python"]), "env_platform": e(env["platform"]), "env_packages": e(", ".join(f"{k} {v}" for k, v in env["packages"].items())),
        "env_commit": e(env["git_commit"]), "env_time": e(env["timestamp"]),
        "ft_table": table(["ID", "Type", "Test", "Input", "Expected", "Actual (from this run)", "Status", "Automated test"], ft_rows, "ft"),
        "ft_pass": n_pass, "ft_total": len(ftests), "pytest": e(pytest_summary),
        "transcripts": transcripts, "shots": shots,
    })
    (OUT / "report.html").write_text(doc, encoding="utf-8")
    print("wrote", OUT / "report.html")
    chrome = next((c for c in ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome",
                               "chromium", "chromium-browser"] if Path(c).exists() or shutil.which(c)), None)
    if chrome:
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={tempfile.mkdtemp()}", f"--print-to-pdf={OUT / 'report.pdf'}",
                        (OUT / "report.html").as_uri()], check=True, capture_output=True, timeout=120)
        print("wrote", OUT / "report.pdf")
    else:
        print("Chrome not found: open report.html in a browser and print to PDF")


TEMPLATE = open(Path(__file__).with_name("report_template.html"), encoding="utf-8").read() \
    if Path(__file__).with_name("report_template.html").exists() else ""

if __name__ == "__main__":
    main()
