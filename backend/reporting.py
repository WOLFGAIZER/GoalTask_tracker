import csv
from pathlib import Path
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


def export_data_issues_csv(dataset: Dataset, destination: Path) -> int:
    """Write the privacy-safe data issue view to CSV and return its row count."""
    issue_rows = data_issues_view(dataset)["issues"]
    if not isinstance(issue_rows, list):
        raise TypeError("Data issue view must provide an issues list.")

    with Path(destination).open(
        "w",
        encoding="utf-8-sig",
        newline="",
    ) as file_handle:
        writer = csv.DictWriter(
            file_handle,
            fieldnames=_ISSUE_FIELDS,
            extrasaction="raise",
        )
        writer.writeheader()
        writer.writerows(issue_rows)
    return len(issue_rows)
