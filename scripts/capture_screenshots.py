"""Capture screenshots of the real web app replaying each use case (docs/screenshots/<ID>.png).

For each scenario a fresh server is started (so mock data is reset), the page /?demo=<ID> sends the
scripted user turns to the real /api/chat endpoint, and headless Chrome saves a screenshot.

    python scripts/capture_screenshots.py [--chrome /path/to/chrome]
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from returns_assistant.scenarios import load_scenarios  # noqa: E402

CANDIDATES = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome", "chromium",
              "chromium-browser", "chrome"]


def find_chrome(explicit: str | None) -> str:
    for c in ([explicit] if explicit else []) + CANDIDATES:
        if c and (Path(c).exists() or shutil.which(c)):
            return c
    sys.exit("Chrome/Chromium not found; pass --chrome")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chrome")
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()
    chrome = find_chrome(args.chrome)
    out = ROOT / "docs" / "screenshots"
    out.mkdir(parents=True, exist_ok=True)
    for sc in load_scenarios():
        if args.only and sc["id"] not in args.only:
            continue
        port = free_port()
        env = dict(os.environ, RA_RUNTIME_DIR=tempfile.mkdtemp(prefix="ra-shot-"))
        srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "returns_assistant.api.server:app", "--port", str(port)],
                               cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(50):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=0.5)
                    break
                except Exception:
                    time.sleep(0.2)
            target = out / f"{sc['id']}.png"
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1400,1000",
                            f"--user-data-dir={tempfile.mkdtemp(prefix='ra-chrome-')}",
                            "--virtual-time-budget=8000", f"--screenshot={target}",
                            f"http://127.0.0.1:{port}/?demo={sc['id']}"],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            print(f"{sc['id']}: {target.relative_to(ROOT)}")
        finally:
            srv.terminate()
            srv.wait(timeout=10)


if __name__ == "__main__":
    main()
