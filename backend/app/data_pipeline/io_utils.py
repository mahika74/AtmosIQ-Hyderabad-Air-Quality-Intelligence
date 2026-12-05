from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
from typing import Any
import pandas as pd

class PipelineError(RuntimeError):
    """Actionable data-pipeline error."""


def file_hashes(path: Path) -> dict[str, Any]:
    sha=hashlib.sha256(); md5=hashlib.md5(); size=0
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            size += len(chunk); sha.update(chunk); md5.update(chunk)
    return {"size_bytes":size,"sha256":sha.hexdigest(),"md5":md5.hexdigest()}


def write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+".tmp")
    tmp.write_text(json.dumps(payload,indent=2,default=str),encoding="utf-8")
    os.replace(tmp,path)


def write_csv_atomic(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+".tmp")
    df.to_csv(tmp,index=False,encoding="utf-8")
    os.replace(tmp,path)


def write_parquet_atomic(df: pd.DataFrame, path: Path) -> dict[str, Any]:
    try:
        import pyarrow  # noqa: F401
    except ImportError as exc:
        raise PipelineError(
            "PyArrow is not installed. Run RUN_PHASE3.bat or install backend requirements: "
            "python -m pip install -r backend/requirements.txt"
        ) from exc
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.stem+".tmp.parquet")
    try:
        df.to_parquet(tmp,index=False,engine="pyarrow",compression="zstd")
        import pyarrow.parquet as pq
        metadata=pq.ParquetFile(tmp).metadata
        if metadata.num_rows != len(df):
            raise PipelineError(f"Parquet row-count verification failed for {path.name}")
        result={"rows":metadata.num_rows,"columns":metadata.num_columns,"bytes":tmp.stat().st_size}
        os.replace(tmp,path)
        return result
    finally:
        if tmp.exists(): tmp.unlink()
