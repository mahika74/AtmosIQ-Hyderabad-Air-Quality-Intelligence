# Phase 8 Build Validation Record

**Build package:** AtmosIQ Phase 8 — Testing and Deployment  
**Validation date:** 2026-12-05  
**Project root:** `AtmosIQ-Phase6-Intelligence`

## Python test results

Each test suite was run separately from a fresh extraction of the Phase 8 package after the production-serving changes and the Phase 8.1 regression-test isolation correction. The two Phase 2 API tests that model the pre-ingestion state now stub only the data-service response for those tests, preventing the completed Phase 6 station registry from contaminating legacy pre-ingestion expectations. No application runtime behavior was changed by this correction.

| Suite | Passed | Skipped | Result |
|---|---:|---:|---|
| `backend/tests` | 24 | 0 | Pass |
| `backend/tests_phase3` | 13 | 2 | Pass with PyArrow-dependent skips |
| `backend/tests_phase4` | 12 | 1 | Pass with one PyArrow-dependent skip |
| `backend/tests_phase5` | 10 | 0 | Pass |
| `backend/tests_phase6` | 15 | 0 | Pass |
| `backend/tests_phase7` | 17 | 0 | Pass |
| `backend/tests_phase8` | 8 | 0 | Pass |
| **Total** | **99** | **3** | **Pass with dependency-gated skips** |

Phase 8 tests cover security headers, production frontend index and static-asset responses, client-side route fallback, missing asset behavior, API 404 behavior, path traversal rejection and GET-only API behavior.

Additional checks:

- Python `compileall` for application modules and the Phase 8 acceptance script: passed.
- Production-mode import check: OpenAPI, Swagger and ReDoc routes are disabled: passed.
- Phase 4 full real-source integration ran against all eight original CSVs: passed.
- Phase 7/8 tests run together: 25 passed.
- Phase 2 regression suite rerun after the test-isolation correction: 24 passed.

The three skipped tests require PyArrow in the build environment. The user's Windows environment installed PyArrow 24.0.0 during Phase 7 dependency setup.

## Checks not completed in this build environment

- A fresh npm install timed out in the isolated environment, so a new Vite bundle was not built here. Frontend source files are unchanged from the Phase 7 build the user successfully launched on Windows.
- Docker is not installed in this environment. The Dockerfile and Compose file are provided but were not container-build tested.
- Generated Phase 3 Parquet outputs and Phase 3–6 manifests are present on the user's Windows project copy, not this build workspace. Therefore `phase8_acceptance.py` must be run on that copy; it is designed to validate those local data artefacts and real API payloads.
- Public hosting was not performed. Provider account, domain and TLS settings were not supplied.

## Release conditions

The release candidate is ready for Windows acceptance when:

1. `VERIFY_PHASE8.bat` exits successfully.
2. `RUN_PHASE8.bat` starts the single-origin production application.
3. `http://127.0.0.1:8000/api/v1/health` returns `status=ok`.
4. The same-origin dashboard displays all eight populated modules.
5. The acceptance report lists all required Phase 3–6 products and manifests as available.

A public release additionally requires HTTPS, hosting-specific network/security configuration and operational monitoring.
