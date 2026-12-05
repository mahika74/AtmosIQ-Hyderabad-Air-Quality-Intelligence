# AtmosIQ Phase 8.1 — Regression Test Correction

## Issue observed on Windows

The first Phase 8 verification attempt failed in two legacy Phase 2 API tests:

- `test_metadata_does_not_invent_station_counts` expected the pre-ingestion API to return no station count.
- `test_station_endpoint_is_empty_until_ingestion` expected the pre-ingestion station list to be empty.

Those tests were running against the integrated project, where the Phase 6 station summary and station registry are present. The API correctly returned four monitoring stations, so the tests were testing the wrong application state.

## Correction

The two Phase 2 tests now use pytest monkeypatching to simulate the intended pre-ingestion data-service responses. This keeps the original Phase 2 contract tests deterministic and independent of later phase artefacts.

No production API route, data-loading logic, station registry, Parquet file, Phase 3–6 report, model output, or frontend code was changed. The Phase 8 real-data acceptance script continues to test the integrated application with the completed datasets.

## Validation

- Phase 2: 24 passed.
- Phase 3: 13 passed, 2 dependency-gated skips.
- Phase 4: 12 passed, 1 dependency-gated skip.
- Phase 5: 10 passed.
- Phase 6: 15 passed.
- Phase 7: 17 passed.
- Phase 8: 8 passed.

Total: 99 passed, 3 skipped.
