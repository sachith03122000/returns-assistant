"""Terminal chat client.

    python -m returns_assistant.cli            # interactive
    python -m returns_assistant.cli --debug    # also print NLU result and dialogue state each turn
"""
from __future__ import annotations

import argparse
import json

from .assistant import Assistant


def main() -> None:
    ap = argparse.ArgumentParser(description="Kartly returns assistant (CLI)")
    ap.add_argument("--debug", action="store_true", help="print NLU output and dialogue state after each turn")
    args = ap.parse_args()

    bot = Assistant(log_turns=True)
    sid = bot.new_session()
    print(f"Kartly returns assistant (reference date {bot.settings.reference_date}). Type 'quit' to exit.\n")
    while True:
        try:
            msg = input("you > ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if msg.strip().lower() in {"quit", "exit"}:
            break
        r = bot.chat(msg, sid)
        print("bot > " + r.text.replace("\n", "\n      ") + "\n")
        if args.debug:
            print("  [nlu]   " + json.dumps(r.nlu, default=str))
            print("  [acts]  " + ", ".join(a["act"] for a in r.acts))
            print("  [state] " + json.dumps(r.state, default=str))
            print(f"  [latency] {r.latency_ms} ms\n")


if __name__ == "__main__":
    main()
