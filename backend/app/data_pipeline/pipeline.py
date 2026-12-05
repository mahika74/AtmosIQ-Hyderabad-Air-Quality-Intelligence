from __future__ import annotations
import platform
from datetime import datetime, timezone
from typing import Any
import pandas as pd

from .config import PROJECT_ROOT, RAW_DIR, PROCESSED_DIR, REPORT_DIR, NUMERIC_COLUMNS, load_registry
from .historical_aqi import parse_historical_aqi
from .io_utils import PipelineError, file_hashes, write_csv_atomic, write_json_atomic, write_parquet_atomic
from .pollutants import parse_pollutant_file


def _manifest_path(path):
    """Return a stable output label for project and test-isolated paths.

    Production outputs are stored relative to the project root. Integration tests
    may redirect outputs into pytest's temporary directory; those paths are outside
    PROJECT_ROOT and must not make the pipeline fail while writing its manifest.
    """
    resolved = path.resolve()
    try:
        return resolved.relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def _read_source_manifest() -> dict[str,dict[str,str]]:
    path=PROJECT_ROOT/"data"/"source_manifest.csv"
    if not path.exists(): raise PipelineError(f"Source manifest missing: {path}")
    frame=pd.read_csv(path,dtype=str,keep_default_na=False)
    return {row["source_file"]:row for row in frame.to_dict("records")}


def _verify_sources() -> list[dict[str,Any]]:
    expected=_read_source_manifest(); rows=[]; missing=[]; mismatched=[]
    for name,record in expected.items():
        path=RAW_DIR/name
        if not path.exists():
            missing.append(name); continue
        hashes=file_hashes(path)
        match=(hashes["sha256"]==record["expected_sha256"] and hashes["md5"]==record["expected_md5"] and hashes["size_bytes"]==int(record["expected_size_bytes"]))
        row={"source_file":name,"station":record["station"],"dataset_family":record["dataset_family"],**hashes,
             "expected_sha256":record["expected_sha256"],"expected_md5":record["expected_md5"],"integrity_status":"match" if match else "mismatch",
             "resource_id":record["resource_id"],"resource_url":record["resource_url"]}
        rows.append(row)
        if not match: mismatched.append(name)
    if missing or mismatched:
        details=[]
        if missing: details.append("Missing source files: "+", ".join(missing))
        if mismatched: details.append("Checksum/size mismatch: "+", ".join(mismatched))
        raise PipelineError("Source integrity preflight failed. "+". ".join(details)+". Restore exact originals in data/raw/opencity; do not edit or re-save them.")
    return rows


def _station_frame_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows=[]
    for station,group in df.groupby("station_name",sort=True):
        row={"station":station,"station_id":str(group["station_id"].iloc[0]),"rows":len(group),
             "timestamp_start_utc":group["timestamp_utc"].min().isoformat(),"timestamp_end_utc":group["timestamp_utc"].max().isoformat()}
        for pollutant in ["pm25_ug_m3","pm10_ug_m3"]:
            valid=int(group[pollutant].notna().sum()); row[pollutant+"_valid_count"]=valid
            row[pollutant+"_missing_count"]=int(group[pollutant].isna().sum())
            row[pollutant+"_coverage_pct"]=round(valid/len(group)*100,2) if len(group) else 0
        rows.append(row)
    return pd.DataFrame(rows)


def _feature_coverage(df: pd.DataFrame) -> pd.DataFrame:
    rows=[]
    features=list(NUMERIC_COLUMNS.values())
    for station,group in df.groupby("station_name",sort=True):
        for canonical,unit,description in features:
            col=canonical
            count=int(group[col].notna().sum()) if col in group.columns else 0
            rows.append({"station":station,"feature":col,"unit":unit,"description":description,
                         "valid_count":count,"missing_count":int(len(group)-count),
                         "coverage_pct":round(count/len(group)*100,2) if len(group) else 0,
                         "empty_for_entire_station_file":count==0})
    return pd.DataFrame(rows)


