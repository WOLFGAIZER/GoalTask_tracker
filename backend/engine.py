from datetime import date
from typing import Dict, List, Optional, Tuple

from backend.config import (
    LOW_COMMITMENT_RATE,
    NO_SESSION_DAYS,
    REFERENCE_DATE,
)
from backend.models import Coachee, Dataset, Session


def _is_active(coachee: Coachee, reference_date: date) -> bool:
    started = (
        coachee.engagement_start is None
        or coachee.engagement_start <= reference_date
    )
    not_ended = (
        coachee.engagement_end is None
        or coachee.engagement_end >= reference_date
    )
    return started and not_ended


def eligible_sessions(
    dataset: Dataset,
    reference_date: date = REFERENCE_DATE,
    coachee_id: Optional[str] = None,
    goal_id: Optional[str] = None,
) -> List[Session]:
    """Return records safe for as-of calculations, not necessarily valid ratings."""
    coachees = {coachee.coachee_id: coachee for coachee in dataset.coachees}
    goals = {goal.goal_id: goal for goal in dataset.goals}
    result: List[Session] = []
    for session in dataset.sessions:
        if session.session_id in dataset.excluded_session_ids:
            continue
        if session.session_date is None or session.session_date > reference_date:
            continue
        if coachee_id is not None and session.coachee_id != coachee_id:
            continue
        if goal_id is not None and session.goal_id != goal_id:
            continue
        goal = goals.get(session.goal_id)
        coachee = coachees.get(session.coachee_id)
        if (
            goal is None
            or coachee is None
            or goal.goal_id in dataset.excluded_goal_ids
            or goal.coachee_id != session.coachee_id
        ):
            continue
        if (
            coachee.engagement_start is not None
            and session.session_date < coachee.engagement_start
        ):
            continue
        if (
            coachee.engagement_end is not None
            and session.session_date > coachee.engagement_end
        ):
            continue
        result.append(session)
    return sorted(
        result,
        key=lambda session: (
            session.session_date.isoformat()
            if session.session_date is not None
            else "",
            session.session_id,
        ),
    )


def goal_rating_history(
    dataset: Dataset,
    goal_id: str,
    reference_date: date = REFERENCE_DATE,
) -> List[Dict[str, object]]:
    return [
        {
            "session_id": session.session_id,
            "date": (
                session.session_date.isoformat()
                if session.session_date is not None
                else None
            ),
            "rating": session.gas_rating,
        }
        for session in eligible_sessions(
            dataset, reference_date=reference_date, goal_id=goal_id
        )
    ]


def latest_goal_rating(
    dataset: Dataset,
    goal_id: str,
    reference_date: date = REFERENCE_DATE,
) -> Optional[Dict[str, object]]:
    valid_ratings = [
        session
        for session in eligible_sessions(
            dataset, reference_date=reference_date, goal_id=goal_id
        )
        if session.gas_rating is not None
    ]
    if not valid_ratings:
        return None
    latest = valid_ratings[-1]
    return {
        "rating": latest.gas_rating,
        "date": (
            latest.session_date.isoformat()
            if latest.session_date is not None
            else None
        ),
        "session_id": latest.session_id,
    }


def coachee_gas(
    dataset: Dataset,
    coachee_id: str,
    reference_date: date = REFERENCE_DATE,
) -> Optional[float]:
    goals = [
        goal
        for goal in dataset.goals
        if goal.coachee_id == coachee_id
        and goal.goal_id not in dataset.excluded_goal_ids
    ]
    latest_ratings: List[int] = []
    for goal in goals:
        latest = latest_goal_rating(dataset, goal.goal_id, reference_date)
        if latest is not None and isinstance(latest["rating"], int):
            latest_ratings.append(latest["rating"])
    if not latest_ratings:
        return None
    return round(sum(latest_ratings) / len(latest_ratings), 2)


def coach_assignment_label(dataset: Dataset, coachee_id: str) -> str:
    coachee = next(
        (item for item in dataset.coachees if item.coachee_id == coachee_id),
        None,
    )
    if coachee is None:
        raise KeyError("Unknown coachee ID: {}".format(coachee_id))
    coach = next(
        (item for item in dataset.coaches if item.coach_id == coachee.coach_id),
        None,
    )
    return coach.coach_name if coach is not None else "Unassigned"


