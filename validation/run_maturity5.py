"""One-command maturity level 5 evidence: screening study + laboratory loop."""

from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from validation.laboratory import render_report, run_criteria
from validation.screening_study import RESULTS_PATH, run_study

LAB_REPORT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "validation"
    / "MATURITY_LEVEL_5_LAB_REPORT.md"
)
STUDY_REPORT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "validation"
    / "MATURITY_LEVEL_5_STUDY_REPORT.md"
)


def _study_markdown(results: dict) -> str:
    held = results["held_out"]
    primary = held["baselines"]["illustrative_rbi_matrix"]
    auc = primary["roc_auc"]
    lines = [
        "# Maturity level 5 screening study report",
        "",
        f"Generated {results['generated_at_utc']}.",
        "",
        results["claim"],
        "",
        "## Dataset",
        "",
        f"- Accidents (deduplicated): {results['dataset']['n_accidents_deduplicated']}",
        f"- Accepted after quality gate: {results['dataset']['n_accepted_after_quality_gate']}",
        f"- Blocked: {results['dataset']['n_blocked_missing_provenance']}",
        f"- Years: {results['dataset']['year_min']}–{results['dataset']['year_max']}",
        f"- Zip SHA-256: `{results['dataset'].get('zip_sha256')}`",
        f"- License: {results['dataset']['license']}",
        "",
        "## Held-out temporal split",
        "",
        f"- Train: {held['train_years']} (n={held['n_train']})",
        f"- Test: {held['test_years']} (n={held['n_test']})",
        f"- Test SIGNIFICANT rate: {held['test_positive_rate']:.4f}",
        (
            f"- Illustrative RBI ROC-AUC: {auc['point']:.3f} "
            f"(95% CI {auc['ci95_low']:.3f}–{auc['ci95_high']:.3f})"
            if auc["point"] is not None and auc["ci95_low"] is not None
            else "- Illustrative RBI ROC-AUC: unavailable"
        ),
        (
            f"- Top-20% enrichment vs base: "
            f"{primary['enrichment_top20']['enrichment_vs_base']:.2f}×"
        ),
        "",
        "## Software integrity",
        "",
        f"- Replay match rate: {results['software_integrity']['replay_match_rate']:.3f}",
        f"- API 581 conformance claimed: {results['software_integrity']['api_581_conformance_claimed']}",
        "",
        "## Limits",
        "",
    ]
    for item in results["limits"]:
        lines.append(f"- {item}")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    results = run_study()
    STUDY_REPORT.parent.mkdir(parents=True, exist_ok=True)
    STUDY_REPORT.write_text(_study_markdown(results), encoding="utf-8")
    print(f"Wrote {RESULTS_PATH}")
    print(f"Wrote {STUDY_REPORT}")

    lab = run_criteria()
    LAB_REPORT.write_text(render_report(lab), encoding="utf-8")
    print(f"Wrote {LAB_REPORT}")
    for item in lab["criteria"]:
        state = "PASS" if item["passed"] else "FAIL"
        print(f"{state} {item['code']} {item['detail']}")

    primary = results["held_out"]["baselines"]["illustrative_rbi_matrix"]["roc_auc"]["point"]
    replay_ok = results["software_integrity"]["replay_match_rate"] == 1.0
    study_ok = primary is not None and primary > 0.5 and replay_ok
    overall = study_ok and lab["passed"]
    print(json.dumps({
        "study_ok": study_ok,
        "lab_ok": lab["passed"],
        "overall": overall,
        "primary_roc_auc": primary,
    }))
    return 0 if overall else 1


if __name__ == "__main__":
    raise SystemExit(main())
