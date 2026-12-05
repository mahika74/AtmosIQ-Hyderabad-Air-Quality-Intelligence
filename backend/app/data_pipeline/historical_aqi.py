from __future__ import annotations
import calendar, csv, math, re
from datetime import datetime
from pathlib import Path
from typing import Any
import pandas as pd

MONTHS={name.lower():i for i,name in enumerate(calendar.month_name) if name}
EXPECTED_HOURS=[f"{h:02d}:00:00" for h in range(24)]


def parse_historical_aqi(path: Path, station: str, resource_id: str) -> tuple[pd.DataFrame, dict[str, Any], list[dict[str, Any]]]:
    """Parse the OpenCity Year / Month / Day / Hour AQI matrix. Timezone stays unresolved."""
    current_year: int | None=None
    current_month: int | None=None
    current_month_label: str | None=None
    records: list[dict[str, Any]]=[]
    issues: list[dict[str, Any]]=[]
    year_markers=0; month_headers=0; day_rows=0; blank_cells=0
    with path.open("r",newline="",encoding="utf-8-sig",errors="replace") as f:
        reader=csv.reader(f)
        for line_no,row in enumerate(reader,start=1):
            if not row: continue
            first=(row[0] or "").strip().strip('"')
            if not first or first in {"\n","\r","\r\n"}: continue
            if first.lower()=="year":
                try:
                    current_year=int(row[1].strip())
                    year_markers += 1
                except (IndexError,ValueError):
                    issues.append({"source_file":path.name,"line_number":line_no,"issue":"invalid_year_marker","raw_value":first})
                    current_year=None
                continue
            match=re.fullmatch(r"([A-Za-z]+)-(\d{4})",first)
            if match:
                month_name, year_text=match.groups()
                current_month=MONTHS.get(month_name.lower())
                current_year=int(year_text)
                current_month_label=first
                header_hours=[(x or "").strip().strip('"') for x in row[1:25]]
                month_headers += 1
                if current_month is None:
                    issues.append({"source_file":path.name,"line_number":line_no,"issue":"unknown_month_name","raw_value":first})
                elif header_hours != EXPECTED_HOURS:
                    issues.append({"source_file":path.name,"line_number":line_no,"issue":"unexpected_hour_header","raw_value":"|".join(header_hours)})
                continue
            if re.fullmatch(r"\d{1,2}",first) and current_year and current_month:
                day=int(first); day_rows += 1
                cells=list(row[1:25])
                if len(cells)<24: cells.extend([""]*(24-len(cells)))
                for hour,raw_value in enumerate(cells[:24]):
                    value_text=(raw_value or "").strip().strip('"')
                    if not value_text:
                        blank_cells += 1
                        continue
                    try:
                        timestamp=datetime(current_year,current_month,day,hour)
                    except ValueError:
                        issues.append({"source_file":path.name,"line_number":line_no,"issue":"invalid_calendar_date_with_value","raw_value":f"{current_year}-{current_month}-{day} {hour}: {value_text}"})
                        continue
                    try:
                        value=float(value_text)
                    except ValueError:
                        issues.append({"source_file":path.name,"line_number":line_no,"issue":"non_numeric_aqi_cell","raw_value":value_text})
                        continue
                    if not math.isfinite(value):
                        issues.append({"source_file":path.name,"line_number":line_no,"issue":"non_finite_aqi_cell","raw_value":value_text})
                        continue
                    flags=[]
                    if value < 0 or value > 500: flags.append("outside_review_range_0_500")
                    records.append({
                        "observation_id":f"{resource_id}:{timestamp.isoformat()}",
                        "station_name":station,
                        "station_id":pd.NA,
                        "timestamp":timestamp,
                        "year":current_year,"month":current_month,"day":day,"hour":hour,
                        "aqi":value,
                        "aqi_unit":"index_points",
                        "timezone_status":"unresolved_source_timezone",
                        "source_month_label":current_month_label,
                        "source_resource_id":resource_id,
                        "source_file":path.name,
                        "source_line_number":line_no,
                        "quality_flags":";".join(flags),
                    })
    frame=pd.DataFrame.from_records(records)
    if frame.empty:
        frame=pd.DataFrame(columns=["observation_id","station_name","station_id","timestamp","year","month","day","hour","aqi","aqi_unit","timezone_status","source_month_label","source_resource_id","source_file","source_line_number","quality_flags"])
    else:
        frame["station_id"]=frame["station_id"].astype("string")
        frame["timestamp"]=pd.to_datetime(frame["timestamp"])
        frame["aqi"]=pd.to_numeric(frame["aqi"],errors="coerce").astype("float64")
        frame["year"]=frame["year"].astype("int16")
        for col in ["month","day","hour","source_line_number"]: frame[col]=frame[col].astype("int16")
        frame["source_month_label"]=frame["source_month_label"].astype("string")
    duplicate_count=int(frame["timestamp"].duplicated().sum()) if not frame.empty else 0
    if duplicate_count:
        frame["is_duplicate_timestamp"]=frame["timestamp"].duplicated(keep=False)
    else:
        frame["is_duplicate_timestamp"]=False
    summary={
        "source_file":path.name,"station":station,"dataset_family":"historical_hourly_aqi",
        "year_markers":year_markers,"month_headers":month_headers,"day_rows":day_rows,
        "observations":len(frame),"blank_hour_cells":blank_cells,
        "duplicate_timestamps":duplicate_count,"first_timestamp":str(frame["timestamp"].min()) if len(frame) else None,
        "last_timestamp":str(frame["timestamp"].max()) if len(frame) else None,
        "timezone_status":"unresolved_source_timezone","parse_issue_count":len(issues),
        "aqi_min":float(frame["aqi"].min()) if len(frame) else None,
        "aqi_median":float(frame["aqi"].median()) if len(frame) else None,
        "aqi_max":float(frame["aqi"].max()) if len(frame) else None,
    }
    return frame,summary,issues
