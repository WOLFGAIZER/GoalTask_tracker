import csv
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from backend.config import (
    CSV_FILES,
    DATA_DIR,
    RATING_MAX,
    RATING_MIN,
    REFERENCE_DATE,
)
from backend.models import Coach, Coachee, DataIssue, Dataset, Goal, Session


_REQUIRED_COLUMNS = {
    "coaches": {
        "coach_id",
        "coach_name",
        "languages",
        "max_active_coachees",
    },
    "coachees": {
        "coachee_id",
        "display_name",
        "bank",
        "sub_sector",
        "location",
        "function",
        "role_type",
        "nationalisation_track",
        "coach_id",
        "sponsor_role",
        "engagement_start",
        "engagement_end",
    },
    "goals": {
        "goal_id",
        "coachee_id",
        "goal_statement",
        "competency",
        "level_minus2",
        "level_minus1",
        "level_0",
        "level_plus1",
        "level_plus2",
        "baseline_rating",
    },
    "sessions": {
        "session_id",
        "goal_id",
        "coachee_id",
        "session_date",
        "gas_rating",
        "commitments_made",
        "commitments_kept",
        "sponsor_checkin",
        "private_note",
        "escalation_flag",
    },
}


def _add_issue(
    issues: List[DataIssue],
    file_name: str,
    row_number: Optional[int],
    record_id: Optional[str],
    field: Optional[str],
    code: str,
    severity: str,
    message: str,
    handling: str,
) -> None:
    issues.append(
        DataIssue(
            file_name=file_name,
            row_number=row_number,
            record_id=record_id,
            field=field,
            code=code,
            severity=severity,
            message=message,
            handling=handling,
        )
    )


def _read_csv(
    data_dir: Path,
    key: str,
    issues: List[DataIssue],
) -> Tuple[List[Tuple[int, Dict[str, str]]], int]:
    file_name = CSV_FILES[key]
    path = data_dir / file_name
    if not path.is_file():
        raise FileNotFoundError(
            "Required input file missing: {}".format(file_name)
        )
    with path.open("r", encoding="utf-8-sig", newline="") as file_handle:
        reader = csv.DictReader(file_handle)
        if reader.fieldnames is None:
            _add_issue(
                issues,
                file_name,
                None,
                None,
                None,
                "missing_header",
                "error",
                "The CSV has no header row.",
                "No records from this file can be loaded.",
            )
            return [], 0

        missing_columns = _REQUIRED_COLUMNS[key] - set(reader.fieldnames)
        for column in sorted(missing_columns):
            _add_issue(
                issues,
                file_name,
                None,
                None,
                column,
                "missing_column",
                "error",
                "Required column is missing from the CSV header.",
                "Rows with missing values will be skipped or excluded from the affected calculation.",
            )

        rows: List[Tuple[int, Dict[str, str]]] = []
        source_record_count = 0
        for row_number, raw_row in enumerate(reader, start=1):
            source_record_count = row_number
            if None in raw_row:
                _add_issue(
                    issues,
                    file_name,
                    row_number,
                    None,
                    None,
                    "extra_columns",
                    "error",
                    "The row has more values than the header defines.",
                    "The row is excluded.",
                )
                continue
            missing_cells = [
                column
                for column, value in raw_row.items()
                if column is not None and value is None
            ]
            if missing_cells:
                record_id_column = {
                    "coaches": "coach_id",
                    "coachees": "coachee_id",
                    "goals": "goal_id",
                    "sessions": "session_id",
                }[key]
                _add_issue(
                    issues,
                    file_name,
                    row_number,
                    raw_row.get(record_id_column),
                    ", ".join(missing_cells),
                    "missing_cells",
                    "error",
                    "The row has fewer values than the header defines.",
                    "The incomplete row is excluded.",
                )
                continue
            trimmed_fields = [
                column
                for column, value in raw_row.items()
                if column is not None
                and value is not None
                and value != value.strip()
            ]
            if trimmed_fields:
                record_id_column = {
                    "coaches": "coach_id",
                    "coachees": "coachee_id",
                    "goals": "goal_id",
                    "sessions": "session_id",
                }[key]
                _add_issue(
                    issues,
                    file_name,
                    row_number,
                    raw_row.get(record_id_column),
                    ", ".join(trimmed_fields),
                    "whitespace_normalized",
                    "warning",
                    "Leading or trailing whitespace was removed from one or more fields.",
                    "Values are trimmed in memory; the source CSV is unchanged.",
                )
            row = {
                column: (value or "").strip()
                for column, value in raw_row.items()
                if column is not None
            }
            rows.append((row_number, row))
        return rows, source_record_count


