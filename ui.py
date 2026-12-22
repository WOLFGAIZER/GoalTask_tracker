from html import escape
from typing import Dict

import altair as alt
import streamlit as st

from backend.config import AI_ENABLED, REFERENCE_DATE
from backend.engine import eligible_sessions
from backend.ingestion import load_dataset
from backend.privacy import (
    coach_pre_session_brief,
    coach_session_detail,
    data_issues_view,
    role_view,
)
from backend.reporting import data_issues_csv_bytes


def _apply_visual_theme() -> None:
    st.markdown(
        """
        <style>
        :root {
            color-scheme: light;
            --ink: #17333b;
            --muted: #647a7d;
            --teal: #167c74;
            --line: #dce8e4;
            --surface: #ffffff;
        }
        [data-testid="stAppViewContainer"] {
            background: #f5f8f6;
            color: var(--ink);
        }
        [data-testid="stHeader"] {
            background: rgba(245, 248, 246, 0.88);
        }
        [data-testid="stSidebar"] {
            background: #edf4f1;
            border-right: 1px solid var(--line);
        }
        [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
            color: var(--muted);
        }
        .block-container {
            max-width: 1440px;
            padding-top: 2rem;
            padding-bottom: 4rem;
        }
        h1, h2, h3 {
            color: var(--ink);
            letter-spacing: -0.025em;
        }
        [data-testid="stMetric"] {
            background: var(--surface);
            border: 1px solid var(--line);
            border-radius: 14px;
            padding: 0.9rem 1rem 0.65rem;
            box-shadow: 0 5px 18px rgba(23, 51, 59, 0.045);
        }
        [data-testid="stMetricLabel"] p {
            color: var(--muted);
            font-weight: 600;
        }
        [data-testid="stVerticalBlockBorderWrapper"] {
            border-color: var(--line);
            border-radius: 16px;
        }
        [data-testid="stDataFrame"] {
            border: 1px solid var(--line);
            border-radius: 12px;
            overflow: hidden;
        }
        .tracker-hero {
            position: relative;
            overflow: hidden;
            margin: 0.25rem 0 2rem;
            padding: 1.65rem 1.8rem;
            border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 20px;
            color: #f5fbf8;
            background:
                radial-gradient(circle at 88% 12%, rgba(119, 207, 177, 0.2), transparent 25%),
                linear-gradient(118deg, #173b43 0%, #1b625f 68%, #258177 100%);
            box-shadow: 0 14px 35px rgba(23, 59, 67, 0.13);
        }
        .tracker-hero:after {
            position: absolute;
            right: -54px;
            bottom: -125px;
            width: 270px;
            height: 270px;
            border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 50%;
            content: "";
            box-shadow: 0 0 0 28px rgba(255, 255, 255, 0.035),
                        0 0 0 58px rgba(255, 255, 255, 0.025);
        }
        .hero-eyebrow {
            display: flex;
            align-items: center;
            gap: 0.55rem;
            margin-bottom: 0.85rem;
            color: #c9e6dc;
            font-size: 0.72rem;
            font-weight: 750;
            letter-spacing: 0.12em;
            text-transform: uppercase;
        }
        .hero-spark {
            color: #f3c879;
            font-size: 1rem;
        }
        .hero-pill {
            margin-left: 0.35rem;
            padding: 0.24rem 0.58rem;
            border: 1px solid rgba(220, 245, 235, 0.28);
            border-radius: 999px;
            color: #e4f3ec;
            font-size: 0.62rem;
            letter-spacing: 0.08em;
        }
        .hero-row {
            position: relative;
            z-index: 1;
            display: flex;
            align-items: flex-end;
            justify-content: space-between;
            gap: 1.5rem;
        }
        .tracker-hero h1 {
            margin: 0;
            color: #ffffff;
            font-size: clamp(1.7rem, 3vw, 2.45rem);
            font-weight: 750;
            letter-spacing: -0.045em;
        }
        .tracker-hero p {
            margin: 0.55rem 0 0;
            color: #d4e7e1;
            font-size: 0.98rem;
        }
        .hero-date {
            min-width: 148px;
            padding: 0.7rem 0.9rem;
            border: 1px solid rgba(232, 248, 240, 0.2);
            border-radius: 12px;
            background: rgba(9, 43, 47, 0.2);
        }
        .hero-date span, .hero-date strong {
            display: block;
        }
        .hero-date span {
            margin-bottom: 0.25rem;
            color: #c4dfd6;
            font-size: 0.65rem;
            font-weight: 700;
            letter-spacing: 0.1em;
        }
        .hero-date strong {
            color: #ffffff;
            font-size: 0.95rem;
        }
        .coach-assignment {
            display: inline-flex;
            align-items: center;
            gap: 0.7rem;
            margin: 0.15rem 0 1rem;
            padding: 0.55rem 0.8rem;
            border: 1px solid #cce4dc;
            border-radius: 12px;
            background: #edf7f3;
        }
        .coach-assignment-label {
            color: #577873;
            font-size: 0.68rem;
            font-weight: 750;
            letter-spacing: 0.08em;
            text-transform: uppercase;
        }
        .coach-assignment-name {
            color: #146b63;
            font-size: 0.95rem;
            font-weight: 750;
        }
        @media (max-width: 640px) {
            .tracker-hero {
                padding: 1.25rem;
            }
            .hero-row {
                align-items: flex-start;
                flex-direction: column;
                gap: 1rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_pathway(view: Dict[str, object]) -> None:
    coachee = view["coachee"]
    st.markdown("## Coaching pathway")
    gas = view["gas"]
    goals = view["goals"]
    with st.container(border=True):
        st.subheader(
            "{} · {}".format(
                coachee["display_name"],
                coachee["coachee_id"],
            )
        )
        coach_assignment = escape(
            str(coachee.get("coach_assignment") or "Unassigned")
        )
        st.markdown(
            """
            <div class="coach-assignment">
                <span class="coach-assignment-label">Assigned coach</span>
                <strong class="coach-assignment-name">{}</strong>
            </div>
            """.format(coach_assignment),
            unsafe_allow_html=True,
        )
        score_metric, goals_metric = st.columns(2)
        score_metric.metric(
            "Goal Attainment Score",
            "{:+.2f}".format(gas) if gas is not None else "N/A",
        )
        goals_metric.metric("Eligible goals", len(goals))

    st.markdown("### 1 · GAS progression")
    st.caption(
        "Each line follows valid ratings over time; dashed lines show "
        "baseline. The scale remains fixed from -2 to +2."
    )
    _render_gas_progression(goals)

    st.markdown("### 2 · Goal-level breakdown")
    st.dataframe(
        [
            {
                "Goal": goal["goal_id"],
                "Competency": goal["competency"],
                "Baseline": goal["baseline_display"],
                "Latest valid rating": (
                    "{:+d}".format(goal["latest_rating"]["rating"])
                    if goal["latest_rating"] is not None
                    else "No valid rating"
                ),
                "Latest rating date": (
                    goal["latest_rating"]["date"]
                    if goal["latest_rating"] is not None
                    else "N/A"
                ),
            }
            for goal in goals
        ],
        width="stretch",
        hide_index=True,
    )

    for goal in goals:
        with st.expander(
            "{} · {}".format(goal["goal_id"], goal["competency"])
        ):
            st.write(goal["goal_statement"])
            st.write("Baseline: {}".format(goal["baseline_display"]))
            latest = goal["latest_rating"]
            if latest is None:
                st.write("Latest rating: No valid rating")
            else:
                st.write(
                    "Latest rating: {} ({})".format(
                        latest["rating"],
                        latest["date"],
                    )
                )

            level_rows = [
                {"GAS level": level, "Description": description}
                for level, description in sorted(goal["levels"].items())
            ]
            st.dataframe(
                level_rows,
                width="stretch",
                hide_index=True,
            )

            if goal["rating_history"]:
                st.dataframe(
                    [
                        {
                            "Date": item["date"],
                            "Rating": (
                                item["rating"]
                                if item["rating"] is not None
                                else "Missing/invalid"
                            ),
                        }
                        for item in goal["rating_history"]
                    ],
                    width="stretch",
                    hide_index=True,
                )


def _render_partner(view: Dict[str, object]) -> None:
    columns = st.columns(3)
    columns[0].metric("Coachees with GAS", view["coachees_with_gas"])
    columns[1].metric(
        "Coachees at or above 0",
        view["coachees_at_or_above_zero"],
    )
    share = view["share_at_or_above_zero"]
    columns[2].metric(
        "Share at or above 0",
        "{:.0%}".format(share) if share is not None else "N/A",
    )
    st.info(view["formula"])

    splits = view["cohort_splits"]
    left, right = st.columns(2)
    with left:
        st.markdown("#### By role type")
        st.dataframe(
            [
                {"Group": group, **values}
                for group, values in splits["role_type"].items()
            ],
            width="stretch",
            hide_index=True,
        )
    with right:
        st.markdown("#### By nationalisation track")
        st.dataframe(
            [
                {"Group": group, **values}
                for group, values in splits["nationalisation_track"].items()
            ],
            width="stretch",
            hide_index=True,
        )
    st.markdown("#### Coachee outcomes")
    st.dataframe(
        view["coachee_scores"],
        width="stretch",
        hide_index=True,
    )


def _format_commitment_count(value, status: str) -> str:
    if status == "missing":
        return "Missing"
    if status == "invalid":
        return (
            "Invalid ({})".format(value)
            if value is not None
            else "Invalid"
        )
    if status == "incomplete":
        return (
            "Recorded ({}) - unable to verify".format(value)
            if value is not None
            else "Incomplete"
        )
    return str(value) if value is not None else "Missing"


def _render_gas_progression(goals) -> None:
    goal_order = [
        "{} · {}".format(goal["goal_id"], goal["competency"])
        for goal in goals
    ]
    rating_points = [
        {
            "date": point["date"],
            "rating": point["rating"],
            "goal": "{} · {}".format(
                goal["goal_id"],
                goal["competency"],
            ),
        }
        for goal in goals
        for point in goal["rating_history"]
        if point["rating"] is not None
    ]
    baseline_points = [
        {
            "goal": "{} · {}".format(
                goal["goal_id"],
                goal["competency"],
            ),
            "baseline": goal["baseline_rating"],
        }
        for goal in goals
        if goal["baseline_rating"] is not None
    ]
    if not rating_points:
        st.info("No valid rating history is available to chart.")
        return

    palette = ["#287C78", "#5368C5", "#C27A36", "#895DA8", "#C35D75"]
    colors = [
        palette[index % len(palette)]
        for index in range(len(goal_order))
    ]
    rating_scale = alt.Scale(domain=[-2, 2], nice=False)
    goal_scale = alt.Scale(domain=goal_order, range=colors)
    ratings = (
        alt.Chart(alt.Data(values=rating_points))
        .mark_line(point=True, strokeWidth=3)
        .encode(
            x=alt.X(
                "date:T",
                title="Session date",
                axis=alt.Axis(
                    format="%b %d",
                    tickCount=8,
                    labelAngle=-35,
                ),
            ),
            y=alt.Y(
                "rating:Q",
                title="GAS rating",
                scale=rating_scale,
                axis=alt.Axis(values=[-2, -1, 0, 1, 2], format="+.0f"),
            ),
            color=alt.Color(
                "goal:N",
                title="Goal · competency",
                scale=goal_scale,
                legend=alt.Legend(
                    orient="bottom",
                    direction="horizontal",
                    columns=2,
                ),
            ),
            tooltip=[
                alt.Tooltip("goal:N", title="Goal"),
                alt.Tooltip("date:T", title="Session", format="%d %b %Y"),
                alt.Tooltip("rating:Q", title="Rating", format="+.0f"),
            ],
        )
    )
    chart = ratings
    if baseline_points:
        baselines = (
            alt.Chart(alt.Data(values=baseline_points))
            .mark_rule(
                color="#98A5B3",
                strokeDash=[5, 4],
                opacity=0.8,
            )
            .encode(
                y=alt.Y("baseline:Q", scale=rating_scale),
                tooltip=[
                    alt.Tooltip("goal:N", title="Goal"),
                    alt.Tooltip("baseline:Q", title="Baseline", format="+.0f"),
                ],
            )
        )
        chart = alt.layer(baselines, ratings).resolve_scale(y="shared")

    st.altair_chart(
        chart.properties(height=300),
        width="stretch",
    )
    st.caption(
        "Solid colored lines are each goal's valid ratings; dashed grey "
        "lines show baselines."
    )


def _render_pre_session_brief(dataset, coach_id: str, coachees) -> None:
    st.markdown("## Pre-session brief")
    if not coachees:
        st.info("No active coachees are available for a pre-session brief.")
        return

    st.caption(
        "A read-only summary of eligible progress, the previous session, "
        "and existing attention flags."
    )
    coachee_names = {
        item["coachee_id"]: item["display_name"] for item in coachees
    }
    coachee_id = st.selectbox(
        "Prepare for coachee",
        options=list(coachee_names),
        format_func=lambda value: "{} ({})".format(
            coachee_names[value], value
        ),
    )
    brief = coach_pre_session_brief(
        dataset, coach_id, coachee_id, REFERENCE_DATE
    )
    coachee = brief["coachee"]
    previous_session = brief["previous_session"]
    gas_value = brief["gas"]
    gas_display = (
        "{:+.2f}".format(gas_value)
        if isinstance(gas_value, (int, float))
        else "N/A"
    )

    with st.container(border=True):
        st.subheader(
            "{} · {}".format(
                coachee["display_name"],
                coachee["coachee_id"],
            )
        )
        st.caption("Reference date: {}".format(brief["reference_date"]))
        gas_metric, goal_metric, session_metric = st.columns(3)
        gas_metric.metric("Current GAS", gas_display)
        goal_metric.metric("Eligible goals", len(brief["goals"]))
        session_metric.metric(
            "Previous eligible session",
            (
                previous_session["session_date"]
                if previous_session is not None
                else "None"
            ),
        )

    st.markdown("### 1 · Progress overview")
    st.caption(
        "Ratings use the five-level GAS scale. Dashed lines mark each goal's "
        "baseline."
    )
    _render_gas_progression(brief["goals"])

    st.markdown("### 2 · Goal-level breakdown")
    st.dataframe(
        [
            {
                "Goal": goal["goal_id"],
                "Competency": goal["competency"],
                "Baseline": goal["baseline_display"],
                "Latest valid rating": (
                    "{:+d}".format(goal["latest_rating"])
                    if goal["latest_rating"] is not None
                    else "No valid rating"
                ),
                "Recent valid ratings": " → ".join(
                    "{:+d}".format(rating)
                    for rating in goal["recent_ratings"]
                )
                or "None",
                "Trend": goal["trend"],
                "Stalled": "Yes" if goal["stalled"] else "No",
            }
            for goal in brief["goals"]
        ],
        width="stretch",
        hide_index=True,
    )
    for goal in brief["goals"]:
        with st.expander(
            "{} · {}".format(goal["goal_id"], goal["competency"])
        ):
            st.write(goal["goal_statement"])
            st.caption(
                "Recent valid ratings: {}".format(
                    " → ".join(
                        "{:+d}".format(rating)
                        for rating in goal["recent_ratings"]
                    )
                    or "None"
                )
            )

    st.markdown("### 3 · Previous session")
    with st.container(border=True):
        if previous_session is None:
            st.info("No eligible prior session is available.")
        else:
            session_date, session_goal, session_rating = st.columns(3)
            session_date.metric(
                "Date",
                previous_session["session_date"] or "Unknown",
            )
            session_goal.metric("Goal", previous_session["goal_id"])
            session_rating.metric(
                "GAS rating",
                (
                    "{:+d}".format(previous_session["gas_rating"])
                    if previous_session["gas_rating"] is not None
                    else "Missing/invalid"
                ),
            )

            made = previous_session["commitments_made"]
            kept = previous_session["commitments_kept"]
            made_status = previous_session["commitments_made_status"]
            kept_status = previous_session["commitments_kept_status"]
            made_display = _format_commitment_count(made, made_status)
            kept_display = _format_commitment_count(kept, kept_status)
            made_metric, kept_metric, rate_metric = st.columns(3)
            made_metric.metric("Commitments made", made_display)
            kept_metric.metric("Commitments kept", kept_display)
            if previous_session["commitments_status"] == "valid" and made:
                rate_metric.metric(
                    "Follow-through",
                    "{:.0%}".format(kept / made),
                )
            else:
                rate_metric.metric(
                    "Follow-through",
                    (
                        "N/A (zero made)"
                        if previous_session["commitments_status"] == "valid"
                        else previous_session["commitments_status"].title()
                    ),
                )

            if previous_session["private_note"] is not None:
                st.markdown("**Coach-only note**")
                st.caption("Visible only when escalation is explicitly false.")
                st.info(previous_session["private_note"])
            if previous_session["escalation_alert"]:
                st.warning(previous_session["escalation_alert"])
            elif previous_session["escalation_status"]:
                st.info(previous_session["escalation_status"])

    st.markdown("### 4 · Coach attention")
    attention_labels = {
        "no_session_in_28_days": "No recent session",
        "no_rating_change_over_last_3_ratings": "Stalled goal",
        "commitments_kept_below_50_percent": "Low follow-through",
        "escalation_flag_set": "Escalation",
        "coach_above_maximum_caseload": "Coach above maximum caseload",
    }
    flag_items = list(brief["attention_flags"].items())
    flag_columns = st.columns(3)
    for index, (label, enabled) in enumerate(flag_items):
        with flag_columns[index % len(flag_columns)]:
            with st.container(border=True):
                st.caption(
                    attention_labels.get(label, label.replace("_", " "))
                )
                if enabled:
                    st.warning("Flagged")
                else:
                    st.success("No flag")

    if brief["escalation_alert"] and (
        previous_session is None
        or not previous_session["escalation_alert"]
    ):
        st.warning(brief["escalation_alert"])

    st.caption(
        "Flags summarize existing recorded facts; they are not predictions "
        "or automated recommendations."
    )


def _render_coach(dataset, coach_id: str) -> None:
    view = role_view(
        dataset,
        "coach",
        actor_id=coach_id,
        reference_date=REFERENCE_DATE,
    )
    coach = view["coach"]
    st.markdown("## Coach dashboard")
    st.caption("{}".format(coach["coach_name"]))
    with st.container(border=True):
        active_metric, capacity_metric = st.columns(2)
        active_metric.metric(
            "Active coachees",
            coach["active_coachee_count"],
        )
        capacity_metric.metric(
            "Caseload limit",
            (
                coach["maximum_active_coachees"]
                if coach["maximum_active_coachees"] is not None
                else "Not set"
            ),
        )
    if coach["over_maximum_caseload"]:
        st.warning("Coach is above the maximum caseload.")

    _render_pre_session_brief(dataset, coach_id, view["coachees"])

    caseload_rows = []
    for item in view["coachees"]:
        active_flags = [
            label.replace("_", " ")
            for label, enabled in item["flags"].items()
            if enabled
        ]
        caseload_rows.append(
            {
                "Coachee": item["display_name"],
                "GAS": item["gas"] if item["gas"] is not None else "N/A",
                "Last session": item["last_session_date"] or "None",
                "Flags": ", ".join(active_flags) or "None",
            }
        )
    with st.expander("Caseload details"):
        st.dataframe(caseload_rows, width="stretch", hide_index=True)

    active_coachee_ids = {
        item["coachee_id"] for item in view["coachees"]
    }
    sessions = [
        session
        for session in eligible_sessions(dataset, REFERENCE_DATE)
        if session.coachee_id in active_coachee_ids
    ]
    with st.expander("Session details"):
        if not sessions:
            st.info("No eligible sessions are available for this coach.")
        else:
            sessions_by_id = {
                session.session_id: session for session in sessions
            }
            selected_id = st.selectbox(
                "Session",
                options=list(sessions_by_id),
                format_func=lambda session_id: "{} — {}".format(
                    session_id,
                    sessions_by_id[session_id].session_date.isoformat(),
                ),
            )
            detail = coach_session_detail(dataset, coach_id, selected_id)
            if "escalation_alert" in detail:
                st.warning(detail["escalation_alert"])
            elif "escalation_status" in detail:
                st.info(detail["escalation_status"])
            elif "private_note" in detail:
                st.markdown("**Private coach note**")
                st.write(detail["private_note"])
            st.write(
                "Rating: {}".format(
                    detail["gas_rating"]
                    if detail["gas_rating"] is not None
                    else "Missing/invalid"
                )
            )


def _render_data_issues(dataset) -> None:
    quality = data_issues_view(dataset)
    summary = quality["summary"]
    st.markdown("## Data quality")
    metrics = st.columns(5)
    metric_values = (
        ("Source records", summary["total_source_records"]),
        ("Loaded records", summary["loaded_records"]),
        ("Excluded source rows", summary["excluded_source_records"]),
        ("Normalized rows", summary["normalized_records"]),
        ("Error issues", summary["error_issues"]),
    )
    for column, (label, value) in zip(metrics, metric_values):
        column.metric(label, str(value) if value is not None else "N/A")
    st.caption(
        "Loaded includes normalized rows and records with field-level issues. "
        "Excluded counts source rows not represented in the loaded dataset. "
        "Some loaded rows are still excluded from specific calculations, as "
        "shown in the issue log; error issues count individual findings."
    )

    issues = quality["issues"]
    if not issues:
        st.success("No data issues found.")
        return

    severities = ["All"] + sorted({issue["severity"] for issue in issues})
    issue_types = ["All"] + sorted({issue["code"] for issue in issues})
    severity_column, type_column, download_column = st.columns([1, 1, 1])
    selected_severity = severity_column.selectbox(
        "Filter by severity",
        severities,
    )
    selected_type = type_column.selectbox(
        "Filter by issue type",
        issue_types,
    )
    severity_filter = (
        selected_severity if selected_severity != "All" else None
    )
    type_filter = selected_type if selected_type != "All" else None
    filtered_quality = data_issues_view(
        dataset,
        severity=severity_filter,
        issue_type=type_filter,
    )
    download_column.download_button(
        "Download issue log",
        data=data_issues_csv_bytes(
            dataset,
            severity=severity_filter,
            issue_type=type_filter,
        ),
        file_name="Data_Issues_Log.csv",
        mime="text/csv",
    )
    if filtered_quality["issues"]:
        st.dataframe(
            filtered_quality["issues"],
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("No issues match the selected filters.")


def main() -> None:
    st.set_page_config(
        page_title="Coaching Pathway Tracker",
        page_icon="📈",
        layout="wide",
    )
    _apply_visual_theme()
    dataset = load_dataset()

    st.markdown(
        """
        <header class="tracker-hero">
            <div class="hero-eyebrow">
                <span class="hero-spark">✦</span>
                <span>Coaching insights</span>
                <span class="hero-pill">Synthetic demo</span>
            </div>
            <div class="hero-row">
                <div>
                    <h1>1:1 Coaching Pathway Tracker</h1>
                    <p>Goals, sessions, and progress — in one clear view.</p>
                </div>
                <div class="hero-date">
                    <span>REFERENCE DATE</span>
                    <strong>{}</strong>
                </div>
            </div>
        </header>
        """.format(REFERENCE_DATE.isoformat()),
        unsafe_allow_html=True,
    )
    workspace_tab, quality_tab = st.tabs(
        ["Coaching workspace", "Data quality"]
    )
    st.sidebar.markdown("### Your workspace")
    st.sidebar.caption("Choose a perspective to explore the pathway.")
    role = st.sidebar.radio(
        "View as",
        ("Coachee", "Coach", "Sponsor", "Partner"),
    )
    st.sidebar.caption("Demo role switch · not authentication")
    st.sidebar.divider()
    st.sidebar.caption(
        "AI drafting {}".format("on" if AI_ENABLED else "off")
    )

    coachee_options = {
        "{} ({})".format(item.display_name, item.coachee_id): item.coachee_id
        for item in dataset.coachees
    }
    if role in {"Coachee", "Sponsor"}:
        selected_coachee_id = st.sidebar.selectbox(
            "Coachee",
            options=list(coachee_options.values()),
            format_func=lambda coachee_id: next(
                label
                for label, value in coachee_options.items()
                if value == coachee_id
            ),
        )
    elif role == "Coach":
        coach_options = {
            "{} ({})".format(item.coach_name, item.coach_id): item.coach_id
            for item in dataset.coaches
        }
        selected_coach_id = st.sidebar.selectbox(
            "Coach",
            options=list(coach_options.values()),
            format_func=lambda coach_id: next(
                label
                for label, value in coach_options.items()
                if value == coach_id
            ),
        )

    with workspace_tab:
        if role in {"Coachee", "Sponsor"}:
            view = role_view(
                dataset,
                role,
                coachee_id=selected_coachee_id,
                reference_date=REFERENCE_DATE,
            )
            _render_pathway(view)
        elif role == "Coach":
            _render_coach(dataset, selected_coach_id)
        else:
            _render_partner(
                role_view(dataset, "partner", reference_date=REFERENCE_DATE)
            )

    with quality_tab:
        _render_data_issues(dataset)


if __name__ == "__main__":
    main()
