import csv
from io import StringIO
from pathlib import Path
from typing import Optional

from backend.models import Dataset
from backend.privacy import data_issues_view


_ISSUE_FIELDS = [
    "file",
    "row",
    "record_id",
    "field",
    "code",
    "severity",
    "message",
    "handling",
]


def data_issues_csv_bytes(
    dataset: Dataset,
    severity: Optional[str] = None,
    issue_type: Optional[str] = None,
) -> bytes:
    """Return the privacy-safe issue view as UTF-8 CSV bytes."""
    issue_rows = data_issues_view(
        dataset,
        severity=severity,
        issue_type=issue_type,
    )["issues"]
    if not isinstance(issue_rows, list):
        raise TypeError("Data issue view must provide an issues list.")

    output = StringIO(newline="")
    writer = csv.DictWriter(
        output,
        fieldnames=_ISSUE_FIELDS,
        extrasaction="raise",
    )
    writer.writeheader()
    writer.writerows(issue_rows)
    return output.getvalue().encode("utf-8-sig")


def export_data_issues_csv(
    dataset: Dataset,
    destination: Path,
    severity: Optional[str] = None,
    issue_type: Optional[str] = None,
) -> int:
    """Write the privacy-safe issue view to CSV and return its row count."""
    issue_rows = data_issues_view(
        dataset,
        severity=severity,
        issue_type=issue_type,
    )["issues"]
    if not isinstance(issue_rows, list):
        raise TypeError("Data issue view must provide an issues list.")

    Path(destination).write_bytes(
        data_issues_csv_bytes(dataset, severity, issue_type)
    )
    return len(issue_rows)
