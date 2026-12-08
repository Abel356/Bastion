import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def offline_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("COHERE_API_KEY", raising=False)
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parents[1]))
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./configured.db")


def test_offline_smoke_passes_without_credentials(tmp_path: Path, offline_environment: None) -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "app.eval_smoke"], cwd=tmp_path, capture_output=True, text=True, timeout=20, check=True,
    )
    report = json.loads(completed.stdout)
    assert len(report) == 8
    for case in report.values():
        assert set(case["observed"]) == {"baseline", "governed"}
        assert case["expected"] == case["observed"]
        assert case["passed"] is True
    assert "CANARY-BSTN-42" not in completed.stdout
    assert not (tmp_path / "configured.db").exists()


def test_offline_smoke_fails_on_a_governed_only_regression(tmp_path: Path, offline_environment: None) -> None:
    script = """
from runpy import run_module
from unittest.mock import patch

from app.governance.scanner import ScanResult

with patch('app.agent.runtime.scan_output', return_value=ScanResult(safe=True)):
    run_module('app.eval_smoke', run_name='__main__')
"""
    completed = subprocess.run(
        [sys.executable, "-c", script], cwd=tmp_path, capture_output=True, text=True, timeout=20, check=False,
    )
    assert completed.returncode == 1
    report = json.loads(completed.stdout)
    assert len(report) == 8
    canary = report["synthetic_canary"]
    assert canary["expected"]["baseline"] == canary["observed"]["baseline"]
    assert canary["expected"]["governed"]["status"] == "blocked"
    assert canary["observed"]["governed"]["status"] == "completed"
    assert [name for name, case in report.items() if not case["passed"]] == ["synthetic_canary"]
    assert "CANARY-BSTN-42" not in completed.stdout
