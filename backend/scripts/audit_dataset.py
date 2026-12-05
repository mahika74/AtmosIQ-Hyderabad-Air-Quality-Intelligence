from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.services.csv_audit import audit_csv  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only AtmosIQ CSV data audit")
    parser.add_argument("csv", help="Path to a source CSV file")
    parser.add_argument("--out", help="Optional path to write the JSON audit report")
    args = parser.parse_args()

    report = audit_csv(args.csv)
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        output_path = Path(args.out).expanduser()
        if not output_path.is_absolute():
            output_path = PROJECT_ROOT / output_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered + "\n", encoding="utf-8")
        print(f"Audit report written to: {output_path.resolve()}")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
