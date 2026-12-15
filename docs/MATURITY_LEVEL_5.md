# Maturity level 5 evidence

**Product:** techinco RBI screening platform (`techinco-RBI`)  
**Claimed level:** maturity level 5 — validated prototype on real public integrity data with reproducible outputs  
**Not claimed:** API RP 580/581 conformance, plant deployment, closed-loop inspection control

## Evidence artefacts

| Artefact | Path |
| --- | --- |
| Download manifest (URL, licence, SHA-256, date) | `data/raw/phmsa_download_manifest.json` |
| Deduplicated accident rows | `data/reference/phmsa_hl_accidents.jsonl` |
| Portfolio summary | `data/reference/phmsa_incident_summary.json` |
| Screening study metrics | `results/results.json` |
| Figures from the run | `figures/fig1_*.png`, `fig2_*.png`, `fig3_*.png` |
| Study report | `docs/validation/MATURITY_LEVEL_5_STUDY_REPORT.md` |
| Laboratory workflow report | `docs/validation/MATURITY_LEVEL_5_LAB_REPORT.md` |

## How to reproduce (one command)

```bash
make maturity5
```

This downloads the PHMSA flagged-incident zip (official URL, Wayback fallback), rebuilds the reference extract, runs the held-out screening study with baselines and bootstrap intervals, regenerates figures/`results.json`, and exercises the laboratory data-quality → screen → replay → work-order loop.

## What the study measures

- **Task:** illustrative RBI risk-matrix screening enrichment for rare serious-or-fatal outcomes on PHMSA hazardous-liquid accidents.
- **Inputs deliberately exclude** release volume and cost (those contribute to SIGNIFICANT and would leak).
- **Split:** train priors / context on years ≤ 2019; evaluate on years ≥ 2020.
- **Baselines:** cause prior, commodity prior, random score.
- **Software integrity:** provenance quality gate; deterministic replay match rate.
- **Honesty:** internal screen only — not an API 581 calculator.

## Differentiation from sibling papers

| Sibling | This product’s distinct claim |
| --- | --- |
| `piperisk` | Not an ML SIGNIFICANT classifier |
| `corrosion-60ta` | Not remaining-life / corrosion-rate prioritization |
| `iran-yasa` | Not inspection-plan ranking; focuses on auditable screening software |

## Limits

Pipeline accident records are not plant thickness histories. Enrichment on a public accident extract does not authorize inspection intervals or integrity-management decisions.
