from datetime import date
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "Data"
REFERENCE_DATE = date(2026, 12, 10)
AI_ENABLED = False

RATING_MIN = -2
RATING_MAX = 2
NO_SESSION_DAYS = 28
LOW_COMMITMENT_RATE = 0.5

CSV_FILES = {
    "coaches": "coaches.csv",
    "coachees": "coachees.csv",
    "goals": "goals.csv",
    "sessions": "sessions.csv",
}