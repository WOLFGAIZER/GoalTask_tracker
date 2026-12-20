from datetime import date
from types import MappingProxyType
from typing import Dict, List, Mapping, Optional

from backend.config import REFERENCE_DATE
from backend.engine import (
    coach_caseload,
    coachee_flags,
    coachee_pathway,
    eligible_sessions,
    partner_summary,
)
from backend.models import Coachee, Dataset, Session


_WELLBEING_ALERT = "Refer under the wellbeing protocol"


def _rating_trend(ratings: List[int]) -> str:
    recent_ratings = ratings[-3:]
    if len(recent_ratings) < 3:
        return "Insufficient data"

    changes = [
        recent_ratings[index + 1] - recent_ratings[index]
        for index in range(2)
    ]
    if all(change >= 0 for change in changes) and any(
        change > 0 for change in changes
    ):
        return "Improving"
    if all(change <= 0 for change in changes) and any(
        change < 0 for change in changes
    ):
        return "Declining"
    if all(change == 0 for change in changes):
        return "Stable"
    return "Mixed"


def _commitment_field_status(
    dataset: Dataset,
    session: Session,
    field: str,
) -> str:
    value = getattr(session, field)
    issues = [
        issue
        for issue in dataset.issues
        if issue.record_id == session.session_id and issue.field == field
    ]
    if any(issue.code == "invalid_integer" for issue in issues):
        return "invalid"
    if value is None:
        return "missing"
    if value < 0:
        return "invalid"
    if field == "commitments_kept":
        if session.commitments_made is None:
            return "incomplete"
        if value > session.commitments_made:
            return "invalid"
    return "valid"


def _commitments_status(
    session: Session,
    made_status: str,
    kept_status: str,
) -> str:
    statuses = {made_status, kept_status}
    if session.commitments_valid and statuses == {"valid"}:
        return "valid"
    if "invalid" in statuses or statuses == {"valid"}:
        return "invalid"
    if "missing" in statuses:
        return "missing"
    return "incomplete"


def _freeze(value: object) -> object:
    if isinstance(value, Mapping):
        return MappingProxyType(
            {key: _freeze(item) for key, item in value.items()}
        )
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _read_only_result(value: Dict[str, object]) -> Mapping[str, object]:
    return MappingProxyType(
        {key: _freeze(item) for key, item in value.items()}
    )


def _require_assigned_coachee(
    dataset: Dataset,
    coach_id: str,
    coachee_id: str,
) -> Coachee:
    coachee = next(
        (item for item in dataset.coachees if item.coachee_id == coachee_id),
        None,
    )
    if coachee is None:
        raise KeyError("Unknown coachee ID: {}".format(coachee_id))
    if not any(coach.coach_id == coach_id for coach in dataset.coaches):
        raise KeyError("Unknown coach ID: {}".format(coach_id))
    if coachee.coach_id != coach_id:
        raise PermissionError("Coach is not assigned to this coachee.")
    return coachee


def coach_pre_session_brief(
    dataset: Dataset,
    coach_id: str,
    coachee_id: str,
    reference_date: date = REFERENCE_DATE,
) -> Mapping[str, object]:
    _require_assigned_coachee(dataset, coach_id, coachee_id)

    pathway = coachee_pathway(dataset, coachee_id, reference_date)
    flags = coachee_flags(dataset, coachee_id, reference_date)
    goals = []
    for goal in pathway["goals"]:
        valid_history = [
            item
            for item in goal["rating_history"]
            if item["rating"] is not None
        ]
        recent_ratings = [
            item["rating"] for item in valid_history[-3:]
        ]
        latest = goal["latest_rating"]
        goals.append(
            {
                "goal_id": goal["goal_id"],
                "competency": goal["competency"],
                "goal_statement": goal["goal_statement"],
                "baseline_rating": goal["baseline_rating"],
                "baseline_display": goal["baseline_display"],
                "latest_rating": (
                    latest["rating"] if latest is not None else None
                ),
                "rating_history": [
                    {
                        "date": item["date"],
                        "rating": item["rating"],
                    }
                    for item in valid_history
                ],
                "recent_ratings": recent_ratings,
                "trend": _rating_trend(
                    [item["rating"] for item in valid_history]
                ),
                "stalled": goal["goal_id"] in flags["stalled_goal_ids"],
            }
        )

    sessions = eligible_sessions(
        dataset,
        reference_date=reference_date,
        coachee_id=coachee_id,
    )
    previous_session = None
    if sessions:
        latest_session = sessions[-1]
        detail = coach_session_detail(
            dataset, coach_id, latest_session.session_id
        )
        made_status = _commitment_field_status(
            dataset, latest_session, "commitments_made"
        )
        kept_status = _commitment_field_status(
            dataset, latest_session, "commitments_kept"
        )
        previous_session = {
            "session_date": detail["session_date"],
            "goal_id": detail["goal_id"],
            "gas_rating": detail["gas_rating"],
            "commitments_valid": latest_session.commitments_valid,
            "commitments_status": _commitments_status(
                latest_session, made_status, kept_status
            ),
            "commitments_made": latest_session.commitments_made,
            "commitments_made_status": made_status,
            "commitments_kept": latest_session.commitments_kept,
            "commitments_kept_status": kept_status,
            "private_note": detail.get("private_note"),
            "escalation_alert": detail.get("escalation_alert"),
            "escalation_status": detail.get("escalation_status"),
        }

    return _read_only_result(
        {
            "coachee": pathway["coachee"],
            "reference_date": pathway["reference_date"],
            "gas": pathway["gas"],
            "goals": goals,
            "previous_session": previous_session,
            "attention_flags": flags["flags"],
            "escalation_alert": flags["escalation_alert"],
        }
    )


