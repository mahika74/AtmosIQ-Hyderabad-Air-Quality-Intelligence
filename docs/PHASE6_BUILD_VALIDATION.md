# Phase 6 build-time real-data validation

This record documents a separate build-time integration run against the eight raw CSV files bundled in the package. The run used the Phase 3 source parsers, retrained the 20 Phase 5 station/horizon candidates from the same source observations, then executed Phase 6 against the resulting out-of-sample test prediction ledger.

## Observed results in the build environment

- Original modern pollutant observations parsed: 280,704 (70,176 per station).
- Original source files: all 8 were present and were checked against `data/source_manifest.csv` before packaging.
- Phase 5 station/horizon candidates: 20.
- Phase 5 out-of-sample test forecast rows used for Phase 6: 177,610.
- Phase 6 statistical anomaly observations: 15,260.
- Phase 6 grouped event candidates: 1,642.
- Phase 6 station/horizon forecast evaluation combinations: 20.
- Phase 6 output artifacts verified: 22, including 5 PNG charts, tables, report, summary and GeoJSON.

The anomaly counts depend on the documented robust-score settings and represent investigation candidates only. They are not confirmed incidents, regulatory exceedances or health alerts. Forecast interval undercoverage from Phase 5 remains visible in Phase 6; no candidate model was promoted.

## Build environment

- Python 3.13.5
- pandas 2.2.3
- NumPy 2.3.5
- scikit-learn 1.8.0
- SciPy 1.17.0
- Matplotlib 3.10.8

The release validation executed the real CSV parsing, Phase 5 training code, Phase 6 analysis, report/chart generation and artifact hash verification. PyArrow was not installed in this isolated build environment, so the complete Windows launcher was not executed natively here. The supplied Windows runner installs the pinned PyArrow dependency, runs its real Parquet preflight, then runs Phase 2–6 regression suites and rebuilds Phases 3–6 before publishing final outputs. A successful Phase 6 result is printed only after the Phase 6 output manifest verifies.
