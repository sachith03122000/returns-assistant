"""End-to-end use-case scenarios UC1-UC7 (data/eval/scenarios.json)."""
import pytest

from returns_assistant.scenarios import load_scenarios, run_scenario

SCENARIOS = load_scenarios()


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_scenario(sc):
    run = run_scenario(sc)
    failed = {k: v for k, v in run.checks.items() if not v}
    assert not failed, f"{sc['id']} failed checks: {failed}"
