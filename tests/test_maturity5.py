from pathlib import Path

from validation.laboratory import run_criteria
from validation.screening_study import load_accidents, run_study, screen_row


def test_screening_quality_gate_blocks_missing_cause():
    result = screen_row({
        "year": 2021,
        "cause": "UNREPORTED",
        "commodity": "CRUDE OIL",
        "item_involved": "PIPE",
        "serious": False,
        "fatalities": 0,
    })
    assert result["accepted"] is False
    assert "cause" in result["missing_fields"]


def test_screening_excludes_release_and_cost_from_inputs():
    low = screen_row({
        "year": 2021,
        "cause": "CORROSION",
        "commodity": "CRUDE OIL",
        "item_involved": "PIPE",
        "significant": False,
        "release_bbl": 0.1,
        "cost_current_usd": 10.0,
    })
    high = screen_row({
        "year": 2021,
        "cause": "CORROSION",
        "commodity": "CRUDE OIL",
        "item_involved": "PIPE",
        "significant": True,
        "release_bbl": 50000.0,
        "cost_current_usd": 1e9,
    })
    assert low["accepted"] and high["accepted"]
    assert low["risk_score"] == high["risk_score"]
    assert low["compliance_status"] == "internal_screening"


def test_maturity5_study_writes_results(tmp_path, monkeypatch):
    accidents = load_accidents()
    assert len(accidents) >= 1000
    results = run_study(seed=7)
    path = Path("results/results.json")
    assert path.exists()
    assert results["maturity_level"] == 5
    assert results["software_integrity"]["api_581_conformance_claimed"] is False
    assert results["software_integrity"]["replay_match_rate"] == 1.0
    auc = results["held_out"]["baselines"]["illustrative_rbi_matrix"]["roc_auc"]["point"]
    assert auc is not None
    assert auc > 0.5
    assert results["figures"]


def test_laboratory_loop_still_passes():
    report = run_criteria()
    failed = [item for item in report["criteria"] if not item["passed"]]
    assert not failed, failed
