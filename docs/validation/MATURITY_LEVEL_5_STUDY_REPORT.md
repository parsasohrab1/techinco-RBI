# Maturity level 5 screening study report

Generated 2026-12-15T06:56:15.071778+00:00.

Maturity level 5 — validated prototype of an auditable RBI software screening workflow on real public PHMSA hazardous-liquid incident records, with temporal held-out enrichment metrics, baselines, bootstrap uncertainty, data-quality gates, and deterministic replay. Train-year empirical bins feed an illustrative risk matrix. Not API RP 580/581 conforming. Not plant deployment.

## Dataset

- Accidents (deduplicated): 5912
- Accepted after quality gate: 5912
- Blocked: 0
- Years: 2010–2026
- Zip SHA-256: `91fd89df4ecc575a3f4be9ad8fbd08108e08e08d741dd9c0e47dbb7ed4a26822`
- License: U.S. Government work, public domain

## Held-out temporal split

- Train: <= 2019 (n=4000)
- Test: >= 2020 (n=1912)
- Test SIGNIFICANT rate: 0.4283
- Illustrative RBI ROC-AUC: 0.708 (95% CI 0.682–0.728)
- Top-20% enrichment vs base: 1.64×

## Software integrity

- Replay match rate: 1.000
- API 581 conformance claimed: False

## Limits

- Illustrative POF/COF bins are not API 581 generic frequencies or consequence models.
- PHMSA pipeline accidents are not fixed-equipment thickness histories from a process plant.
- Held-out enrichment is not evidence for inspection-interval setting or plant deployment.
- SIGNIFICANT is a regulatory flag; screening does not replace integrity-management programs.
