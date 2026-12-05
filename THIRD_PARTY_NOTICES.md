# Third-party notices

## AirAtlas source foundation

This project retains the MIT licence and copyright notice for the AirAtlas-derived source components included in the Phase 1/Phase 3 foundation. See `LICENSES/AIRATLAS-MIT.txt` and the original repository notice. The AirAtlas source licence covers source code; it does not automatically cover third-party datasets.

## OpenCity / TSPCB / CPCB data

The eight source CSVs are bundled as raw source materials supplied by the project user. Their source/resource pages list the data licence metadata; retain provenance and confirm current resource-specific terms before redistribution. The project does not relicense these datasets. See `data/opencity_sources.json`, `data/source_manifest.csv` and the source URLs in `data/config/station_registry.json`.

## Python and analysis dependencies

The project uses third-party packages installed from `backend/requirements.txt`, including FastAPI, Uvicorn, Pydantic, Pandas, PyArrow, NumPy, Matplotlib, Pytest, HTTPX and tzdata. Each dependency remains under its respective upstream licence. No dependency source code is copied into this repository.

Matplotlib is used to render static exploratory-analysis charts. Pandas, NumPy and PyArrow are used for data processing and Parquet I/O.
