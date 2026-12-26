import json
from collections import Counter
from pathlib import Path

from scripts.evaluate import manifest, suite


def test_offline_benchmark_reproduces_committed_evidence() -> None:
    report = Path(__file__).resolve().parents[1] / "artifacts" / "eval" / "results.json"
    stored = json.loads(report.read_text(encoding="utf-8"))
    rows = suite()
    assert all(row["passed"] for row in rows)
    assert Counter(row["split"] for row in rows) == {"development": 64, "held_out": 64}
    assert len({(row["category"], row["persona"], row["target"]) for row in rows}) == 48
    assert rows == stored["runs"]
    assert manifest()["versions"] == stored["manifest"]["versions"]