def partner_summary(
    dataset: Dataset,
    reference_date: date = REFERENCE_DATE,
) -> Dict[str, object]:
    scored_coachees: List[Tuple[Coachee, float]] = []
    for coachee in dataset.coachees:
        score = coachee_gas(dataset, coachee.coachee_id, reference_date)
        if score is not None:
            scored_coachees.append((coachee, score))
    count = len(scored_coachees)
    at_or_above_zero = sum(
        1 for _, score in scored_coachees if score >= 0
    )

    def split_by(attribute: str) -> Dict[str, Dict[str, object]]:
        groups: Dict[str, List[float]] = {}
        for coachee, score in scored_coachees:
            if attribute == "role_type":
                group_name = coachee.role_type or "Not specified"
            else:
                group_name = coachee.nationalisation_track or "Not specified"
                if group_name.casefold() == "none":
                    group_name = "No track"
            groups.setdefault(group_name, []).append(score)
        return {
            group_name: {
                "n": len(group_scores),
                "mean_gas": round(sum(group_scores) / len(group_scores), 2),
                "share_at_or_above_zero": round(
                    sum(1 for score in group_scores if score >= 0)
                    / len(group_scores),
                    4,
                ),
            }
            for group_name, group_scores in sorted(groups.items())
        }

    return {
        "reference_date": reference_date.isoformat(),
        "formula": (
            "Coachee GAS = mean of latest valid ratings for each eligible goal "
            "(equal weights); cohort share = coachees with GAS >= 0 divided by "
            "coachees with a calculable GAS."
        ),
        "coachees_with_gas": count,
        "coachees_at_or_above_zero": at_or_above_zero,
        "share_at_or_above_zero": (
            round(at_or_above_zero / count, 4) if count else None
        ),
        "cohort_splits": {
            "role_type": split_by("role_type"),
            "nationalisation_track": split_by("nationalisation_track"),
        },
        "coachee_scores": [
            {
                "coachee_id": coachee.coachee_id,
                "coach_assignment": coach_assignment_label(
                    dataset, coachee.coachee_id
                ),
                "gas": score,
            }
            for coachee, score in scored_coachees
        ],
    }


def _coach_is_over_capacity(
    dataset: Dataset,
    coach_id: str,
    reference_date: date,
) -> bool:
    coach = next(
        (item for item in dataset.coaches if item.coach_id == coach_id),
        None,
    )
    if coach is None or coach.max_active_coachees is None:
        return False
    active_count = sum(
        1
        for coachee in dataset.coachees
        if coachee.coach_id == coach_id and _is_active(coachee, reference_date)
    )
    return active_count > coach.max_active_coachees


def coachee_flags(
    dataset: Dataset,
    coachee_id: str,
    reference_date: date = REFERENCE_DATE,
) -> Dict[str, object]:
    sessions = eligible_sessions(
        dataset, reference_date=reference_date, coachee_id=coachee_id
    )
    last_session = sessions[-1] if sessions else None
    last_session_date = (
        last_session.session_date
        if last_session is not None
        else None
    )
    no_recent_session = (
        last_session_date is None
        or (reference_date - last_session_date).days > NO_SESSION_DAYS
    )

    stalled_goal_ids = []
    goals = [
        goal
        for goal in dataset.goals
        if goal.coachee_id == coachee_id
        and goal.goal_id not in dataset.excluded_goal_ids
    ]
    for goal in goals:
        ratings = [
            session.gas_rating
            for session in eligible_sessions(
                dataset,
                reference_date=reference_date,
                goal_id=goal.goal_id,
            )
            if session.gas_rating is not None
        ]
        if len(ratings) >= 3 and ratings[-1] == ratings[-2] == ratings[-3]:
            stalled_goal_ids.append(goal.goal_id)

    commitment_sessions = [
        session
        for session in sessions
        if session.commitments_valid
        and session.commitments_made is not None
        and session.commitments_kept is not None
    ]
    commitments_made = sum(
        session.commitments_made
        for session in commitment_sessions
        if session.commitments_made is not None
    )
    commitments_kept = sum(
        session.commitments_kept
        for session in commitment_sessions
        if session.commitments_kept is not None
    )
    commitment_rate = (
        commitments_kept / commitments_made if commitments_made else None
    )

    escalation_present = any(
        session.escalation_flag is True for session in sessions
    )
    coachee = next(
        (item for item in dataset.coachees if item.coachee_id == coachee_id),
        None,
    )
    over_capacity = (
        _coach_is_over_capacity(dataset, coachee.coach_id, reference_date)
        if coachee is not None and coachee.coach_id
        else False
    )
    flags = {
        "no_session_in_28_days": no_recent_session,
        "no_rating_change_over_last_3_ratings": bool(stalled_goal_ids),
        "commitments_kept_below_50_percent": (
            commitment_rate is not None
            and commitment_rate < LOW_COMMITMENT_RATE
        ),
        "escalation_flag_set": escalation_present,
        "coach_above_maximum_caseload": over_capacity,
    }
    return {
        "coachee_id": coachee_id,
        "flags": flags,
        "last_session_date": (
            last_session_date.isoformat()
            if last_session_date is not None
            else None
        ),
        "stalled_goal_ids": stalled_goal_ids,
        "commitments_made": commitments_made,
        "commitments_kept": commitments_kept,
        "commitment_rate": (
            round(commitment_rate, 4) if commitment_rate is not None else None
        ),
        "escalation_alert": (
            "Refer under the wellbeing protocol"
            if escalation_present
            else None
        ),
    }