def _build_data_dictionary() -> pd.DataFrame:
    rows=[
        {"dataset":"historical_aqi","field":"timestamp","unit":"timezone-naive datetime","meaning":"Hour reconstructed from source year/month/day/hour grid","handling":"Timezone unresolved; do not label IST or UTC."},
        {"dataset":"historical_aqi","field":"aqi","unit":"index_points","meaning":"AQI value reported by historical source","handling":"Not PM2.5 concentration; kept as separate target."},
        {"dataset":"pollutant_observations","field":"timestamp_utc","unit":"UTC timestamp","meaning":"Source timestamp with explicit +0000 offset","handling":"Preserved as UTC-aware timestamp."},
    ]
    for source,(canonical,unit,description) in NUMERIC_COLUMNS.items():
        rows.append({"dataset":"pollutant_observations","field":canonical,"unit":unit,"meaning":description,
                     "handling":f"Copied from source column '{source}'; no unit conversion or imputation."})
    for field,unit,meaning in [
        ("station_id","identifier","Source station ID; text, not numeric."),
        ("station_name","text","Canonical station label mapped through bundled resource registry."),
        ("quality_flags","semicolon-separated flags","Review signals only; they never delete or alter measurements."),
        ("source_file","filename","Original raw CSV provenance."),
        ("source_resource_id","OpenCity resource UUID","Source provenance identifier."),
        ("source_station_name","text","Station name as written in the pollutant source CSV."),
        ("source_row_number","integer","One-based physical CSV line number including the header line."),
        ("timestamp_timezone_status","text","Modern rows retain explicit UTC offset; historical rows state timezone unresolved."),
        ("is_duplicate_timestamp","boolean","Duplicate timestamp key review marker; duplicates block pipeline output."),
        ("pm25_missing","boolean","PM2.5 source value is null; no imputation is applied."),
        ("pm10_missing","boolean","PM10 source value is null; no imputation is applied."),
        ("pm25_upper_tail_review","boolean","Value exceeds station-specific 99.9th percentile; review only."),
        ("pm10_upper_tail_review","boolean","Value exceeds station-specific 99.9th percentile; review only."),
        ("pm25_gt_pm10_review","boolean","PM2.5 exceeds PM10; review only."),
        ("pm25_negative_review","boolean","Negative PM2.5 source value; review only."),
        ("pm10_negative_review","boolean","Negative PM10 source value; review only."),
    ]:
        rows.append({"dataset":"both","field":field,"unit":unit,"meaning":meaning,"handling":"Preserved in curated data."})
    return pd.DataFrame(rows)