def sponsor_pathway(
    dataset: Dataset,
    coachee_id: str,
    reference_date: date = REFERENCE_DATE,
) -> Dict[str, object]:
    """Return agreed goal progress only; session notes are never included."""
    pathway = coachee_pathway(dataset, coachee_id, reference_date)
    return {
        "coachee": {
            "coachee_id": pathway["coachee"]["coachee_id"],
            "display_name": pathway["coachee"]["display_name"],
        },
        "reference_date": pathway["reference_date"],
        "gas": pathway["gas"],
        "goals": pathway["goals"],
    }


def coach_session_detail(
    dataset: Dataset,
    coach_id: str,
    session_id: str,
) -> Dict[str, object]:
    session: Optional[Session] = next(
        (
            item
            for item in dataset.sessions
            if item.session_id == session_id
        ),
        None,
    )
    if session is None:
        raise KeyError("Unknown session ID: {}".format(session_id))

    _require_assigned_coachee(dataset, coach_id, session.coachee_id)

    result: Dict[str, object] = {
        "session_id": session.session_id,
        "goal_id": session.goal_id,
        "coachee_id": session.coachee_id,
        "session_date": (
            session.session_date.isoformat()
            if session.session_date is not None
            else None
        ),
        "gas_rating": session.gas_rating,
        "commitments_made": session.commitments_made,
        "commitments_kept": session.commitments_kept,
        "sponsor_checkin": session.sponsor_checkin,
    }
    if session.escalation_flag is True:
        result["escalation_alert"] = _WELLBEING_ALERT
    elif session.escalation_flag is False:
        result["private_note"] = session.private_note
    else:
        result["escalation_status"] = "Unknown - review source flag"
    return result


def data_issues_view(
    dataset: Dataset,
    severity: Optional[str] = None,
    issue_type: Optional[str] = None,
) -> Dict[str, object]:
    loaded_records = (
        len(dataset.coaches)
        + len(dataset.coachees)
        + len(dataset.goals)
        + len(dataset.sessions)
    )
    total_source_records = (
        sum(dataset.source_record_counts.values())
        if dataset.source_record_counts
        else None
    )
    if (
        total_source_records is not None
        and total_source_records < loaded_records
    ):
        raise ValueError(
            "Loaded record count exceeds the recorded source row count."
        )

    normalized_rows = {
        (issue.file_name, issue.row_number)
        for issue in dataset.issues
        if issue.code
        in {
            "date_normalized",
            "inconsistent_boolean",
            "whitespace_normalized",
        }
        and issue.row_number is not None
    }
    issue_rows = [
        {
            "file": issue.file_name,
            "row": issue.row_number,
            "record_id": issue.record_id,
            "field": issue.field,
            "code": issue.code,
            "severity": issue.severity,
            "message": issue.message,
            "handling": issue.handling,
        }
        for issue in dataset.issues
        if (severity is None or issue.severity == severity)
        and (issue_type is None or issue.code == issue_type)
    ]
    return {
        "issue_count": len(issue_rows),
        "summary": {
            "total_source_records": total_source_records,
            "loaded_records": loaded_records,
            "excluded_source_records": (
                total_source_records - loaded_records
                if total_source_records is not None
                else None
            ),
            "normalized_records": len(normalized_rows),
            "error_issues": sum(
                issue.severity == "error" for issue in dataset.issues
            ),
        },
        "issues": issue_rows,
    }


def role_view(
    dataset: Dataset,
    role: str,
    actor_id: Optional[str] = None,
    coachee_id: Optional[str] = None,
    reference_date: date = REFERENCE_DATE,
) -> Dict[str, object]:
    normalized_role = role.strip().casefold()
    if normalized_role == "coachee":
        if not coachee_id:
            raise ValueError("coachee_id is required for the coachee view.")
        return coachee_pathway(dataset, coachee_id, reference_date)
    if normalized_role == "sponsor":
        if not coachee_id:
            raise ValueError("coachee_id is required for the sponsor view.")
        return sponsor_pathway(dataset, coachee_id, reference_date)
    if normalized_role == "coach":
        if not actor_id:
            raise ValueError("actor_id (coach ID) is required for the coach view.")
        return coach_caseload(dataset, actor_id, reference_date)
    if normalized_role == "partner":
        return partner_summary(dataset, reference_date)
    raise ValueError("Unsupported role: {}".format(role))