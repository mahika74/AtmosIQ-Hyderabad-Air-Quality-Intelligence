from __future__ import annotations
from pathlib import Path
from typing import Any
import pandas as pd
from .config import NUMERIC_COLUMNS, REQUIRED_NEW_COLUMNS
from .io_utils import PipelineError


def _is_footer_row(frame: pd.DataFrame) -> pd.Series:
    """Identify only the source's explicit trailing year marker (Station ID=2025, all else blank)."""
    if "Station ID" not in frame or "Timestamp" not in frame:
        return pd.Series(False,index=frame.index)
    station_marker=frame["Station ID"].astype(str).str.strip().eq("2025")
    other_columns=[c for c in frame.columns if c!="Station ID"]
    blank_other=frame[other_columns].astype(str).apply(lambda col:col.str.strip().eq("" )).all(axis=1)
    return station_marker & blank_other


def parse_pollutant_file(path: Path, station_cfg: dict[str, Any], resource_id: str) -> tuple[pd.DataFrame, dict[str, Any], pd.DataFrame]:
    """Read a station's 15-minute observations; preserve UTC and missing numeric values."""
    try:
        raw=pd.read_csv(path,dtype=str,keep_default_na=False,encoding="utf-8-sig",low_memory=False)
    except Exception as exc:
        raise PipelineError(f"Could not read {path.name}: {exc}") from exc
    missing=[c for c in REQUIRED_NEW_COLUMNS if c not in raw.columns]
    if missing:
        raise PipelineError(f"{path.name} is missing required columns: {', '.join(missing)}")

    footer_mask=_is_footer_row(raw)
    raw_data=raw.loc[~footer_mask].copy()
    timestamp_text=raw_data["Timestamp"].astype(str).str.strip()
    timestamps=pd.to_datetime(timestamp_text,utc=True,errors="coerce",format="mixed")
    invalid_mask=timestamps.isna()
    quarantine=raw_data.loc[invalid_mask].copy()
    if not quarantine.empty:
        quarantine.insert(0,"source_file",path.name)
        quarantine.insert(1,"quarantine_reason","non_footer_row_with_invalid_timestamp")
        quarantine.insert(2,"source_row_number",quarantine.index+2)
    valid=raw_data.loc[~invalid_mask].copy()
    valid_timestamps=timestamps.loc[~invalid_mask]

    observed_ids=sorted(set(valid["Station ID"].astype(str).str.strip().loc[lambda s:s.ne("")].tolist()))
    expected_id=station_cfg["station_id"]
    if observed_ids != [expected_id]:
        raise PipelineError(f"{path.name}: expected Station ID {expected_id!r}, found {observed_ids!r}")
    if valid["Station Name"].astype(str).str.strip().eq("").any():
        raise PipelineError(f"{path.name}: one or more valid timestamp rows have a blank Station Name")

    out=pd.DataFrame({
        "observation_id":expected_id+":"+valid_timestamps.astype(str),
        "station_id":valid["Station ID"].astype("string").str.strip().to_numpy(),
        "station_name":station_cfg["station"],
        "source_station_name":valid["Station Name"].astype("string").str.strip().to_numpy(),
        "state":valid["State"].astype("string").str.strip().to_numpy(),
        "city":valid["City"].astype("string").str.strip().to_numpy(),
        "timestamp_utc":valid_timestamps.to_numpy(),
        "timestamp_timezone_status":"explicit_utc_offset_in_source",
        "source_file":path.name,
        "source_resource_id":resource_id,
        "source_row_number":(valid.index+2).astype("int64"),
    })
    for source_col,(canonical,unit,_description) in NUMERIC_COLUMNS.items():
        if source_col not in valid.columns:
            out[canonical]=pd.Series([float("nan")]*len(valid),dtype="float64")
        else:
            out[canonical]=pd.to_numeric(valid[source_col].astype(str).str.strip().replace("",pd.NA),errors="coerce").astype("float64").to_numpy()

    out["is_duplicate_timestamp"]=pd.Series(out["timestamp_utc"]).duplicated(keep=False).to_numpy()
    out["pm25_missing"]=out["pm25_ug_m3"].isna()
    out["pm10_missing"]=out["pm10_ug_m3"].isna()
    out["pm25_gt_pm10_review"]=(out["pm25_ug_m3"].notna() & out["pm10_ug_m3"].notna() & (out["pm25_ug_m3"]>out["pm10_ug_m3"]))
    out["pm25_negative_review"]=(out["pm25_ug_m3"]<0).fillna(False)
    out["pm10_negative_review"]=(out["pm10_ug_m3"]<0).fillna(False)
    # Statistical tail markers are review-only and never remove or cap records.
    q25=float(out["pm25_ug_m3"].quantile(0.999)) if out["pm25_ug_m3"].notna().any() else None
    q10=float(out["pm10_ug_m3"].quantile(0.999)) if out["pm10_ug_m3"].notna().any() else None
    out["pm25_p999_review_threshold_ug_m3"]=q25
    out["pm10_p999_review_threshold_ug_m3"]=q10
    out["pm25_upper_tail_review"]=(out["pm25_ug_m3"]>q25).fillna(False) if q25 is not None else False
    out["pm10_upper_tail_review"]=(out["pm10_ug_m3"]>q10).fillna(False) if q10 is not None else False
    flag_columns=["pm25_missing","pm10_missing","pm25_gt_pm10_review","pm25_negative_review","pm10_negative_review","pm25_upper_tail_review","pm10_upper_tail_review","is_duplicate_timestamp"]
    out["quality_flags"]=out[flag_columns].apply(lambda row:";".join(c for c in flag_columns if bool(row[c])),axis=1)

    ts=pd.Series(out["timestamp_utc"])
    deltas=ts.sort_values().diff().dropna()
    non_15=(deltas != pd.Timedelta(minutes=15)).sum()
    pm25_gap=_longest_missing_run(out["pm25_ug_m3"],out["timestamp_utc"])
    pm10_gap=_longest_missing_run(out["pm10_ug_m3"],out["timestamp_utc"])
    summary={
        "source_file":path.name,"station":station_cfg["station"],"station_id":expected_id,
        "dataset_family":"pollutant_15min","source_rows_including_footer":len(raw),
        "footer_rows_excluded":int(footer_mask.sum()),"valid_timestamp_rows":len(out),
        "invalid_timestamp_rows_quarantined":len(quarantine),
        "duplicate_timestamps":int(out["is_duplicate_timestamp"].sum()),
        "timestamp_start_utc":ts.min().isoformat() if len(ts) else None,
        "timestamp_end_utc":ts.max().isoformat() if len(ts) else None,
        "modal_interval_minutes":15 if len(deltas) and (deltas==pd.Timedelta(minutes=15)).mean()>=0.99 else None,
        "non_15_minute_steps":int(non_15),
        "pm25_valid_count":int(out["pm25_ug_m3"].notna().sum()),
        "pm25_coverage_pct":round(float(out["pm25_ug_m3"].notna().mean()*100),2) if len(out) else 0,
        "pm10_valid_count":int(out["pm10_ug_m3"].notna().sum()),
        "pm10_coverage_pct":round(float(out["pm10_ug_m3"].notna().mean()*100),2) if len(out) else 0,
        "pm25_negative_count":int(out["pm25_negative_review"].sum()),
        "pm10_negative_count":int(out["pm10_negative_review"].sum()),
        "pm25_gt_pm10_review_count":int(out["pm25_gt_pm10_review"].sum()),
        "pm25_p999_threshold":q25,"pm25_p999_review_count":int(out["pm25_upper_tail_review"].sum()),
        "pm10_p999_threshold":q10,"pm10_p999_review_count":int(out["pm10_upper_tail_review"].sum()),
        "pm25_longest_missing_run_slots":pm25_gap["slots"],
        "pm25_longest_missing_run_hours":pm25_gap["hours"],
        "pm25_longest_missing_start_utc":pm25_gap["start_utc"],
        "pm25_longest_missing_end_utc":pm25_gap["end_utc"],
        "pm10_longest_missing_run_slots":pm10_gap["slots"],
        "pm10_longest_missing_run_hours":pm10_gap["hours"],
        "pm10_longest_missing_start_utc":pm10_gap["start_utc"],
        "pm10_longest_missing_end_utc":pm10_gap["end_utc"],
        "pm25_min":float(out["pm25_ug_m3"].min()) if out["pm25_ug_m3"].notna().any() else None,
        "pm25_median":float(out["pm25_ug_m3"].median()) if out["pm25_ug_m3"].notna().any() else None,
        "pm25_max":float(out["pm25_ug_m3"].max()) if out["pm25_ug_m3"].notna().any() else None,
        "pm10_min":float(out["pm10_ug_m3"].min()) if out["pm10_ug_m3"].notna().any() else None,
        "pm10_median":float(out["pm10_ug_m3"].median()) if out["pm10_ug_m3"].notna().any() else None,
        "pm10_max":float(out["pm10_ug_m3"].max()) if out["pm10_ug_m3"].notna().any() else None,
        "pm25_integer_value_pct":round(float((out.loc[out["pm25_ug_m3"].notna(),"pm25_ug_m3"]%1==0).mean()*100),2) if out["pm25_ug_m3"].notna().any() else None,
        "pm10_integer_value_pct":round(float((out.loc[out["pm10_ug_m3"].notna(),"pm10_ug_m3"]%1==0).mean()*100),2) if out["pm10_ug_m3"].notna().any() else None,
        "pm25_adjacent_repeat_pct":_adjacent_repeat_pct(out["pm25_ug_m3"]),
        "pm10_adjacent_repeat_pct":_adjacent_repeat_pct(out["pm10_ug_m3"]),
    }
    return out,summary,quarantine