def _write_report(historical: pd.DataFrame, pollutant: pd.DataFrame, hist_summaries: list[dict[str,Any]],
                  pollutant_summaries: list[dict[str,Any]], integrity: list[dict[str,Any]], quarantine_rows: int,
                  parquet_meta: dict[str,Any], run_id: str) -> dict[str,Any]:
    REPORT_DIR.mkdir(parents=True,exist_ok=True)
    station_summary=_station_frame_summary(pollutant)
    feature_cov=_feature_coverage(pollutant)
    quality=pd.DataFrame(pollutant_summaries)
    file_summary=pd.DataFrame(hist_summaries+pollutant_summaries)
    write_csv_atomic(file_summary,REPORT_DIR/"file_level_summary.csv")
    write_csv_atomic(station_summary,REPORT_DIR/"station_coverage.csv")
    write_csv_atomic(feature_cov,REPORT_DIR/"feature_coverage_by_station.csv")
    write_csv_atomic(quality,REPORT_DIR/"quality_review_summary.csv")
    write_csv_atomic(pd.DataFrame(integrity),REPORT_DIR/"source_integrity.csv")
    write_csv_atomic(_build_data_dictionary(),REPORT_DIR/"data_dictionary.csv")

    # Verify that all four modern station files share the same timestamp grid.
    timestamp_sets={name:set(group["timestamp_utc"].astype("int64").tolist()) for name,group in pollutant.groupby("station_name")}
    same_grid=len(timestamp_sets)>=2 and len({len(s) for s in timestamp_sets.values()})==1 and all(s==next(iter(timestamp_sets.values())) for s in timestamp_sets.values())
    pm25_total=int(pollutant["pm25_ug_m3"].notna().sum()); pm10_total=int(pollutant["pm10_ug_m3"].notna().sum())
    summary={
        "phase":"phase3_data_engineering","run_id":run_id,"status":"completed_with_review_flags",
        "run_utc":datetime.now(timezone.utc).isoformat(),"python_version":platform.python_version(),"pandas_version":pd.__version__,
        "source_files_verified":len(integrity),"historical_aqi_observations":len(historical),
        "pollutant_observations":len(pollutant),"pm25_valid_observations":pm25_total,"pm10_valid_observations":pm10_total,
        "invalid_timestamp_rows_quarantined":quarantine_rows,"historical_parse_issues":sum(s["parse_issue_count"] for s in hist_summaries),
        "timestamp_grids_identical_across_stations":bool(same_grid),"raw_files_modified":False,
        "imputation_performed":False,"resampling_performed":False,"station_averaging_performed":False,
        "historical_timezone":"unresolved","modern_timestamp_timezone":"UTC","models_trained":False,
        "parquet_outputs":parquet_meta,
    }
    write_json_atomic(REPORT_DIR/"pipeline_summary.json",summary)
    hist_table="\n".join(f"| {s['station']} | {s['observations']:,} | {s['first_timestamp']} | {s['last_timestamp']} | unresolved |" for s in hist_summaries)
    new_table="\n".join(f"| {s['station']} | {s['valid_timestamp_rows']:,} | {s['pm25_coverage_pct']:.2f}% | {s['pm10_coverage_pct']:.2f}% | {s['modal_interval_minutes']} |" for s in pollutant_summaries)
    gap_table="\n".join(f"- **{s['station']}:** PM2.5 coverage {s['pm25_coverage_pct']:.2f}%; longest PM2.5 missing run {s['pm25_longest_missing_run_hours']:.2f} h; PM10 coverage {s['pm10_coverage_pct']:.2f}%; longest PM10 missing run {s['pm10_longest_missing_run_hours']:.2f} h." for s in pollutant_summaries)
    md=f"""# AtmosIQ — Phase 3 Data Engineering Report\n\n**Run ID:** `{run_id}`  \n**Status:** `completed_with_review_flags`  \n**Generated (UTC):** {summary['run_utc']}\n\n## Executive summary\n\n- Verified immutable source files: **{len(integrity)}/8**\n- Curated historical AQI observations: **{len(historical):,}**\n- Curated 15-minute pollutant observations: **{len(pollutant):,}**\n- Numeric PM2.5 values: **{pm25_total:,}**\n- Numeric PM10 values: **{pm10_total:,}**\n- Invalid timestamp rows quarantined: **{quarantine_rows}**\n- Historical parse issues: **{summary['historical_parse_issues']}**\n- Identical 15-minute grids across all stations: **{same_grid}**\n\n## Station-level missingness and quality review\n\nThe full diagnostics are in `quality_review_summary.csv`. Longest missing runs are calculated from the source 15-minute grid. Statistical tail markers and other flags are review-only; they do not remove or alter measurements.\n\n{gap_table}\n\n## Separate data products\n\n### A. Historical hourly AQI (2017–2023)\n\nThese are AQI index points, **not PM2.5 concentrations**. Timestamps are reconstructed from the year/month/day/hour matrix and remain timezone-naive because the source does not encode a timezone.\n\n| Station | Observations | First timestamp | Last timestamp | Timezone |\n|---|---:|---|---|---|\n{hist_table}\n\nOutput: `data/processed/historical_aqi/hourly_aqi.parquet`\n\n### B. 15-minute pollutant observations (2024–2025)\n\nSource timestamps include an explicit UTC offset and remain UTC-aware. Original pollutant units are retained exactly; no conversions were applied.\n\n| Station | Records | PM2.5 coverage | PM10 coverage | Interval (min) |\n|---|---:|---:|---:|---:|\n{new_table}\n\nOutput: `data/processed/pollutant_observations/pollutant_observations.parquet`\n\n## Quality and handling rules\n\n1. Raw files were read-only; their SHA-256, MD5 and byte lengths were checked against the Phase 2 source manifest.\n2. The single trailing `Station ID=2025` footer row in each modern source file was excluded from curated measurements. Raw rows remain unchanged.\n3. Any non-footer row with an invalid timestamp is written to `invalid_timestamp_quarantine.csv`, not silently discarded.\n4. Missing pollutant values remain null. No imputation or forward filling was performed.\n5. No resampling, aggregation, cross-station average, cross-period merge, AQI recalculation or model training was performed.\n6. Extreme-tail markers use the station-specific 99.9th percentile and are review signals only. Values are never capped or removed.\n7. PM2.5 greater than PM10 and negative PM values are flagged for review, not automatically deleted.\n8. Historical AQI timestamps retain `unresolved_source_timezone`; modern observations retain UTC.\n9. Coordinates remain unprovided and are not fabricated.\n\n## Output files\n\n- `file_level_summary.csv` — source-file parsing and curation metrics.\n- `station_coverage.csv` — PM2.5/PM10 coverage per station.\n- `feature_coverage_by_station.csv` — coverage for all pollutant and meteorological features.\n- `quality_review_summary.csv` — high-tail, negative, repeated-value and station-level diagnostics.\n- `source_integrity.csv` — expected and actual raw checksums.\n- `data_dictionary.csv` — curated field definitions and units.\n- `pipeline_summary.json` — machine-readable run summary.\n- `pipeline_run_manifest.json` — source/output hashes and runtime versions.\n- `invalid_timestamp_quarantine.csv` — malformed non-footer rows, when present.\n\n## Phase 3 exit assessment\n\n**Data engineering pipeline executed successfully.** Both data families are curated separately and stored as Parquet. Review flags remain attached to the data and in the reports.\n\n**Not approved yet:** merging AQI with pollutant concentrations; timezone assignment for historical timestamps; geospatial inference; imputation; model training. Those require separate evidence and later phase decisions.\n\n## Next recommended step\n\nPhase 4 exploratory analysis should begin with the 2024–2025 pollutant dataset, treating long missing periods explicitly. Historical AQI can be analysed as its own separate product. Before PM2.5 forecasting, design chronological holdout periods and persistence baselines; do not use random row-wise splits.\n"""
    (REPORT_DIR/"PHASE3_DATA_ENGINEERING_REPORT.md").write_text(md,encoding="utf-8")
    return summary


