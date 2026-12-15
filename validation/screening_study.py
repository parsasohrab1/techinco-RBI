"""Held-out RBI screening study on public PHMSA hazardous-liquid accidents.

Differentiates from sibling products:
- piperisk: ML significance classifier; this study is risk-matrix enrichment + audit gates
- corrosion-60ta: remaining-life / corrosion-rate prioritization
- iran-yasa: inspection-planning ranking

Does not claim API RP 580/581 conformance. Release volume and cost are never used
as screening inputs (they help define SIGNIFICANT and would leak).
"""

from __future__ import annotations

import json
import math
import random
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
ACCIDENTS_PATH = ROOT / "data" / "reference" / "phmsa_hl_accidents.jsonl"
SUMMARY_PATH = ROOT / "data" / "reference" / "phmsa_incident_summary.json"
MANIFEST_PATH = ROOT / "data" / "raw" / "phmsa_download_manifest.json"
RESULTS_PATH = ROOT / "results" / "results.json"
FIGURES_DIR = ROOT / "figures"


def load_accidents() -> list[dict[str, Any]]:
    if not ACCIDENTS_PATH.exists():
        raise FileNotFoundError(
            f"Missing {ACCIDENTS_PATH}. Run: make maturity5 (or scripts/ingest_phmsa_incidents.py)"
        )
    rows = []
    for line in ACCIDENTS_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def quality_gate(row: dict[str, Any]) -> tuple[bool, list[str]]:
    missing = []
    if not row.get("cause") or row["cause"] == "UNREPORTED":
        missing.append("cause")
    if not row.get("commodity") or row["commodity"] == "UNREPORTED":
        missing.append("commodity")
    if not row.get("item_involved") or row["item_involved"] == "UNREPORTED":
        missing.append("item_involved")
    if not row.get("year") or int(row["year"]) < 2010:
        missing.append("year")
    return (len(missing) == 0), missing


def _label(row: dict[str, Any]) -> int:
    # SIGNIFICANT without feeding release/cost into the screen.
    return 1 if row.get("significant") else 0


def _rates(rows: list[dict], key: str) -> dict[str, float]:
    counts: Counter[str] = Counter()
    pos: Counter[str] = Counter()
    for row in rows:
        value = str(row.get(key) or "UNREPORTED")
        counts[value] += 1
        pos[value] += _label(row)
    global_rate = sum(pos.values()) / max(sum(counts.values()), 1)
    out = {}
    for value, count in counts.items():
        # Laplace-smoothed rate for rare keys
        out[value] = (pos[value] + 1) / (count + 2) if count else global_rate
    out["__global__"] = global_rate
    return out


def _quantile_bins(values: list[float], k: int) -> list[float]:
    if not values:
        return [0.0]
    ordered = sorted(values)
    edges = []
    for i in range(1, k):
        rank = (len(ordered) - 1) * (i / k)
        low = int(rank)
        high = min(low + 1, len(ordered) - 1)
        weight = rank - low
        edges.append(ordered[low] * (1 - weight) + ordered[high] * weight)
    return edges


def _assign_bin(value: float, edges: list[float]) -> int:
    level = 1
    for edge in edges:
        if value > edge:
            level += 1
        else:
            break
    return level


def fit_priors(train: list[dict[str, Any]]) -> dict[str, Any]:
    cause_rates = _rates(train, "cause")
    commodity_rates = _rates(train, "commodity")
    item_rates = _rates(train, "item_involved")
    cause_edges = _quantile_bins(list(cause_rates.values()), 5)
    # Combined commodity×item consequence proxy from training rates only
    combo_values = []
    for row in train:
        c = commodity_rates.get(row["commodity"], commodity_rates["__global__"])
        i = item_rates.get(row["item_involved"], item_rates["__global__"])
        combo_values.append(0.5 * (c + i))
    cof_edges = _quantile_bins(combo_values, 5)
    return {
        "cause_rates": cause_rates,
        "commodity_rates": commodity_rates,
        "item_rates": item_rates,
        "cause_edges": cause_edges,
        "cof_edges": cof_edges,
        "n_train": len(train),
        "train_positive_rate": sum(_label(row) for row in train) / max(len(train), 1),
    }


def _cof_letter(category: int) -> str:
    return chr(ord("A") + max(0, min(4, category - 1)))


