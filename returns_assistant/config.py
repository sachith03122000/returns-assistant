"""Central configuration. All values can be overridden with environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (no extra dependency). Existing environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(PROJECT_ROOT / ".env")


@dataclass
class Settings:
    # A fixed "today" makes every run reproducible (return windows and pickup dates depend on it).
    reference_date: date = field(
        default_factory=lambda: date.fromisoformat(os.getenv("RA_REFERENCE_DATE", "2026-12-11"))
    )
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("RA_DATA_DIR", PROJECT_ROOT / "data")))
    runtime_dir: Path = field(default_factory=lambda: Path(os.getenv("RA_RUNTIME_DIR", PROJECT_ROOT / "runtime")))
    # Optional LLM fallback for entity extraction: "none" (default, fully offline) or "anthropic".
    llm_provider: str = field(default_factory=lambda: os.getenv("RA_LLM_PROVIDER", "none").lower())
    llm_model: str = field(default_factory=lambda: os.getenv("RA_LLM_MODEL", "claude-opus-5-5"))
    llm_timeout_s: float = field(default_factory=lambda: float(os.getenv("RA_LLM_TIMEOUT_S", "20")))


def get_settings() -> Settings:
    return Settings()
