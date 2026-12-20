from dataclasses import dataclass, replace
from datetime import datetime
from types import MappingProxyType
from typing import Callable, Dict, Mapping, Optional

from backend.config import AI_ENABLED
from backend.models import Goal


_GAS_LEVELS = {-2, -1, 0, 1, 2}
GasLevelProvider = Callable[[str], Mapping[int, str]]


def _validated_levels(levels: Mapping[int, str]) -> Dict[int, str]:
    if not isinstance(levels, Mapping):
        raise ValueError("GAS levels must be a mapping.")
    if any(type(level) is not int for level in levels):
        raise ValueError("GAS level keys must be integers.")
    if set(levels) != _GAS_LEVELS:
        raise ValueError("GAS levels must contain exactly -2, -1, 0, 1, and 2.")

    validated: Dict[int, str] = {}
    for level in sorted(_GAS_LEVELS):
        description = levels[level]
        if not isinstance(description, str) or not description.strip():
            raise ValueError("Every GAS level must be non-empty text.")
        validated[level] = description.strip()
    return validated


def _validate_goal_id(goal_id: object) -> None:
    if not isinstance(goal_id, str) or not goal_id.strip():
        raise ValueError("A non-empty goal ID is required.")


def _is_timezone_aware(value: object) -> bool:
    return (
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() is not None
    )


@dataclass(frozen=True)
class AIGasDraft:
    goal_id: str
    levels: Mapping[int, str]
    label: str = "Draft"
    approval_status: str = "Pending"
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        if not isinstance(self.levels, Mapping):
            raise TypeError("GAS levels must be a mapping.")
        object.__setattr__(
            self,
            "levels",
            MappingProxyType(dict(self.levels)),
        )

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
            or not isinstance(self.approved_by, str)
            or not self.approved_by.strip()
            or not _is_timezone_aware(self.approved_at)
        ):
            raise PermissionError(
                "AI-drafted GAS levels require human approval before use."
            )
        _validate_goal_id(self.goal_id)
        return _validated_levels(self.levels)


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
    return AIGasDraft(
        goal_id=goal.goal_id,
        levels=_validated_levels(generated_levels),
    )


def approve_gas_draft(
    draft: AIGasDraft,
    approved_by: str,
    approved_at: datetime,
) -> AIGasDraft:
    if not isinstance(draft, AIGasDraft):
        raise TypeError("Only an AIGasDraft can be approved.")
    _validate_goal_id(draft.goal_id)
    if draft.label != "Draft" or draft.approval_status != "Pending":
        raise ValueError("Only pending GAS drafts can be approved.")
    if draft.approved_by is not None or draft.approved_at is not None:
        raise ValueError("A pending draft cannot contain approval metadata.")
    levels = _validated_levels(draft.levels)
    if not isinstance(approved_by, str) or not approved_by.strip():
        raise ValueError("Approver name is required.")
    if not _is_timezone_aware(approved_at):
        raise ValueError("Approval timestamp must include a timezone.")
    return replace(
        draft,
        levels=levels,
        approval_status="Approved",
        approved_by=approved_by.strip(),
        approved_at=approved_at,
    )