def _risk(pof_cat: int, cof_letter: str) -> tuple[int, str]:
    cof_idx = ord(cof_letter) - ord("A")
    score = pof_cat * (cof_idx + 1)
    if score <= 3:
        level = "Low"
    elif score <= 8:
        level = "Medium"
    elif score <= 14:
        level = "High"
    else:
        level = "Critical"
    return score, level


def screen_row(row: dict[str, Any], priors: dict[str, Any] | None = None) -> dict[str, Any]:
    ok, missing = quality_gate(row)
    if not ok:
        return {
            "accepted": False,
            "missing_fields": missing,
            "pof_category": None,
            "cof_category": None,
            "risk_score": None,
            "risk_level": None,
            "compliance_status": "blocked_missing_provenance",
        }

    if priors is None:
        # Deterministic fallback priors for unit tests without a train fit.
        fallback_pof = {
            "EXCAVATION DAMAGE": 5,
            "MATERIAL FAILURE OF PIPE OR WELD": 5,
            "OTHER OUTSIDE FORCE DAMAGE": 4,
            "CORROSION": 3,
            "NATURAL FORCE DAMAGE": 3,
            "INCORRECT OPERATION": 3,
            "ALL OTHER CAUSES": 3,
            "EQUIPMENT FAILURE": 2,
        }
        pof = fallback_pof.get(str(row["cause"]).upper(), 3)
        commodity = str(row["commodity"]).upper()
        if "HVL" in commodity or "FLAMMABLE OR TOXIC" in commodity:
            cof = "E"
        elif "CO2" in commodity or "CARBON DIOXIDE" in commodity:
            cof = "D"
        elif "CRUDE" in commodity:
            cof = "C"
        else:
            cof = "B"
        item = str(row["item_involved"]).upper()
        if any(token in item for token in ("PIPE", "WELD", "TANK")):
            cof = _cof_letter(min(5, ord(cof) - ord("A") + 2))
        score, level = _risk(pof, cof)
        return {
            "accepted": True,
            "missing_fields": [],
            "pof_category": pof,
            "cof_category": cof,
            "risk_score": score,
            "risk_level": level,
            "compliance_status": "internal_screening",
            "engine_reference": (
                "Internal illustrative RBI screen; not API RP 580/581 conforming"
            ),
            "prior_source": "fallback_fixed",
        }

    cause_rate = priors["cause_rates"].get(
        row["cause"], priors["cause_rates"]["__global__"]
    )
    commodity_rate = priors["commodity_rates"].get(
        row["commodity"], priors["commodity_rates"]["__global__"]
    )
    item_rate = priors["item_rates"].get(
        row["item_involved"], priors["item_rates"]["__global__"]
    )
    pof = _assign_bin(cause_rate, priors["cause_edges"])
    cof_raw = 0.5 * (commodity_rate + item_rate)
    cof_cat = _assign_bin(cof_raw, priors["cof_edges"])
    cof = _cof_letter(cof_cat)
    score, level = _risk(pof, cof)
    return {
        "accepted": True,
        "missing_fields": [],
        "pof_category": pof,
        "cof_category": cof,
        "risk_score": score,
        "risk_level": level,
        "cause_train_rate": round(cause_rate, 6),
        "cof_train_proxy": round(cof_raw, 6),
        "compliance_status": "internal_screening",
        "engine_reference": (
            "Internal illustrative RBI screen with train-year empirical bins; "
            "not API RP 580/581 conforming"
        ),
        "prior_source": "train_years_empirical_bins",
    }


def _auc(scores: list[float], labels: list[int]) -> float | None:
    positives = sum(labels)
    negatives = len(labels) - positives
    if positives == 0 or negatives == 0:
        return None
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    rank_sum = 0.0
    for rank, idx in enumerate(order, start=1):
        if labels[idx] == 1:
            rank_sum += rank
    return (rank_sum - positives * (positives + 1) / 2.0) / (positives * negatives)


