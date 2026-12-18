import argparse
import json
from datetime import date
from pathlib import Path
from typing import Optional, Sequence

from backend.config import DATA_DIR, REFERENCE_DATE
from backend.ingestion import load_dataset
from backend.privacy import data_issues_view
from backend.engine import partner_summary


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Load and validate coaching tracker CSV data."
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DATA_DIR,
        help="Folder containing coaches.csv, coachees.csv, goals.csv, and sessions.csv.",
    )
    parser.add_argument(
        "--as-of",
        type=date.fromisoformat,
        default=REFERENCE_DATE,
        help="Reference date in YYYY-MM-DD format (default: 2026-12-10).",
    )
    args = parser.parse_args(argv)

    dataset = load_dataset(args.data_dir, args.as_of)
    output = {
        "summary": partner_summary(dataset, args.as_of),
        "data_quality": data_issues_view(dataset),
    }
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())