def _longest_missing_run(series: pd.Series, timestamps: pd.Series) -> dict[str, Any]:
    """Return the longest contiguous missing-value run on the source timestamp grid."""
    missing=series.isna().to_numpy()
    ts=pd.Series(timestamps).reset_index(drop=True)
    best_start=None; best_length=0; current_start=None; current_length=0
    for idx,is_missing in enumerate(missing):
        if is_missing:
            if current_start is None: current_start=idx
            current_length += 1
            if current_length > best_length:
                best_start=current_start; best_length=current_length
        else:
            current_start=None; current_length=0
    if best_start is None:
        return {"slots":0,"hours":0.0,"start_utc":None,"end_utc":None}
    end_idx=best_start+best_length-1
    return {
        "slots":int(best_length),
        "hours":round(best_length*15/60,2),
        "start_utc":ts.iloc[best_start].isoformat(),
        "end_utc":ts.iloc[end_idx].isoformat(),
    }

def _adjacent_repeat_pct(series: pd.Series) -> float | None:
    if len(series)<2: return None
    left=series.iloc[:-1].reset_index(drop=True); right=series.iloc[1:].reset_index(drop=True)
    comparable=left.notna() & right.notna()
    if not comparable.any(): return None
    return round(float((left[comparable].to_numpy()==right[comparable].to_numpy()).mean()*100),2)