def _spearman(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 3:
        return None

    def ranks(values: list[float]) -> list[float]:
        order = sorted(range(n), key=lambda i: values[i])
        out = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and values[order[j + 1]] == values[order[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                out[order[k]] = avg
            i = j + 1
        return out

    rx = ranks(xs)
    ry = ranks(ys)
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    denx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    deny = math.sqrt(sum((b - my) ** 2 for b in ry))
    if denx == 0 or deny == 0:
        return None
    return num / (denx * deny)


def _enrichment(scores: list[float], labels: list[int], top_frac: float = 0.2) -> dict[str, float]:
    n = len(scores)
    k = max(1, int(round(n * top_frac)))
    order = sorted(range(n), key=lambda i: scores[i], reverse=True)
    top = [labels[i] for i in order[:k]]
    bottom = [labels[i] for i in order[-k:]]
    top_rate = sum(top) / len(top)
    bottom_rate = sum(bottom) / len(bottom)
    base = sum(labels) / n if n else 0.0
    return {
        "top_frac": top_frac,
        "k": k,
        "top_positive_rate": top_rate,
        "bottom_positive_rate": bottom_rate,
        "base_positive_rate": base,
        "enrichment_vs_base": (top_rate / base) if base > 0 else 0.0,
        "top_vs_bottom_ratio": (top_rate / bottom_rate) if bottom_rate > 0 else float("inf"),
    }


def _bootstrap_auc(
    scores: list[float],
    labels: list[int],
    rng: random.Random,
    draws: int = 400,
) -> dict[str, float | None]:
    point = _auc(scores, labels)
    if point is None:
        return {"point": None, "ci95_low": None, "ci95_high": None}
    samples = []
    n = len(scores)
    for _ in range(draws):
        idx = [rng.randrange(n) for _ in range(n)]
        s = [scores[i] for i in idx]
        y = [labels[i] for i in idx]
        value = _auc(s, y)
        if value is not None:
            samples.append(value)
    if not samples:
        return {"point": point, "ci95_low": None, "ci95_high": None}
    samples.sort()
    low = samples[int(0.025 * (len(samples) - 1))]
    high = samples[int(0.975 * (len(samples) - 1))]
    return {"point": point, "ci95_low": low, "ci95_high": high}


def _cause_prior_score(train: list[dict], row: dict) -> float:
    rates = _rates(train, "cause")
    return rates.get(row["cause"], rates["__global__"])


def _commodity_prior_score(train: list[dict], row: dict) -> float:
    rates = _rates(train, "commodity")
    return rates.get(row["commodity"], rates["__global__"])


def _plot_figures(payload: dict[str, Any]) -> list[str]:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    written = []

    levels = payload["held_out"]["by_risk_level"]
    order = ["Low", "Medium", "High", "Critical"]
    xs = [level for level in order if level in levels]
    rates = [levels[level]["significant_rate"] for level in xs]
    counts = [levels[level]["n"] for level in xs]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    bars = ax.bar(xs, rates, color="#2F5D50")
    ax.set_ylabel("SIGNIFICANT rate")
    ax.set_xlabel("Illustrative RBI risk level")
    ax.set_title("Held-out enrichment by risk-matrix level (PHMSA HL)")
    for bar, count in zip(bars, counts):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.005,
            f"n={count}",
            ha="center",
            va="bottom",
            fontsize=9,
        )
    fig.tight_layout()
    path = FIGURES_DIR / "fig1_risk_level_enrichment.png"
    fig.savefig(path, dpi=160)
    plt.close(fig)
    written.append(str(path.relative_to(ROOT)))

    metrics = payload["held_out"]["baselines"]
    names = list(metrics.keys())
    aucs = [metrics[name]["roc_auc"]["point"] or 0.0 for name in names]
    lows = [metrics[name]["roc_auc"]["ci95_low"] or 0.0 for name in names]
    highs = [metrics[name]["roc_auc"]["ci95_high"] or 0.0 for name in names]
    err = [
        [max(0.0, a - lo) for a, lo in zip(aucs, lows)],
        [max(0.0, hi - a) for a, hi in zip(aucs, highs)],
    ]
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.barh(names, aucs, xerr=err, color="#355C7D", ecolor="#222222", capsize=4)
    ax.axvline(0.5, color="#888888", linestyle="--", linewidth=1)
    ax.set_xlabel("ROC-AUC for SIGNIFICANT (bootstrap 95% CI)")
    ax.set_title("Held-out baselines vs illustrative RBI screen")
    fig.tight_layout()
    path = FIGURES_DIR / "fig2_baseline_auc.png"
    fig.savefig(path, dpi=160)
    plt.close(fig)
    written.append(str(path.relative_to(ROOT)))

    yearly = payload["dataset"]["yearly_significant_rate"]
    years = sorted(int(y) for y in yearly)
    fig, ax = plt.subplots(figsize=(7.5, 4.0))
    ax.plot(years, [yearly[str(y)] for y in years], marker="o", color="#C06C84")
    ax.axvline(2019.5, color="#444444", linestyle=":", label="Train ≤2019 / test ≥2020")
    ax.set_xlabel("Year")
    ax.set_ylabel("SIGNIFICANT rate")
    ax.set_title("PHMSA HL SIGNIFICANT rate by year")
    ax.legend(frameon=False)
    fig.tight_layout()
    path = FIGURES_DIR / "fig3_yearly_significant.png"
    fig.savefig(path, dpi=160)
    plt.close(fig)
    written.append(str(path.relative_to(ROOT)))

    return written


def run_study(seed: int = 42) -> dict[str, Any]:
    rng = random.Random(seed)
    accidents = load_accidents()
    summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    manifest = {}
    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    gated = []
    blocked = 0
    for row in accidents:
        ok, missing = quality_gate(row)
        if not ok:
            blocked += 1
            gated.append({**row, "accepted": False, "missing_fields": missing})
        else:
            gated.append({**row, "accepted": True, "missing_fields": []})

    accepted = [row for row in gated if row["accepted"]]
    train = [row for row in accepted if row["year"] <= 2019]
    test = [row for row in accepted if row["year"] >= 2020]
    if len(train) < 100 or len(test) < 50:
        raise RuntimeError(
            f"Insufficient temporal split: train={len(train)} test={len(test)}"
        )

    priors = fit_priors(train)
    screened_test = []
    for row in test:
        result = screen_row(row, priors)
        screened_test.append({**row, **result})

    y_test = [_label(row) for row in screened_test]
    rbi_scores = [float(row["risk_score"]) for row in screened_test]
    random_scores = [rng.random() for _ in screened_test]
    cause_scores = [_cause_prior_score(train, row) for row in screened_test]
    commodity_scores = [_commodity_prior_score(train, row) for row in screened_test]

    baselines = {
        "illustrative_rbi_matrix": {
            "roc_auc": _bootstrap_auc(rbi_scores, y_test, rng),
            "spearman_vs_label": _spearman(rbi_scores, [float(v) for v in y_test]),
            "enrichment_top20": _enrichment(rbi_scores, y_test),
        },
        "train_cause_significant_prior": {
            "roc_auc": _bootstrap_auc(cause_scores, y_test, rng),
            "spearman_vs_label": _spearman(cause_scores, [float(v) for v in y_test]),
            "enrichment_top20": _enrichment(cause_scores, y_test),
        },
        "train_commodity_significant_prior": {
            "roc_auc": _bootstrap_auc(commodity_scores, y_test, rng),
            "spearman_vs_label": _spearman(commodity_scores, [float(v) for v in y_test]),
            "enrichment_top20": _enrichment(commodity_scores, y_test),
        },
        "random_score": {
            "roc_auc": _bootstrap_auc(random_scores, y_test, rng),
            "spearman_vs_label": _spearman(random_scores, [float(v) for v in y_test]),
            "enrichment_top20": _enrichment(random_scores, y_test),
        },
    }

    by_level: dict[str, dict[str, float | int]] = {}
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in screened_test:
        grouped[row["risk_level"]].append(row)
    for level, rows in grouped.items():
        pos = sum(_label(row) for row in rows)
        by_level[level] = {
            "n": len(rows),
            "significant": pos,
            "significant_rate": pos / len(rows),
        }

    corrosion_test = [
        row for row in screened_test if "CORROSION" in str(row["cause"]).upper()
    ]
    corrosion_metrics = None
    if len(corrosion_test) >= 30:
        cy = [_label(row) for row in corrosion_test]
        cs = [float(row["risk_score"]) for row in corrosion_test]
        corrosion_metrics = {
            "n": len(corrosion_test),
            "positive_rate": sum(cy) / len(cy),
            "roc_auc": _bootstrap_auc(cs, cy, rng),
            "enrichment_top20": _enrichment(cs, cy),
            "note": (
                "Corrosion-cause subset only; still an illustrative screen, "
                "not a corrosion remaining-life model (see corrosion-60ta sibling)."
            ),
        }

    yearly = defaultdict(lambda: [0, 0])
    for row in accepted:
        yearly[row["year"]][0] += 1
        yearly[row["year"]][1] += _label(row)
    yearly_rate = {
        str(year): (vals[1] / vals[0] if vals[0] else 0.0)
        for year, vals in sorted(yearly.items())
    }

    replay_mismatches = 0
    replay_n = min(500, len(screened_test))
    for row in screened_test[:replay_n]:
        again = screen_row(row, priors)
        if (
            again["risk_score"] != row["risk_score"]
            or again["risk_level"] != row["risk_level"]
            or again["pof_category"] != row["pof_category"]
            or again["cof_category"] != row["cof_category"]
        ):
            replay_mismatches += 1

    # External temporal slice: last two calendar years only
    external = [row for row in screened_test if row["year"] >= 2024]
    external_metrics = None
    if len(external) >= 40:
        ey = [_label(row) for row in external]
        es = [float(row["risk_score"]) for row in external]
        external_metrics = {
            "years": ">= 2024",
            "n": len(external),
            "positive_rate": sum(ey) / len(ey),
            "roc_auc": _bootstrap_auc(es, ey, rng),
            "enrichment_top20": _enrichment(es, ey),
        }

    payload = {
        "product": "techinco-rbi",
        "maturity_level": 5,
        "claim": (
            "Maturity level 5 — validated prototype of an auditable RBI software "
            "screening workflow on real public PHMSA hazardous-liquid incident "
            "records, with temporal held-out enrichment metrics, baselines, "
            "bootstrap uncertainty, data-quality gates, and deterministic replay. "
            "Train-year empirical bins feed an illustrative risk matrix. "
            "Not API RP 580/581 conforming. Not plant deployment."
        ),
        "differentiation": {
            "piperisk": "Not an ML SIGNIFICANT classifier; risk-matrix + audit/quality gates.",
            "corrosion-60ta": "Not remaining-life / corrosion-rate inspection prioritization.",
            "iran-yasa": "Not inspection-plan ranking; focuses on screening software auditability.",
        },
        "dataset": {
            "name": "PHMSA Pipeline Incident Flagged Files — hazardous liquid 2010–present",
            "license": "U.S. Government work, public domain",
            "original_url": summary["source"]["original_url"],
            "retrieved_from": summary["source"].get("retrieved_from"),
            "retrieved_on": summary["source"].get("retrieved_on"),
            "datafile_as_of": summary["source"].get("datafile_as_of"),
            "zip_sha256": manifest.get("sha256"),
            "summary_content_sha256": summary.get("content_sha256"),
            "n_accidents_deduplicated": summary["accident_count"],
            "n_accepted_after_quality_gate": len(accepted),
            "n_blocked_missing_provenance": blocked,
            "year_min": summary["year_min"],
            "year_max": summary["year_max"],
            "significant_count": sum(_label(row) for row in accepted),
            "yearly_significant_rate": yearly_rate,
            "inputs_exclude_release_and_cost": True,
            "outcome_label": "PHMSA SIGNIFICANT flag (inputs exclude release/cost fields)",
        },
        "priors": {
            "fit_on": "accepted accidents with year <= 2019",
            "n_train": priors["n_train"],
            "train_positive_rate": priors["train_positive_rate"],
            "method": (
                "Cause SIGNIFICANT rates → 5 POF bins; mean(commodity, item) rates → 5 COF bins; "
                "5×5 risk matrix levels"
            ),
        },
        "held_out": {
            "train_years": "<= 2019",
            "test_years": ">= 2020",
            "n_train": len(train),
            "n_test": len(test),
            "test_positive_rate": sum(y_test) / len(y_test),
            "by_risk_level": by_level,
            "baselines": baselines,
            "corrosion_subset": corrosion_metrics,
            "external_recent_years": external_metrics,
        },
        "software_integrity": {
            "quality_gate_block_rate": blocked / max(len(gated), 1),
            "replay_checks": replay_n,
            "replay_mismatches": replay_mismatches,
            "replay_match_rate": 1.0 - (replay_mismatches / max(replay_n, 1)),
            "compliance_status_on_accepted": "internal_screening",
            "api_581_conformance_claimed": False,
        },
        "limits": [
            "Illustrative POF/COF bins are not API 581 generic frequencies or consequence models.",
            "PHMSA pipeline accidents are not fixed-equipment thickness histories from a process plant.",
            "Held-out enrichment is not evidence for inspection-interval setting or plant deployment.",
            "SIGNIFICANT is a regulatory flag; screening does not replace integrity-management programs.",
        ],
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
    }
    figures = _plot_figures(payload)
    payload["figures"] = figures

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload
