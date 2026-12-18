# Coaching Pathway Tracker backend

This backend uses only the Python standard library; no package installation is
required.

## Run the data report

From the project folder:

```powershell
python app.py
```

The command prints a JSON cohort summary and a row-level data-quality report.
The default reference date is `2026-12-10`. To choose another date:

```powershell
python app.py --as-of 2026-12-10
```

To run the tests:

```powershell
python -m unittest discover -s tests -v
```

The source CSV files are read but never modified.

## Backend modules

- `backend/ingestion.py` loads and validates the four CSV files.
- `backend/engine.py` calculates goal ratings, coachee GAS scores, cohort
  summaries, and coach attention flags.
- `backend/privacy.py` builds role-specific views and protects private notes.
- `backend/ai_service.py` keeps AI drafting disabled and defines a safe prompt
  and human-approval boundary for future use.
- `backend/models.py` contains the data structures.
- `backend/config.py` contains the data folder and reference-date settings.
- `app.py` is a command-line entry point for checking the backend output.

## Calculation choices

- A coachee's GAS is the equal-weight mean of their latest valid rating for
  each eligible goal. Coachees without a calculable GAS are omitted from the
  percentage denominator.
- The commitment rate uses valid session commitment counts through the
  reference date. A row with invalid commitment counts is omitted entirely.
- A stalled goal is one whose last three valid ratings are identical. A
  coachee is flagged if any eligible goal is stalled.
- The role switch is for demonstration only; it is not user authentication.
  Do not use this prototype with real HR or coaching data.
- AI drafting is disabled by default. If enabled later, its prompt builder
  accepts a goal only (never session notes), outputs are labelled `Draft`, and
  pathway use requires an approver and timezone-aware approval timestamp.

