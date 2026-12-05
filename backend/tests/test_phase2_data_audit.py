from pathlib import Path
import importlib.util
import json
import hashlib

import pandas as pd

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "phase2_data_audit.py"
spec = importlib.util.spec_from_file_location("phase2_data_audit", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(module)


def test_quick_profile_selects_four_station_pairings():
    config = json.loads((Path(__file__).resolve().parents[2] / "data/opencity_sources.json").read_text(encoding="utf-8"))
    package, resources = module.curated_resource_fallback(config)
    selected = module.choose_resources(resources, "quick")
    recent = module.choose_resources([dict(r) for r in resources], "recent-four")
    assert package["metadata_source"] == "bundled_source_catalogue"
    assert len(selected) == 8
    assert len(recent) == 4
    assert {r["atmosiq_station_match"] for r in selected} == {
        "ecil kapra", "iith kandi", "zoo park", "new malakpet"
    }
    assert sum(r["atmosiq_period_candidate"] == "2017-2023_hourly_candidate" for r in selected) == 4
    assert sum(r["atmosiq_period_candidate"] == "2024-2025_15min_candidate" for r in selected) == 4


def test_catalogue_keeps_distinct_download_hosts_and_resource_pages():
    config = json.loads((Path(__file__).resolve().parents[2] / "data/opencity_sources.json").read_text(encoding="utf-8"))
    resources = config["resource_fallback"]
    legacy = [r for r in resources if "2017-2023" in r["name"]]
    recent = [r for r in resources if "2024-25" in r["name"]]
    assert len(legacy) == len(recent) == 4
    assert all("newdata.opencity.in" in r["url"] for r in legacy)
    assert all("data.opencity.in" in r["url"] for r in recent)
    assert all(r["resource_page"].startswith("https://data.opencity.in/dataset/") for r in resources)


def test_detect_pollutants_and_units():
    cols = ["Timestamp", "Station Name", "PM2.5 (ug/m3)", "PM10 (ug/m3)", "NOx (ppb)"]
    found = module.pollutant_columns(cols)
    assert found == {"PM2.5": "PM2.5 (ug/m3)", "PM10": "PM10 (ug/m3)", "NOx": "NOx (ppb)"}
    assert module.header_unit(found["PM2.5"]) == "ug/m3"
    assert module.identify_timestamp(["Date (IST)", "PM2.5"]) == "Date (IST)"
    assert module.identify_timestamp(["Observation Date", "PM10"]) == "Observation Date"


def test_audit_file_profiles_schema_and_temporal_range(tmp_path, monkeypatch):
    root = tmp_path / "AtmosIQ"
    (root / "data/raw/opencity").mkdir(parents=True)
    csv_path = root / "data/raw/opencity/ecil_kapra_sample.csv"
    pd.DataFrame({
        "Station ID": ["S1", "S1", "S1"],
        "Station Name": ["ECIL Kapra"] * 3,
        "Timestamp": ["2024-01-01 00:00:00", "2024-01-01 00:15:00", "2024-01-01 00:30:00"],
        "PM2.5 (ug/m3)": [10, 12, None],
        "PM10 (ug/m3)": [20, 22, 21],
    }).to_csv(csv_path, index=False)
    monkeypatch.setattr(module, "ROOT", root)
    result = module.audit_one_file(csv_path)
    assert result["rows"] == 3
    assert result["timestamp_min"].startswith("2024-01-01T00:00:00")
    assert result["timestamp_max"].startswith("2024-01-01T00:30:00")
    assert result["modal_interval_minutes"] == 15.0
    assert result["pollutants"]["PM2.5"]["numeric_coverage_pct"] == 66.667
    assert result["station_names_observed"] == ["ECIL Kapra"]
    assert result["timestamp_timezone_note"].startswith("naive timestamps")


def test_long_format_station_coordinates_and_sampling_by_station_sensor(tmp_path, monkeypatch):
    root = tmp_path / "AtmosIQ"
    (root / "data/raw/opencity").mkdir(parents=True)
    csv_path = root / "data/raw/opencity/long.csv"
    pd.DataFrame({
        "station_id": ["A", "A", "A", "A"],
        "station_name": ["ECIL Kapra"] * 4,
        "sensor_id": ["101", "101", "102", "102"],
        "parameter": ["PM2.5 (ug/m3)", "PM2.5 (ug/m3)", "PM10 (ug/m3)", "PM10 (ug/m3)"],
        "unit": ["ug/m3"] * 4,
        "value": [20, 25, 40, 42],
        "timestamp": ["2024-01-01T00:00:00+00:00", "2024-01-01T01:00:00+00:00", "2024-01-01T00:00:00+00:00", "2024-01-01T01:00:00+00:00"],
        "station_latitude": [17.47] * 4,
        "station_longitude": [78.56] * 4,
    }).to_csv(csv_path, index=False)
    monkeypatch.setattr(module, "ROOT", root)
    result = module.audit_one_file(csv_path)
    assert result["data_layout"] == "long_measurements"
    assert result["timestamp_valid_rows"] == 4
    assert result["modal_interval_minutes"] == 60.0
    assert result["pollutants"]["PM2.5"]["numeric_values"] == 2
    assert result["station_ids_observed"] == ["A"]
    assert result["latitude_column"] == "station_latitude"
    assert result["longitude_column"] == "station_longitude"


def test_full_quick_command_never_calls_network_and_creates_clear_pending_report(tmp_path, monkeypatch, capsys):
    root = tmp_path / "AtmosIQ"
    (root / "data").mkdir(parents=True)
    shipped_config = Path(__file__).resolve().parents[2] / "data" / "opencity_sources.json"
    config_path = root / "data/opencity_sources.json"
    config_path.write_text(shipped_config.read_text(encoding="utf-8"), encoding="utf-8")
    paths = {
        "ROOT": root,
        "DATA_RAW": root / "data/raw/opencity",
        "REPORTS": root / "data/reports/phase2",
        "CONFIG_PATH": config_path,
    }
    for name, path in paths.items():
        monkeypatch.setattr(module, name, path)
    monkeypatch.setattr(module, "load_config", lambda: json.loads(config_path.read_text(encoding="utf-8")))
    monkeypatch.setattr(module, "discover_resources", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network discovery must not exist")), raising=False)
    monkeypatch.setattr(module, "download_resources", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network downloads must not exist")), raising=False)
    monkeypatch.setattr("sys.argv", ["phase2_data_audit.py", "all", "--profile", "quick"])
    assert module.main() == 0

    report_dir = root / "data/reports/phase2"
    state = json.loads((report_dir / "source_intake_status.json").read_text(encoding="utf-8"))
    report = (report_dir / "FEASIBILITY_REPORT.md").read_text(encoding="utf-8")
    assert state["status"] == "manual_browser_download_required"
    assert state["network_requests_made"] is False
    assert state["selected_resource_count"] == 8
    assert "awaiting_authorized_source_files" in report
    assert "No observations, coverage, pollutant values, AQI values, or forecasts were fabricated or substituted." in report
    terminal = capsys.readouterr()
    assert "traceback" not in (terminal.out + terminal.err).lower()
    assert "error:" not in (terminal.out + terminal.err).lower()
    assert "403 Client Error" not in (terminal.out + terminal.err)


def test_audit_preserves_input_bytes_and_writes_successful_report(tmp_path, monkeypatch):
    root = tmp_path / "AtmosIQ"
    raw = root / "data/raw/opencity"
    raw.mkdir(parents=True)
    report_dir = root / "data/reports/phase2"
    monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(module, "DATA_RAW", raw)
    monkeypatch.setattr(module, "REPORTS", report_dir)
    monkeypatch.setattr(module, "CONFIG_PATH", root / "data/opencity_sources.json")
    (root / "data/opencity_sources.json").write_text(json.dumps({"resource_fallback": [], "station_aliases": {}}), encoding="utf-8")
    file = raw / "sample.csv"
    pd.DataFrame({"timestamp": ["2024-01-01T00:00:00Z"], "PM2.5": [11.0]}).to_csv(file, index=False)
    before = hashlib.sha256(file.read_bytes()).hexdigest()
    result = module.run_pipeline("quick", perform_audit=True)
    after = hashlib.sha256(file.read_bytes()).hexdigest()
    assert len(result) == 1
    assert before == after
    assert (report_dir / "FEASIBILITY_REPORT.md").exists()
    state = json.loads((report_dir / "source_intake_status.json").read_text(encoding="utf-8"))
    assert state["status"] == "local_files_present"
    assert state["local_csv_count"] == 1


def test_zero_byte_csv_is_reported_as_input_pending_not_crash(tmp_path, monkeypatch, capsys):
    root = tmp_path / "AtmosIQ"
    raw = root / "data/raw/opencity"
    raw.mkdir(parents=True)
    (raw / "empty.csv").write_bytes(b"")
    report_dir = root / "data/reports/phase2"
    monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(module, "DATA_RAW", raw)
    monkeypatch.setattr(module, "REPORTS", report_dir)
    monkeypatch.setattr(module, "CONFIG_PATH", root / "data/opencity_sources.json")
    (root / "data/opencity_sources.json").write_text(json.dumps({"resource_fallback": [], "station_aliases": {}}), encoding="utf-8")
    module.run_pipeline("quick", perform_audit=True)
    report = (report_dir / "FEASIBILITY_REPORT.md").read_text(encoding="utf-8")
    assert "No measurement data has been audited yet" in report
    failures = json.loads((report_dir / "audit_failures.json").read_text(encoding="utf-8"))
    assert failures[0]["error_type"] == "EmptySourceFile"
    terminal = capsys.readouterr()
    assert "traceback" not in (terminal.out + terminal.err).lower()


def test_actual_python_script_invocation_executes_and_creates_report(tmp_path):
    import shutil
    import subprocess
    import sys

    root = tmp_path / "AtmosIQ"
    scripts = root / "backend/scripts"
    scripts.mkdir(parents=True)
    (root / "data").mkdir()
    (root / "data/raw/opencity").mkdir(parents=True)
    shutil.copy2(SCRIPT, scripts / "phase2_data_audit.py")
    source_config = Path(__file__).resolve().parents[2] / "data/opencity_sources.json"
    shutil.copy2(source_config, root / "data/opencity_sources.json")

    completed = subprocess.run(
        [sys.executable, str(scripts / "phase2_data_audit.py"), "all", "--profile", "quick"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    report = root / "data/reports/phase2/FEASIBILITY_REPORT.md"
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert report.is_file()
    assert "Phase 2 report:" in completed.stdout
    assert "Traceback" not in completed.stderr
    assert "ERROR" not in completed.stderr
    assert "awaiting_authorized_source_files" in report.read_text(encoding="utf-8")



def test_mixed_timezone_values_are_flagged_and_temporal_metrics_suppressed():
    values = pd.Series([
        "2024-01-01T00:00:00+05:30",
        "2024-01-01 00:15:00",
    ])
    parsed, note, mode = module.parse_timestamp(values)
    assert parsed.notna().all()
    assert mode == "mixed"
    assert "mixed" in note


def test_wide_hour_columns_are_not_misreported_as_timestamped_pm25_data(tmp_path, monkeypatch):
    root = tmp_path / "AtmosIQ"
    raw = root / "data/raw/opencity"
    raw.mkdir(parents=True)
    columns = {f"{hour:02d}:00:00": [hour, None if hour == 4 else hour + 1] for hour in range(24)}
    frame = pd.DataFrame({"Observation Date": ["2017-01-01", "2017-01-02"], **columns})
    csv_path = raw / "old_station.csv"
    frame.to_csv(csv_path, index=False)
    monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(module, "DATA_RAW", raw)
    result = module.audit_one_file(csv_path)
    assert result["data_layout"] == "hourly_wide_pivot_candidate"
    assert result["hour_column_count"] == 24
    assert result["timestamp_column"] is None
    assert result["period_column_candidates"] == ["Observation Date"]
    assert result["hourly_pivot_numeric_summary"]["04:00:00"]["numeric_coverage_pct"] == 50.0
    assert result["pollutants"] == {}


def test_station_identifiers_preserve_leading_zeroes(tmp_path, monkeypatch):
    root = tmp_path / "AtmosIQ"
    raw = root / "data/raw/opencity"
    raw.mkdir(parents=True)
    csv_path = raw / "station.csv"
    csv_path.write_text(
        "Station ID,Station Name,Timestamp,PM2.5 (ug/m3)\n"
        "0017,ECIL Kapra,2024-01-01T00:00:00Z,12.5\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(module, "DATA_RAW", raw)
    result = module.audit_one_file(csv_path)
    assert result["station_ids_observed"] == ["0017"]


def test_windows_batch_launchers_have_valid_text_and_expected_paths():
    project_root = Path(__file__).resolve().parents[2]
    batch_files = [
        project_root / "RUN_PHASE2_QUICK.bat",
        project_root / "RUN_PHASE2_FULL.bat",
        project_root / "OPEN_OPENCITY_RESOURCE_PAGES.bat",
    ]
    for path in batch_files:
        payload = path.read_bytes()
        unexpected_controls = [byte for byte in payload if byte < 32 and byte not in (9, 10, 13)]
        assert not unexpected_controls, f"Unexpected control character in {path.name}: {unexpected_controls}"
        assert b"data\\raw\\opencity" in payload or path.name == "OPEN_OPENCITY_RESOURCE_PAGES.bat"
        assert payload.count(b"\r\n") == payload.count(b"\n"), f"Mixed line endings in {path.name}"
    quick = batch_files[0].read_text(encoding="ascii")
    for runner in batch_files[:2]:
        runner_bytes = runner.read_bytes()
        assert b".venv\\Scripts\\python.exe" in runner_bytes
        assert b"backend\\scripts\\phase2_data_audit.py all --profile" in runner_bytes
        assert b"backend\\requirements.txt" in runner_bytes
        assert b"backend\\tests" in runner_bytes
    assert b"all --profile quick" in batch_files[0].read_bytes()
    assert b"all --profile full" in batch_files[1].read_bytes()
    assert "activate.bat" not in quick.lower()



def test_long_parameter_parser_accepts_unit_suffixes_without_co2_false_positive():
    assert module.canonical_long_parameter("PM2.5 (ug/m3)") == "PM2.5"
    assert module.canonical_long_parameter("PM10 ug/m3") == "PM10"
    assert module.canonical_long_parameter("NO2 (ppb)") == "NO2"
    assert module.canonical_long_parameter("SO2 [ug/m3]") == "SO2"
    assert module.canonical_long_parameter("CO2 (ppm)") is None
    assert module.canonical_long_parameter("unrelated sensor") is None


def test_empty_timestamp_chunk_does_not_create_false_timezone_mix():
    empty = pd.Series([None, "", None], dtype="string")
    aware = pd.Series(["2024-01-01T00:00:00+05:30"], dtype="string")
    _, _, empty_mode = module.parse_timestamp(empty)
    _, _, aware_mode = module.parse_timestamp(aware)
    assert empty_mode == "empty"
    assert aware_mode == "offset_aware"


def test_gzip_csv_is_readable_and_original_is_preserved(tmp_path, monkeypatch):
    import gzip

    root = tmp_path / "AtmosIQ"
    raw = root / "data/raw/opencity"
    raw.mkdir(parents=True)
    path = raw / "sample.CSV.GZ"
    content = (
        "Station Name,Timestamp,PM2.5 (ug/m3)\n"
        "ECIL Kapra,2024-01-01T00:00:00Z,17.5\n"
    ).encode("utf-8")
    path.write_bytes(gzip.compress(content))
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(module, "DATA_RAW", raw)
    result = module.audit_one_file(path)
    after = hashlib.sha256(path.read_bytes()).hexdigest()
    assert result["rows"] == 1
    assert result["pollutants"]["PM2.5"]["numeric_values"] == 1
    assert result["sha256"] == before == after



def test_invalid_timestamp_placeholders_do_not_force_timezone_mode():
    invalid = pd.Series(["N/A", "unknown", ""], dtype="string")
    aware = pd.Series(["2024-01-01T00:00:00+05:30"], dtype="string")
    _, _, invalid_mode = module.parse_timestamp(invalid)
    _, _, aware_mode = module.parse_timestamp(aware)
    assert invalid_mode == "empty"
    assert aware_mode == "offset_aware"



def test_cp1252_semicolon_csv_is_audited_without_modifying_original(tmp_path, monkeypatch):
    root = tmp_path / "AtmosIQ"
    raw = root / "data/raw/opencity"
    raw.mkdir(parents=True)
    path = raw / "semi_colon.csv"
    path.write_bytes(
        "Station Name;Timestamp;PM2.5 (ug/m3)\nCafé Station;2024-01-01T00:00:00Z;12.5\n".encode("cp1252")
    )
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(module, "DATA_RAW", raw)
    result = module.audit_one_file(path)
    assert result["text_encoding"] == "cp1252"
    assert result["delimiter"] == ";"
    assert result["station_names_observed"] == ["Café Station"]
    assert result["pollutants"]["PM2.5"]["numeric_values"] == 1
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_header_only_csv_is_recorded_as_audit_failure(tmp_path, monkeypatch):
    root = tmp_path / "AtmosIQ"
    raw = root / "data/raw/opencity"
    raw.mkdir(parents=True)
    (raw / "header_only.csv").write_text("Timestamp,PM2.5\n", encoding="utf-8")
    report_dir = root / "data/reports/phase2"
    monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(module, "DATA_RAW", raw)
    monkeypatch.setattr(module, "REPORTS", report_dir)
    monkeypatch.setattr(module, "CONFIG_PATH", root / "data/opencity_sources.json")
    (root / "data/opencity_sources.json").write_text(json.dumps({"resource_fallback": [], "station_aliases": {}}), encoding="utf-8")
    results = module.audit_local_files()
    assert results == []
    failures = json.loads((report_dir / "audit_failures.json").read_text(encoding="utf-8"))
    assert failures[0]["error_type"] == "ValueError"
    assert "no measurement rows" in failures[0]["message"]



def test_catalogue_command_does_not_erase_previous_audit_results(tmp_path, monkeypatch):
    import shutil
    import subprocess
    import sys

    root = tmp_path / "AtmosIQ"
    scripts = root / "backend/scripts"
    scripts.mkdir(parents=True)
    (root / "data/raw/opencity").mkdir(parents=True)
    shutil.copy2(SCRIPT, scripts / "phase2_data_audit.py")
    source_config = Path(__file__).resolve().parents[2] / "data/opencity_sources.json"
    shutil.copy2(source_config, root / "data/opencity_sources.json")
    (root / "data/raw/opencity/sample.csv").write_text(
        "Timestamp,PM2.5\n2024-01-01T00:00:00Z,12.5\n", encoding="utf-8"
    )
    (root / "data/raw/opencity/header_only.csv").write_text("Timestamp,PM2.5\n", encoding="utf-8")
    first = subprocess.run(
        [sys.executable, str(scripts / "phase2_data_audit.py"), "all", "--profile", "quick"],
        cwd=root, capture_output=True, text=True, timeout=30,
    )
    assert first.returncode == 0, first.stdout + first.stderr
    audit_path = root / "data/reports/phase2/resource_audit.json"
    before = json.loads(audit_path.read_text(encoding="utf-8"))
    assert len(before) == 1
    failures_path = root / "data/reports/phase2/audit_failures.json"
    failures_before = json.loads(failures_path.read_text(encoding="utf-8"))
    assert len(failures_before) == 1

    second = subprocess.run(
        [sys.executable, str(scripts / "phase2_data_audit.py"), "catalogue", "--profile", "quick"],
        cwd=root, capture_output=True, text=True, timeout=30,
    )
    assert second.returncode == 0, second.stdout + second.stderr
    after = json.loads(audit_path.read_text(encoding="utf-8"))
    assert after == before
    failures_after = json.loads(failures_path.read_text(encoding="utf-8"))
    assert failures_after == failures_before
    report = (root / "data/reports/phase2/FEASIBILITY_REPORT.md").read_text(encoding="utf-8")
    assert "Measurement files successfully audited: **1**" in report
