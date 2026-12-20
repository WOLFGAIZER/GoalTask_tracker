from datetime import date
from typing import Dict, Optional

from backend.config import REFERENCE_DATE
from backend.engine import (
    coach_caseload,
    coachee_flags,
    coachee_pathway,
    eligible_sessions,
    partner_summary,
)
from backend.models import Dataset, Session


_WELLBEING_ALERT = "Refer under the wellbeing protocol"


def coach_pre_session_brief(
    dataset: Dataset,
    coach_id: str,
    coachee_id: str,
    reference_date: date = REFERENCE_DATE,
) -> Dict[str, object]:
    coachee = next(
        (item for item in dataset.coachees if item.coachee_id == coachee_id),
        None,
    )
    if coachee is None:
        raise KeyError("Unknown coachee ID: {}".format(coachee_id))
    if coachee.coach_id != coach_id:
        raise PermissionError("Coach is not assigned to this coachee.")

    pathway = coachee_pathway(dataset, coachee_id, reference_date)
    flags = coachee_flags(dataset, coachee_id, reference_date)
    goals = []
    for goal in pathway["goals"]:
        valid_history = [
            item
            for item in goal["rating_history"]
            if item["rating"] is not None
        ]
        latest = goal["latest_rating"]
        goals.append(
            {
                "goal_id": goal["goal_id"],
                "competency": goal["competency"],
                "goal_statement": goal["goal_statement"],
                "baseline_display": goal["baseline_display"],
                "latest_rating": (
                    latest["rating"] if latest is not None else None
                ),
                "recent_ratings": [
                    item["rating"] for item in valid_history[-3:]
                ],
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
        previous_session = {
            "session_date": detail["session_date"],
            "goal_id": detail["goal_id"],
            "gas_rating": detail["gas_rating"],
            "commitments_valid": latest_session.commitments_valid,
            "commitments_made": (
                latest_session.commitments_made
                if latest_session.commitments_valid
                else None
            ),
            "commitments_kept": (
                latest_session.commitments_kept
                if latest_session.commitments_valid
                else None
            ),
            "private_note": detail.get("private_note"),
            "escalation_alert": detail.get("escalation_alert"),
            "escalation_status": detail.get("escalation_status"),
        }

    return {
        "coachee": pathway["coachee"],
        "reference_date": pathway["reference_date"],
        "gas": pathway["gas"],
        "goals": goals,
        "previous_session": previous_session,
        "attention_flags": flags["flags"],
        "escalation_alert": flags["escalation_alert"],
    }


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

    coachee = next(
        (
            item
            for item in dataset.coachees
            if item.coachee_id == session.coachee_id
        ),
        None,
    )
    if coachee is None or coachee.coach_id != coach_id:
        raise PermissionError("Coach is not assigned to this coachee.")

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


def data_issues_view(dataset: Dataset) -> Dict[str, object]:
    return {
        "issue_count": len(dataset.issues),
        "issues": [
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
        ],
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