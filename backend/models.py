from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Set


@dataclass(frozen=True)
class DataIssue:
    file_name: str
    row_number: Optional[int]
    record_id: Optional[str]
    field: Optional[str]
    code: str
    severity: str
    message: str
    handling: str


@dataclass(frozen=True)
class Coach:
    coach_id: str
    coach_name: str
    languages: List[str]
    max_active_coachees: Optional[int]


@dataclass(frozen=True)
class Coachee:
    coachee_id: str
    display_name: str
    bank: str
    sub_sector: str
    location: str
    function: str
    role_type: str
    nationalisation_track: str
    coach_id: str
    sponsor_role: str
    engagement_start: Optional[date]
    engagement_end: Optional[date]


@dataclass(frozen=True)
class Goal:
    """An individual coaching objective for a coachee."""

    goal_id: str
    coachee_id: str
    goal_statement: str
    competency: str
    levels: Dict[int, str]
    baseline_rating: Optional[int]


@dataclass(frozen=True)
class Session:
    """A recorded coaching interaction associated with a goal and coachee.

    commitments_made and commitments_kept are session-level aggregate counts.
    The supplied dataset has no text or separate records for each commitment
    action; it does not define commitments as tasks or sessions as tasks.
    """

    session_id: str
    goal_id: str
    coachee_id: str
    session_date: Optional[date]
    gas_rating: Optional[int]
    commitments_made: Optional[int]
    commitments_kept: Optional[int]
    commitments_valid: bool
    sponsor_checkin: Optional[bool]
    private_note: str
    escalation_flag: Optional[bool]


@dataclass
class Dataset:
    coaches: List[Coach] = field(default_factory=list)
    coachees: List[Coachee] = field(default_factory=list)
    goals: List[Goal] = field(default_factory=list)
    sessions: List[Session] = field(default_factory=list)
    issues: List[DataIssue] = field(default_factory=list)
    source_record_counts: Dict[str, int] = field(default_factory=dict)
    excluded_goal_ids: Set[str] = field(default_factory=set)
    excluded_session_ids: Set[str] = field(default_factory=set)