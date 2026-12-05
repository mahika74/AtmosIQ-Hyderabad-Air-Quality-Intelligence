# Phase 2 — Hyderabad Data Audit

## Objective

Establish whether the selected Hyderabad station resources have sufficient, interpretable and comparable measurements for later analytics and PM2.5 forecasting.

## Pilot stations

- ECIL Kapra
- IITH Kandi
- Zoo Park
- New Malakpet

## Candidate periods

- 2017–2023: historical resources titled AQI data and described as hourly candidates by the OpenCity catalogue. The actual CSV schema and meaning of each value still require verification.
- 2024–2025: newer 15-minute resources catalogued as AQI data.

These periods are separate source candidates. They must not be merged until station identity, schema, timezone, unit, frequency and overlap are independently checked.

## Source access

The user's previous run received HTTP 403 from the OpenCity metadata API and all eight direct CSV download URLs. The packaged runner now uses a bundled resource-page catalogue and makes no remote requests. Obtain the original CSVs through the source website's normal browser download option where permitted, or through an authorized CPCB/OpenCity delivery channel. The project does not bypass access restrictions.

## Important source-format caveat

The historical resources are titled AQI data; they must not be assumed to contain pollutant concentration values such as PM2.5. The ECIL Kapra resource preview shows hour-of-day fields. The audit flags this as a possible pivoted-hourly layout and does not reconstruct timestamps or assume what the values represent. The newer resources are catalogued as 15-minute AQI data. Their downloaded schemas and the meaning/units of each field must also be checked independently; the catalogue label alone does not establish PM2.5 concentration availability.

## Audit checks

1. File readability, size, encoding and schema.
2. Wide versus long observation layout.
3. Timestamp field, parseable rows, range and timezone awareness.
4. Reporting interval and long gaps.
5. Duplicate full rows and repeated timestamps.
6. Pollutant columns/parameters and numeric coverage.
7. Unit hints, not unit certification.
8. Station names, IDs and coordinate candidates.
9. SHA-256 checksum of each original file.

## Input location

Put unchanged CSV or CSV.GZ files under `data/raw/opencity/`. The tool scans only this dedicated OpenCity intake folder. Do not edit source files in Excel or rename their headers before the audit.

## Outputs

Review `data/reports/phase2/FEASIBILITY_REPORT.md` first. Supporting outputs are `source_discovery.csv`, `source_intake_status.json`, `resource_audit_summary.csv`, `resource_audit.json`, `station_registry_candidates.csv`, and `audit_failures.json`.

## Exit conditions

A station-period pair is not approved for Phase 3 until source coverage, station continuity, units, timezone, timestamp semantics, missingness and duplicate handling have been reviewed. Model training is not part of Phase 2.
