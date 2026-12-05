# Phase 6 release notes

- Added station/pollutant past-only robust anomaly screening and grouped investigation candidates.
- Added station-level same-timestamp comparisons, pairwise associations, Haversine distances and map-ready GeoJSON.
- Added retrospective evaluation of Phase 5 test predictions against their paired actual observations, including interval coverage and monthly error review.
- Added source URLs and explicit unverified status for all station coordinate candidates.
- Added Phase 6 output manifest with per-file SHA-256 and versioned run publication.
- Added Phase 6 tests covering anomaly leakage, time-grid validation, station coordinate provenance, same-time comparisons, forecast metric validation and real-source end-to-end output generation.
- Corrected Phase 5 pytest conftest import path in this combined package so its tests can import `app` when pytest is launched from the project root.
- The Phase 6 batch runner rebuilds Phase 3/4/5 prerequisites, executes all regression suites and stops on any failed preflight, test or output verification.