def coach_caseload(
    dataset: Dataset,
    coach_id: str,
    reference_date: date = REFERENCE_DATE,
) -> Dict[str, object]:
    coach = next(
        (item for item in dataset.coaches if item.coach_id == coach_id),
        None,
    )
    if coach is None:
        raise KeyError("Unknown coach ID: {}".format(coach_id))
    coachees = [
        coachee
        for coachee in dataset.coachees
        if coachee.coach_id == coach_id and _is_active(coachee, reference_date)
    ]
    return {
        "coach": {
            "coach_id": coach.coach_id,
            "coach_name": coach.coach_name,
            "active_coachee_count": len(coachees),
            "maximum_active_coachees": coach.max_active_coachees,
            "over_maximum_caseload": _coach_is_over_capacity(
                dataset, coach_id, reference_date
            ),
        },
        "coachees": [
            {
                "coachee_id": coachee.coachee_id,
                "display_name": coachee.display_name,
                "gas": coachee_gas(
                    dataset, coachee.coachee_id, reference_date
                ),
                **coachee_flags(dataset, coachee.coachee_id, reference_date),
            }
            for coachee in coachees
        ],
    }


def coachee_pathway(
    dataset: Dataset,
    coachee_id: str,
    reference_date: date = REFERENCE_DATE,
) -> Dict[str, object]:
    coachee = next(
        (item for item in dataset.coachees if item.coachee_id == coachee_id),
        None,
    )
    if coachee is None:
        raise KeyError("Unknown coachee ID: {}".format(coachee_id))
    goals = []
    for goal in dataset.goals:
        if (
            goal.coachee_id != coachee_id
            or goal.goal_id in dataset.excluded_goal_ids
        ):
            continue
        latest = latest_goal_rating(dataset, goal.goal_id, reference_date)
        goals.append(
            {
                "goal_id": goal.goal_id,
                "goal_statement": goal.goal_statement,
                "competency": goal.competency,
                "levels": dict(goal.levels),
                "baseline_rating": goal.baseline_rating,
                "baseline_display": (
                    str(goal.baseline_rating)
                    if goal.baseline_rating is not None
                    else "Baseline missing"
                ),
                "latest_rating": latest,
                "rating_history": goal_rating_history(
                    dataset, goal.goal_id, reference_date
                ),
            }
        )
    return {
        "coachee": {
            "coachee_id": coachee.coachee_id,
            "display_name": coachee.display_name,
            "function": coachee.function,
            "role_type": coachee.role_type,
            "nationalisation_track": coachee.nationalisation_track,
            "coach_assignment": coach_assignment_label(
                dataset, coachee_id
            ),
        },
        "reference_date": reference_date.isoformat(),
        "gas": coachee_gas(dataset, coachee_id, reference_date),
        "goals": goals,
    }