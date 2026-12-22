# Coaching Pathway Tracker

An interactive coaching pathway demo for synthetic coachee data. The backend
uses the Python standard library; the demonstration interface uses Streamlit.

## Run the demo in three commands

From the project folder in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\streamlit.exe run ui.py
```

The page has Coachee, Coach, Sponsor, and Partner role views. The role switch
is a demonstration control, not authentication.

## Domain terms

- A **goal** is an individual coaching objective.
- A **session** is a recorded coaching interaction associated with a goal and
  coachee.
- A **commitment** is an action agreed during a session. This dataset has no
  commitment descriptions or separate commitment records; it represents
  commitments only as the session-level `commitments_made` and
  `commitments_kept` counts.
- A session is not a task. Do not assign task semantics to a session unless a
  future dataset explicitly defines that relationship.

## What is built

- CSV ingestion and row-level checks for malformed records and missing source
  files; source files are never modified.
- GAS pathway with five descriptions, baseline, latest valid rating, and trend.
- Equal-weight coachee GAS, cohort share, coach caseload flags, and partner
  splits by role type and nationalisation track.
- Coach-only pre-session brief with trends from the latest three valid ratings,
  explicit commitment-data status, attention flags, and privacy-filtered notes
  or escalation alert. The backend result is read-only.
- Coach dashboard organizes the brief into progress, goal detail, previous
  session, and attention sections, with a date-based GAS graph on a fixed
  -2-to-+2 scale and goal baseline markers.
- Data quality dashboard reports source, loaded, excluded, and normalized row
  counts, highlights error-severity findings, filters the issue log by
  severity/type, and downloads the filtered log.
- Backend role filtering: sponsors, coachees, and partners never receive
  private coach notes or escalation details.
- AI drafting disabled by default; prompt and approval-boundary validations
  are present for future use.

## Run the backend report

```powershell
.\.venv\Scripts\python.exe app.py --as-of 2026-12-10
```

This prints a JSON cohort summary and row-level data-quality report, including
source/loaded counts and validation issue counts. The default reference date is
`2026-12-10`.

To export the data issues from the same privacy-safe report:

```powershell
.\.venv\Scripts\python.exe app.py --issues-csv Data_Issues_Log.csv
```

## Run tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The source CSV files are read but never modified.

## What is left out and why

- No login or real HR integration: this is a local demonstration with a role
  switch, not a production access-control system.
- No live AI provider: drafting remains off until a provider and review process
  are explicitly configured; the current AI log documents development-time
  checks, not runtime AI calls.
- No calls, booking, payments, or persistent database: they are outside the
  brief's MVP scope.

## Backend modules

- `backend/ingestion.py` loads and validates the four CSV files.
- `backend/engine.py` calculates goal ratings, coachee GAS scores, cohort
  summaries, and coach attention flags.
- `backend/privacy.py` builds role-specific views and protects private notes.
- `backend/reporting.py` exports the data issue view to CSV.
- `backend/ai_service.py` keeps AI drafting disabled and validates GAS levels
  at generation, approval, and pathway-use boundaries. Approval metadata is
  neither authenticated nor persisted in an audit database.
- `backend/models.py` contains the data structures.
- `backend/config.py` contains the data folder and reference-date settings.
- `app.py` is a command-line entry point for checking the backend output.
- `ui.py` is the Streamlit demonstration interface.

## Calculation choices

- A coachee's GAS is the equal-weight mean of their latest valid rating for
  each eligible goal. Coachees without a calculable GAS are omitted from the
  percentage denominator.
- The commitment rate uses valid session commitment counts through the
  reference date. A row with invalid commitment counts is omitted entirely.
- Sessions before or after a coachee's engagement window are excluded from
  progress calculations and recorded in the data-quality issues.
- A stalled goal is one whose last three valid ratings are identical. A
  coachee is flagged if any eligible goal is stalled.
- The role switch is for demonstration only; it is not user authentication.
  Do not use this prototype with real HR or coaching data.
- AI drafting is disabled by default. Its prompt builder accepts a goal only
  (never session notes); all five GAS levels are revalidated when a draft is
  approved and when approved levels are retrieved for pathway use. The helper
  records a supplied approver name and timezone-aware timestamp in memory, but
  does not authenticate the approver or persist an audit record.

