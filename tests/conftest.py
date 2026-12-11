import os
import sys
import tempfile
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Keep test runs isolated from the developer's runtime/ folder and fully offline.
os.environ.setdefault("RA_RUNTIME_DIR", tempfile.mkdtemp(prefix="ra-test-"))
os.environ["RA_LLM_PROVIDER"] = "none"
os.environ["RA_REFERENCE_DATE"] = "2026-12-11"

from returns_assistant.assistant import Assistant  # noqa: E402
from returns_assistant.nlu.parser import NLU  # noqa: E402
from returns_assistant.services.backend import Backend  # noqa: E402

TODAY = date(2026, 12, 11)


@pytest.fixture
def backend():
    return Backend.from_settings()


@pytest.fixture
def nlu():
    return NLU(TODAY)


@pytest.fixture
def bot():
    return Assistant()


@pytest.fixture
def talk(bot):
    """talk(msg) -> Reply, all in one session."""
    sid = bot.new_session()

    def _talk(msg):
        return bot.chat(msg, sid)

    _talk.bot = bot
    _talk.sid = sid
    return _talk
