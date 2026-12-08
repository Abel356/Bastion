import json
import subprocess
import sys
from pathlib import Path

import pytest


def test_offline_smoke_passes_without_credentials(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("COHERE_API_KEY", raising=False)
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parents[1]))
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./configured.db")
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