def _required_value(
    row: Dict[str, str],
    field_name: str,
    file_name: str,
    row_number: int,
    record_id: Optional[str],
    issues: List[DataIssue],
) -> Optional[str]:
    value = row.get(field_name, "").strip()
    if value:
        return value
    _add_issue(
        issues,
        file_name,
        row_number,
        record_id,
        field_name,
        "missing_value",
        "error",
        "Required value is blank.",
        "The record is excluded from calculations that require this value.",
    )
    return None


def _parse_integer(
    value: str,
    file_name: str,
    row_number: int,
    record_id: Optional[str],
    field_name: str,
    issues: List[DataIssue],
    required: bool = False,
) -> Optional[int]:
    if not value:
        if required:
            _add_issue(
                issues,
                file_name,
                row_number,
                record_id,
                field_name,
                "missing_value",
                "warning",
                "Numeric value is blank.",
                "Keep the record, but omit this value from calculations that require it.",
            )
        return None
    try:
        return int(value)
    except ValueError:
        _add_issue(
            issues,
            file_name,
            row_number,
            record_id,
            field_name,
            "invalid_integer",
            "error",
            "Value must be a whole number.",
            "Omit this value from calculations and keep the issue visible.",
        )
        return None


def _parse_date(
    value: str,
    file_name: str,
    row_number: int,
    record_id: Optional[str],
    field_name: str,
    issues: List[DataIssue],
    allow_day_first: bool = False,
) -> Optional[date]:
    if not value:
        _add_issue(
            issues,
            file_name,
            row_number,
            record_id,
            field_name,
            "missing_date",
            "warning",
            "Date value is blank.",
            "Keep the record, but exclude it from calculations that require a date.",
        )
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        if allow_day_first:
            try:
                parsed = datetime.strptime(value, "%d/%m/%Y").date()
            except ValueError:
                parsed = None
            if parsed is not None:
                _add_issue(
                    issues,
                    file_name,
                    row_number,
                    record_id,
                    field_name,
                    "date_normalized",
                    "warning",
                    "Date uses day/month/year rather than ISO format.",
                    "Parsed as day-first and normalized in memory; source CSV is unchanged.",
                )
                return parsed
        _add_issue(
            issues,
            file_name,
            row_number,
            record_id,
            field_name,
            "invalid_date",
            "error",
            "Date must use YYYY-MM-DD format.",
            "Exclude the record from calculations that require a date.",
        )
        return None


def _parse_boolean(
    value: str,
    file_name: str,
    row_number: int,
    record_id: Optional[str],
    field_name: str,
    issues: List[DataIssue],
) -> Optional[bool]:
    normalized = value.strip().casefold()
    if normalized in {"y", "yes", "true", "1"}:
        if normalized != "y":
            _add_issue(
                issues,
                file_name,
                row_number,
                record_id,
                field_name,
                "inconsistent_boolean",
                "warning",
                "Boolean value uses a non-standard spelling.",
                "Normalize to true in memory and keep the original CSV unchanged.",
            )
        return True
    if normalized in {"n", "no", "false", "0"}:
        if normalized != "n":
            _add_issue(
                issues,
                file_name,
                row_number,
                record_id,
                field_name,
                "inconsistent_boolean",
                "warning",
                "Boolean value uses a non-standard spelling.",
                "Normalize to false in memory and keep the original CSV unchanged.",
            )
        return False
    _add_issue(
        issues,
        file_name,
        row_number,
        record_id,
        field_name,
        "invalid_boolean",
        "warning",
        "Value must be one of Y/Yes/True/1 or N/No/False/0.",
        "Treat the value as unknown; do not silently assume true or false.",
    )
    return None


