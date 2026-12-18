from dataclasses import dataclass, replace
from datetime import datetime
from typing import Callable, Dict, Mapping, Optional

from backend.config import AI_ENABLED
from backend.models import Goal


_GAS_LEVELS = {-2, -1, 0, 1, 2}
GasLevelProvider = Callable[[str], Mapping[int, str]]


@dataclass(frozen=True)
class AIGasDraft:
    goal_id: str
    levels: Dict[int, str]
    label: str = "Draft"
    approval_status: str = "Pending"
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None

    def draft_view(self) -> Dict[str, object]:
        return {
            "goal_id": self.goal_id,
            "label": self.label,
            "approval_status": self.approval_status,
            "levels": dict(self.levels),
            "approved_by": self.approved_by,
            "approved_at": (
                self.approved_at.isoformat()
                if self.approved_at is not None
                else None
            ),
        }

    def approved_levels_for_pathway(self) -> Dict[int, str]:
        if (
            self.label != "Draft"
            or self.approval_status != "Approved"
            or not self.approved_by
            or self.approved_at is None
        ):
            raise PermissionError(
                "AI-drafted GAS levels require human approval before use."
            )
        return dict(self.levels)


def build_gas_draft_prompt(goal: Goal) -> str:
    """Build a prompt from goal data only; session data is never accepted."""
    descriptions = "\n".join(
        "{}: {}".format(level, goal.levels[level])
        for level in sorted(_GAS_LEVELS)
    )
    return (
        "Draft five measurable Goal Attainment Scaling descriptions from -2 "
        "to +2 for the goal below. Keep the existing outcome measurable and "
        "return only a mapping of integer levels to descriptions.\n"
        "Goal: {}\nExisting level descriptions:\n{}".format(
            goal.goal_statement,
            descriptions,
        )
    )


def generate_gas_draft(
    goal: Goal,
    provider: Optional[GasLevelProvider] = None,
) -> AIGasDraft:
    if not AI_ENABLED:
        raise RuntimeError("AI drafting is disabled in backend.config.")
    if provider is None:
        raise ValueError("An AI provider must be supplied when AI is enabled.")

    generated_levels = provider(build_gas_draft_prompt(goal))
    if set(generated_levels) != _GAS_LEVELS:
        raise ValueError("AI output must contain exactly the five GAS levels.")
    levels: Dict[int, str] = {}
    for level in sorted(_GAS_LEVELS):
        description = generated_levels[level]
        if not isinstance(description, str) or not description.strip():
            raise ValueError("Every generated GAS level must be non-empty text.")
        levels[level] = description.strip()
    return AIGasDraft(goal_id=goal.goal_id, levels=levels)


def approve_gas_draft(
    draft: AIGasDraft,
    approved_by: str,
    approved_at: datetime,
) -> AIGasDraft:
    if not approved_by.strip():
        raise ValueError("Approver name is required.")
    if approved_at.tzinfo is None or approved_at.utcoffset() is None:
        raise ValueError("Approval timestamp must include a timezone.")
    return replace(
        draft,
        approval_status="Approved",
        approved_by=approved_by.strip(),
        approved_at=approved_at,
    )