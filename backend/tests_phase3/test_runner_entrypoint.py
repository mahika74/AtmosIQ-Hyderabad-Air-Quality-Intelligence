from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def test_pipeline_runner_imports_backend_from_unrelated_working_directory(tmp_path):
    project_root = Path(__file__).resolve().parents[2]
    runner = project_root / "backend" / "scripts" / "run_phase3_pipeline.py"
    env = os.environ.copy()
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    result = subprocess.run(
        [sys.executable, str(runner), "--check-import"],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    assert "AtmosIQ backend import check: OK" in result.stdout
    assert str(project_root / "backend") in result.stdout