def _is_active(coachee: Coachee, reference_date: date) -> bool:
    started = coachee.engagement_start is None or coachee.engagement_start <= reference_date
    not_ended = coachee.engagement_end is None or coachee.engagement_end >= reference_date
    return started and not_ended


def load_dataset(
    data_dir: Path = DATA_DIR,
    reference_date: date = REFERENCE_DATE,
) -> Dataset:
    """Load goals and sessions, establish their relationships, and log issues.

    Sessions are interactions recorded for a goal and coachee. Commitment
    columns are aggregate counts for actions agreed during a session; this
    dataset does not contain commitment text or separate commitment records.
    """
    data_dir = Path(data_dir)
    dataset = Dataset()
    issues = dataset.issues

    coach_rows, source_count = _read_csv(data_dir, "coaches", issues)
    dataset.source_record_counts[CSV_FILES["coaches"]] = source_count
    coach_ids: Set[str] = set()
    coach_row_numbers: Dict[str, int] = {}
    for row_number, row in coach_rows:
        file_name = CSV_FILES["coaches"]
        coach_id = _required_value(
            row, "coach_id", file_name, row_number, None, issues
        )
        if coach_id is None:
            continue
        if coach_id in coach_ids:
            _add_issue(
                issues,
                file_name,
                row_number,
                coach_id,
                "coach_id",
                "duplicate_record",
                "warning",
                "Coach ID appears more than once.",
                "Keep the first record and exclude this duplicate row.",
            )
            continue
        coach_ids.add(coach_id)
        coach_row_numbers[coach_id] = row_number
        maximum = _parse_integer(
            row.get("max_active_coachees", ""),
            file_name,
            row_number,
            coach_id,
            "max_active_coachees",
            issues,
            required=True,
        )
        if maximum is not None and maximum < 0:
            _add_issue(
                issues,
                file_name,
                row_number,
                coach_id,
                "max_active_coachees",
                "negative_limit",
                "error",
                "Maximum caseload cannot be negative.",
                "Do not use the invalid limit for caseload comparisons.",
            )
            maximum = None
        dataset.coaches.append(
            Coach(
                coach_id=coach_id,
                coach_name=row.get("coach_name", ""),
                languages=[
                    language.strip()
                    for language in row.get("languages", "").split(";")
                    if language.strip()
                ],
                max_active_coachees=maximum,
            )
        )

    coachee_rows, source_count = _read_csv(data_dir, "coachees", issues)
    dataset.source_record_counts[CSV_FILES["coachees"]] = source_count
    coachee_ids: Set[str] = set()
    for row_number, row in coachee_rows:
        file_name = CSV_FILES["coachees"]
        coachee_id = _required_value(
            row, "coachee_id", file_name, row_number, None, issues
        )
        if coachee_id is None:
            continue
        if coachee_id in coachee_ids:
            _add_issue(
                issues,
                file_name,
                row_number,
                coachee_id,
                "coachee_id",
                "duplicate_record",
                "warning",
                "Coachee ID appears more than once.",
                "Keep the first record and exclude this duplicate row.",
            )
            continue
        coachee_ids.add(coachee_id)

        coach_id = row.get("coach_id", "")
        if coach_id and coach_id not in coach_ids:
            _add_issue(
                issues,
                file_name,
                row_number,
                coachee_id,
                "coach_id",
                "orphan_coach",
                "warning",
                "Assigned coach does not exist in coaches.csv.",
                "Keep the coachee in cohort views, but do not assign them to a coach caseload.",
            )
        start = _parse_date(
            row.get("engagement_start", ""),
            file_name,
            row_number,
            coachee_id,
            "engagement_start",
            issues,
        )
        end = _parse_date(
            row.get("engagement_end", ""),
            file_name,
            row_number,
            coachee_id,
            "engagement_end",
            issues,
        )
        if start is not None and end is not None and start > end:
            _add_issue(
                issues,
                file_name,
                row_number,
                coachee_id,
                "engagement_end",
                "invalid_engagement_range",
                "warning",
                "Engagement end date is earlier than the start date.",
                "Flag the coachee as having an invalid engagement range.",
            )
        dataset.coachees.append(
            Coachee(
                coachee_id=coachee_id,
                display_name=row.get("display_name", ""),
                bank=row.get("bank", ""),
                sub_sector=row.get("sub_sector", ""),
                location=row.get("location", ""),
                function=row.get("function", ""),
                role_type=row.get("role_type", ""),
                nationalisation_track=row.get("nationalisation_track", ""),
                coach_id=coach_id,
                sponsor_role=row.get("sponsor_role", ""),
                engagement_start=start,
                engagement_end=end,
            )
        )

    goal_rows, source_count = _read_csv(data_dir, "goals", issues)
    dataset.source_record_counts[CSV_FILES["goals"]] = source_count
    goal_ids: Set[str] = set()
    for row_number, row in goal_rows:
        file_name = CSV_FILES["goals"]
        goal_id = _required_value(
            row, "goal_id", file_name, row_number, None, issues
        )
        coachee_id = _required_value(
            row, "coachee_id", file_name, row_number, goal_id, issues
        )
        if goal_id is None or coachee_id is None:
            continue
        if goal_id in goal_ids:
            _add_issue(
                issues,
                file_name,
                row_number,
                goal_id,
                "goal_id",
                "duplicate_record",
                "warning",
                "Goal ID appears more than once.",
                "Keep the first record and exclude this duplicate row.",
            )
            continue
        goal_ids.add(goal_id)
        if coachee_id not in coachee_ids:
            dataset.excluded_goal_ids.add(goal_id)
            _add_issue(
                issues,
                file_name,
                row_number,
                goal_id,
                "coachee_id",
                "orphan_coachee",
                "error",
                "Goal references a coachee that does not exist.",
                "Exclude the goal from pathway and cohort calculations.",
            )

        baseline = _parse_integer(
            row.get("baseline_rating", ""),
            file_name,
            row_number,
            goal_id,
            "baseline_rating",
            issues,
            required=True,
        )
        if baseline is not None and not RATING_MIN <= baseline <= RATING_MAX:
            _add_issue(
                issues,
                file_name,
                row_number,
                goal_id,
                "baseline_rating",
                "rating_out_of_range",
                "error",
                "Baseline rating must be between -2 and +2.",
                "Show the baseline as missing; do not use it in calculations.",
            )
            baseline = None
        level_fields = {
            -2: "level_minus2",
            -1: "level_minus1",
            0: "level_0",
            1: "level_plus1",
            2: "level_plus2",
        }
        levels: Dict[int, str] = {}
        for level, field_name in level_fields.items():
            description = row.get(field_name, "")
            if not description:
                _add_issue(
                    issues,
                    file_name,
                    row_number,
                    goal_id,
                    field_name,
                    "missing_level_description",
                    "warning",
                    "GAS level description is blank.",
                    "Display the missing description and do not invent replacement text.",
                )
            levels[level] = description
        dataset.goals.append(
            Goal(
                goal_id=goal_id,
                coachee_id=coachee_id,
                goal_statement=row.get("goal_statement", ""),
                competency=row.get("competency", ""),
                levels=levels,
                baseline_rating=baseline,
            )
        )

    session_rows, source_count = _read_csv(data_dir, "sessions", issues)
    dataset.source_record_counts[CSV_FILES["sessions"]] = source_count
    session_ids: Set[str] = set()
    session_row_numbers: Dict[str, int] = {}
    for row_number, row in session_rows:
        file_name = CSV_FILES["sessions"]
        session_id = _required_value(
            row, "session_id", file_name, row_number, None, issues
        )
        goal_id = _required_value(
            row, "goal_id", file_name, row_number, session_id, issues
        )
        coachee_id = _required_value(
            row, "coachee_id", file_name, row_number, session_id, issues
        )
        if session_id is None or goal_id is None or coachee_id is None:
            continue
        if session_id in session_ids:
            _add_issue(
                issues,
                file_name,
                row_number,
                session_id,
                "session_id",
                "duplicate_record",
                "warning",
                "Session ID appears more than once.",
                "Keep the first record and exclude this duplicate row.",
            )
            continue
        session_ids.add(session_id)
        session_row_numbers[session_id] = row_number

        session_date = _parse_date(
            row.get("session_date", ""),
            file_name,
            row_number,
            session_id,
            "session_date",
            issues,
            allow_day_first=True,
        )
        rating = _parse_integer(
            row.get("gas_rating", ""),
            file_name,
            row_number,
            session_id,
            "gas_rating",
            issues,
            required=True,
        )
        if rating is not None and not RATING_MIN <= rating <= RATING_MAX:
            _add_issue(
                issues,
                file_name,
                row_number,
                session_id,
                "gas_rating",
                "rating_out_of_range",
                "error",
                "GAS rating must be between -2 and +2.",
                "Exclude this rating from GAS calculations, but retain other valid session data.",
            )
            rating = None

        commitments_made = _parse_integer(
            row.get("commitments_made", ""),
            file_name,
            row_number,
            session_id,
            "commitments_made",
            issues,
            required=True,
        )
        commitments_kept = _parse_integer(
            row.get("commitments_kept", ""),
            file_name,
            row_number,
            session_id,
            "commitments_kept",
            issues,
            required=True,
        )
        commitments_valid = (
            commitments_made is not None
            and commitments_kept is not None
            and commitments_made >= 0
            and 0 <= commitments_kept <= commitments_made
        )
        if (
            commitments_made is not None
            and commitments_kept is not None
            and commitments_made >= 0
            and commitments_kept > commitments_made
        ):
            _add_issue(
                issues,
                file_name,
                row_number,
                session_id,
                "commitments_kept",
                "kept_exceeds_made",
                "warning",
                "Commitments kept cannot exceed commitments made.",
                "Exclude this row from commitment-rate calculations; do not cap or rewrite its values.",
            )
        elif (
            commitments_made is not None
            and commitments_made < 0
        ) or (
            commitments_kept is not None
            and commitments_kept < 0
        ):
            _add_issue(
                issues,
                file_name,
                row_number,
                session_id,
                "commitments",
                "negative_commitment_count",
                "error",
                "Commitment counts cannot be negative.",
                "Exclude this row from commitment-rate calculations.",
            )

        sponsor_checkin = _parse_boolean(
            row.get("sponsor_checkin", ""),
            file_name,
            row_number,
            session_id,
            "sponsor_checkin",
            issues,
        )
        escalation_flag = _parse_boolean(
            row.get("escalation_flag", ""),
            file_name,
            row_number,
            session_id,
            "escalation_flag",
            issues,
        )
        dataset.sessions.append(
            Session(
                session_id=session_id,
                goal_id=goal_id,
                coachee_id=coachee_id,
                session_date=session_date,
                gas_rating=rating,
                commitments_made=commitments_made,
                commitments_kept=commitments_kept,
                commitments_valid=commitments_valid,
                sponsor_checkin=sponsor_checkin,
                private_note=row.get("private_note", ""),
                escalation_flag=escalation_flag,
            )
        )

    coach_by_id = {coach.coach_id: coach for coach in dataset.coaches}
    coachee_by_id = {coachee.coachee_id: coachee for coachee in dataset.coachees}
    goal_by_id = {goal.goal_id: goal for goal in dataset.goals}

    for session in dataset.sessions:
        row_number = session_row_numbers[session.session_id]
        goal = goal_by_id.get(session.goal_id)
        coachee = coachee_by_id.get(session.coachee_id)
        if goal is None:
            _add_issue(
                issues,
                CSV_FILES["sessions"],
                row_number,
                session.session_id,
                "goal_id",
                "orphan_goal",
                "error",
                "Session references a goal that does not exist.",
                "Exclude the session from pathway and cohort calculations.",
            )
            dataset.excluded_session_ids.add(session.session_id)
        elif goal.goal_id in dataset.excluded_goal_ids:
            dataset.excluded_session_ids.add(session.session_id)
        elif goal.coachee_id != session.coachee_id:
            _add_issue(
                issues,
                CSV_FILES["sessions"],
                row_number,
                session.session_id,
                "coachee_id",
                "goal_coachee_mismatch",
                "error",
                "Session coachee does not match the coachee assigned to its goal.",
                "Exclude the session from pathway and cohort calculations.",
            )
            dataset.excluded_session_ids.add(session.session_id)
        if coachee is None:
            _add_issue(
                issues,
                CSV_FILES["sessions"],
                row_number,
                session.session_id,
                "coachee_id",
                "orphan_coachee",
                "error",
                "Session references a coachee that does not exist.",
                "Exclude the session from pathway and cohort calculations.",
            )
            dataset.excluded_session_ids.add(session.session_id)
        if session.session_date is None:
            dataset.excluded_session_ids.add(session.session_id)
        elif session.session_date > reference_date:
            _add_issue(
                issues,
                CSV_FILES["sessions"],
                row_number,
                session.session_id,
                "session_date",
                "future_session",
                "warning",
                "Session date is after the configured reference date.",
                "Exclude the session from as-of calculations.",
            )
            dataset.excluded_session_ids.add(session.session_id)
        elif (
            coachee is not None
            and coachee.engagement_start is not None
            and session.session_date < coachee.engagement_start
        ):
            _add_issue(
                issues,
                CSV_FILES["sessions"],
                row_number,
                session.session_id,
                "session_date",
                "before_engagement",
                "warning",
                "Session is dated before the coachee's engagement start.",
                "Exclude it from engagement-progress calculations and keep it in the issue log.",
            )
            dataset.excluded_session_ids.add(session.session_id)
        elif (
            coachee is not None
            and coachee.engagement_end is not None
            and session.session_date > coachee.engagement_end
        ):
            _add_issue(
                issues,
                CSV_FILES["sessions"],
                row_number,
                session.session_id,
                "session_date",
                "after_engagement",
                "warning",
                "Session is dated after the coachee's engagement end.",
                "Exclude it from engagement-progress calculations and keep it in the issue log.",
            )
            dataset.excluded_session_ids.add(session.session_id)

    active_counts: Dict[str, int] = {}
    for coachee in dataset.coachees:
        if (
            coachee.coach_id in coach_by_id
            and _is_active(coachee, reference_date)
        ):
            active_counts[coachee.coach_id] = (
                active_counts.get(coachee.coach_id, 0) + 1
            )
    for coach in dataset.coaches:
        count = active_counts.get(coach.coach_id, 0)
        if (
            coach.max_active_coachees is not None
            and count > coach.max_active_coachees
        ):
            _add_issue(
                issues,
                CSV_FILES["coaches"],
                coach_row_numbers.get(coach.coach_id),
                coach.coach_id,
                "max_active_coachees",
                "caseload_exceeded",
                "warning",
                "Assigned active coachees exceed the coach's maximum caseload.",
                "Show the over-capacity flag in the coach and partner views.",
            )

    return dataset