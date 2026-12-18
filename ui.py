from typing import Dict

import streamlit as st

from backend.config import AI_ENABLED, REFERENCE_DATE
from backend.engine import eligible_sessions
from backend.ingestion import load_dataset
from backend.privacy import coach_session_detail, data_issues_view, role_view


def _render_pathway(view: Dict[str, object]) -> None:
    coachee = view["coachee"]
    st.subheader(
        "{} — {}".format(coachee["display_name"], coachee["coachee_id"])
    )
    st.caption(
        "Coach assignment: {}".format(coachee.get("coach_assignment", ""))
    )
    gas = view["gas"]
    st.metric("Goal Attainment Score (GAS)", gas if gas is not None else "N/A")
    st.caption(
        "GAS = mean of each coachee's latest valid goal ratings, with equal "
        "weight per goal."
    )

    for goal in view["goals"]:
        with st.expander(
            "{} — {}".format(goal["goal_id"], goal["competency"]),
            expanded=True,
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

            history = goal["rating_history"]
            valid_history = [
                item for item in history if item["rating"] is not None
            ]
            if valid_history:
                chart_data = {
                    "Session": list(range(1, len(valid_history) + 1)),
                    "Rating": [item["rating"] for item in valid_history],
                }
                st.line_chart(chart_data, x="Session")
            if history:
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
                        for item in history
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


def _render_coach(dataset, coach_id: str) -> None:
    view = role_view(dataset, "coach", actor_id=coach_id, reference_date=REFERENCE_DATE)
    coach = view["coach"]
    st.subheader("{}'s caseload".format(coach["coach_name"]))
    st.caption(
        "Active coachees: {} / {}".format(
            coach["active_coachee_count"],
            coach["maximum_active_coachees"]
            if coach["maximum_active_coachees"] is not None
            else "No limit set",
        )
    )
    if coach["over_maximum_caseload"]:
        st.warning("Coach is above the maximum caseload.")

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
    st.dataframe(caseload_rows, width="stretch", hide_index=True)

    active_coachee_ids = {
        item["coachee_id"] for item in view["coachees"]
    }
    sessions = [
        session
        for session in eligible_sessions(dataset, REFERENCE_DATE)
        if session.coachee_id in active_coachee_ids
    ]
    if not sessions:
        st.info("No eligible sessions are available for this coach.")
        return

    sessions_by_id = {session.session_id: session for session in sessions}
    selected_id = st.selectbox(
        "Session detail",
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
    with st.expander("Data checks ({})".format(quality["issue_count"])):
        if quality["issues"]:
            st.dataframe(
                quality["issues"],
                width="stretch",
                hide_index=True,
            )
        else:
            st.success("No data issues found.")


def main() -> None:
    st.set_page_config(
        page_title="Coaching Pathway Tracker",
        page_icon="📈",
        layout="wide",
    )
    dataset = load_dataset()

    st.title("1:1 Coaching Pathway Tracker")
    st.caption(
        "Reference date: {} · Synthetic demonstration data".format(
            REFERENCE_DATE.isoformat()
        )
    )
    st.sidebar.header("Demo controls")
    role = st.sidebar.radio(
        "View as",
        ("Coachee", "Coach", "Sponsor", "Partner"),
    )
    st.sidebar.caption("Role switch is a demo control, not authentication.")
    st.sidebar.caption(
        "AI drafting: {}".format("On" if AI_ENABLED else "Off")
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
        view = role_view(
            dataset,
            role,
            coachee_id=selected_coachee_id,
            reference_date=REFERENCE_DATE,
        )
        _render_pathway(view)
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
        _render_coach(dataset, selected_coach_id)
    else:
        _render_partner(role_view(dataset, "partner", reference_date=REFERENCE_DATE))

    _render_data_issues(dataset)


if __name__ == "__main__":
    main()
