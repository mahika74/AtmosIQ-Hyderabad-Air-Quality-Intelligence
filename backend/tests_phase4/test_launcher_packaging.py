from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_phase4_windows_launchers_have_clean_text_and_expected_steps():
    for name in ("RUN_PHASE4.bat", "VERIFY_PHASE4.bat"):
        path = PROJECT_ROOT / name
        payload = path.read_bytes()
        assert payload.endswith(b"\r\n")
        assert not any(byte < 32 and byte not in (9, 10, 13) for byte in payload)
        text = payload.decode("utf-8")
        assert 'cd /d "%~dp0"' in text
        assert 'set "PYTHONHOME="' in text
        assert 'set "PYTHONPATH="' in text

    runner = (PROJECT_ROOT / "RUN_PHASE4.bat").read_text(encoding="utf-8")
    for required in (
        "backend\\requirements.txt",
        "backend\\tests backend\\tests_phase3 -q",
        "backend\\tests_phase4 -q",
        "run_phase3_pipeline.py",
        "run_phase4_eda.py --preflight",
        "run_phase4_eda.py --verify-outputs",
    ):
        assert required in runner


def test_phase4_runner_import_check_works_outside_project_directory(tmp_path):
    script = PROJECT_ROOT / "backend" / "scripts" / "run_phase4_eda.py"
    result = subprocess.run(
        [sys.executable, str(script), "--check-import"],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
        env={**os.environ, "PYTHONPATH": ""},
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "AtmosIQ Phase 4 import check: OK" in result.stdout
