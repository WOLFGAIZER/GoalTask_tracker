from datetime import date
from typing import Dict, Optional

from backend.config import REFERENCE_DATE
from backend.engine import coach_caseload, coachee_pathway, partner_summary
from backend.models import Dataset, Session


_WELLBEING_ALERT = "Refer under the wellbeing protocol"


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