def _require_pyarrow():
    """Load the real PyArrow package or raise an actionable pipeline error.

    Kept as a separate function so integration tests can isolate the Parquet writer
    without inserting a fake `pyarrow` module into sys.modules. Pandas may use
    Arrow-backed extension arrays and expects the real package API to be present.
    """
    try:
        import pyarrow
    except ImportError as exc:
        raise PipelineError(
            "PyArrow is required for Parquet outputs. Run RUN_PHASE3.bat to install dependencies."
        ) from exc
    return pyarrow


def run_pipeline() -> dict[str,Any]:
    # Preflight dependency check before writing any outputs.
    _require_pyarrow()
    registry=load_registry(); integrity=_verify_sources()
    historical_frames=[]; hist_summaries=[]; hist_issues=[]
    pollutant_frames=[]; pollutant_summaries=[]; quarantine_frames=[]
    for station_cfg in registry:
        hist_path=RAW_DIR/station_cfg["historical_file"]
        frame,summary,issues=parse_historical_aqi(hist_path,station_cfg["station"],station_cfg["historical_resource_id"])
        historical_frames.append(frame); hist_summaries.append(summary); hist_issues.extend(issues)
        new_path=RAW_DIR/station_cfg["new_file"]
        frame2,summary2,quarantine=parse_pollutant_file(new_path,station_cfg,station_cfg["new_resource_id"])
        pollutant_frames.append(frame2); pollutant_summaries.append(summary2)
        if not quarantine.empty: quarantine_frames.append(quarantine)
    historical=pd.concat(historical_frames,ignore_index=True) if historical_frames else pd.DataFrame()
    pollutant=pd.concat(pollutant_frames,ignore_index=True) if pollutant_frames else pd.DataFrame()
    # Fail closed on duplicate time keys rather than silently keeping one.
    if not historical.empty and historical.duplicated(["source_resource_id","timestamp"]).any():
        raise PipelineError("Duplicate historical station-hour keys detected. Inspect source data before proceeding.")
    if not pollutant.empty and pollutant.duplicated(["station_id","timestamp_utc"]).any():
        raise PipelineError("Duplicate station/timestamp keys detected. Inspect source data before proceeding.")
    # Preserve parser warnings for review.
    REPORT_DIR.mkdir(parents=True,exist_ok=True)
    if hist_issues:
        write_csv_atomic(pd.DataFrame(hist_issues),REPORT_DIR/"historical_parse_issues.csv")
    elif (REPORT_DIR/"historical_parse_issues.csv").exists():
        (REPORT_DIR/"historical_parse_issues.csv").unlink()
    quarantine=pd.concat(quarantine_frames,ignore_index=True) if quarantine_frames else pd.DataFrame()
    if not quarantine.empty: write_csv_atomic(quarantine,REPORT_DIR/"invalid_timestamp_quarantine.csv")
    elif (REPORT_DIR/"invalid_timestamp_quarantine.csv").exists(): (REPORT_DIR/"invalid_timestamp_quarantine.csv").unlink()
    hist_out=PROCESSED_DIR/"historical_aqi"/"hourly_aqi.parquet"
    pol_out=PROCESSED_DIR/"pollutant_observations"/"pollutant_observations.parquet"
    parquet_meta={
        _manifest_path(hist_out):write_parquet_atomic(historical,hist_out),
        _manifest_path(pol_out):write_parquet_atomic(pollutant,pol_out),
    }
    run_id=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    summary=_write_report(historical,pollutant,hist_summaries,pollutant_summaries,integrity,len(quarantine),parquet_meta,run_id)
    # A reproducibility manifest includes source hashes, output hashes and versions.
    output_files=[hist_out,pol_out]
    outputs={_manifest_path(p):file_hashes(p) for p in output_files}
    run_manifest={"run_id":run_id,"summary":summary,"source_files":integrity,"outputs":outputs,
                  "python_version":platform.python_version(),"pandas_version":pd.__version__}
    write_json_atomic(REPORT_DIR/"pipeline_run_manifest.json",run_manifest)
    # Remove a stale failure marker only after the full pipeline and manifest finish.
    stale_error_log = REPORT_DIR / "phase3_error.log"
    if stale_error_log.exists():
        stale_error_log.unlink()
    return summary
