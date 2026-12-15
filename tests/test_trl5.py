"""Compatibility tests for the legacy module name."""

from validation.laboratory import run_criteria


def test_laboratory_loop_passes():
    report = run_criteria()
    failed = [item for item in report["criteria"] if not item["passed"]]
    assert not failed, failed
