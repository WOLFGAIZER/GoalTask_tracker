import unittest
import copy
import csv
import shutil
from datetime import datetime, timezone
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.ai_service import (
    AIGasDraft,
    approve_gas_draft,
    build_gas_draft_prompt,
    generate_gas_draft,
)
from backend.config import AI_ENABLED, DATA_DIR
from backend.engine import (
    coach_assignment_label,
    coachee_flags,
    coachee_gas,
    coach_caseload,
    eligible_sessions,
    latest_goal_rating,
    partner_summary,
    coachee_pathway,
)
from backend.ingestion import load_dataset
from backend.privacy import (
    coach_pre_session_brief,
    coach_session_detail,
    data_issues_view,
    role_view,
    sponsor_pathway,
)
from backend.reporting import data_issues_csv_bytes, export_data_issues_csv


def _nested_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from _nested_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from _nested_keys(child)


class BackendDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = load_dataset(DATA_DIR)
        cls.issues = {
            (issue.record_id, issue.code)
            for issue in cls.dataset.issues
        }

    def test_known_bad_rows_are_logged(self):
        expected = {
            ("CE07", "duplicate_record"),
            ("CE21", "orphan_coach"),
            ("G050", "orphan_coachee"),
            ("G005", "missing_value"),
            ("S0023", "rating_out_of_range"),
            ("S0058", "missing_value"),
            ("S0092", "kept_exceeds_made"),
            ("S0125", "future_session"),
            ("S0212", "date_normalized"),
            ("S0161", "before_engagement"),
            ("S0014", "inconsistent_boolean"),
        }
        self.assertTrue(expected.issubset(self.issues))

    def test_invalid_or_missing_ratings_do_not_replace_latest_valid_rating(self):
        self.assertEqual(latest_goal_rating(self.dataset, "G005")["rating"], 2)
        self.assertEqual(latest_goal_rating(self.dataset, "G012")["rating"], 0)
        self.assertEqual(latest_goal_rating(self.dataset, "G025")["rating"], 1)
        self.assertIsNone(
            next(
                session.gas_rating
                for session in self.dataset.sessions
                if session.session_id == "S0058"
            )
        )
        session_s0014 = next(
            session
            for session in self.dataset.sessions
            if session.session_id == "S0014"
        )
        self.assertIs(session_s0014.escalation_flag, True)

    def test_future_and_pre_engagement_sessions_are_excluded(self):
        self.assertIn("S0125", self.dataset.excluded_session_ids)
        self.assertIn("S0161", self.dataset.excluded_session_ids)

    def test_post_engagement_sessions_are_excluded_and_logged(self):
        with TemporaryDirectory() as temporary_directory:
            data_dir = Path(temporary_directory)
            for file_name in (
                "coaches.csv",
                "coachees.csv",
                "goals.csv",
                "sessions.csv",
            ):
                shutil.copyfile(DATA_DIR / file_name, data_dir / file_name)

            coachees_path = data_dir / "coachees.csv"
            with coachees_path.open(
                "r", encoding="utf-8-sig", newline=""
            ) as file_handle:
                reader = csv.DictReader(file_handle)
                fieldnames = reader.fieldnames
                rows = list(reader)
            for row in rows:
                if row["coachee_id"] == "CE01":
                    row["engagement_end"] = "2026-09-28"
            with coachees_path.open(
                "w", encoding="utf-8-sig", newline=""
            ) as file_handle:
                writer = csv.DictWriter(
                    file_handle,
                    fieldnames=fieldnames,
                )
                writer.writeheader()
                writer.writerows(rows)

            dataset = load_dataset(data_dir)

        self.assertIn("S0003", dataset.excluded_session_ids)
        self.assertTrue(
            any(
                issue.record_id == "S0003"
                and issue.code == "after_engagement"
                for issue in dataset.issues
            )
        )
        self.assertNotIn("S0002", dataset.excluded_session_ids)

        dataset.excluded_session_ids.remove("S0003")
        eligible_ids = {
            session.session_id
            for session in eligible_sessions(
                dataset, coachee_id="CE01", goal_id="G001"
            )
        }
        self.assertNotIn("S0003", eligible_ids)
        self.assertIn("S0002", eligible_ids)

    def test_short_csv_row_is_logged_and_excluded(self):
        with TemporaryDirectory() as temporary_directory:
            data_dir = Path(temporary_directory)
            for file_name in (
                "coaches.csv",
                "coachees.csv",
                "goals.csv",
                "sessions.csv",
            ):
                shutil.copyfile(DATA_DIR / file_name, data_dir / file_name)

            sessions_path = data_dir / "sessions.csv"
            lines = sessions_path.read_text(
                encoding="utf-8-sig"
            ).splitlines()
            row_index = next(
                index
                for index, line in enumerate(lines)
                if line.startswith("S0001,")
            )
            lines[row_index] = ",".join(lines[row_index].split(",")[:-1])
            sessions_path.write_text(
                "\n".join(lines) + "\n",
                encoding="utf-8-sig",
            )

            dataset = load_dataset(data_dir)

        self.assertNotIn(
            "S0001",
            {session.session_id for session in dataset.sessions},
        )
        self.assertTrue(
            any(
                issue.record_id == "S0001"
                and issue.field == "escalation_flag"
                and issue.code == "missing_cells"
                for issue in dataset.issues
            )
        )
        self.assertEqual(
            dataset.source_record_counts["sessions.csv"],
            self.dataset.source_record_counts["sessions.csv"],
        )

    def test_whitespace_normalization_is_logged_and_counted(self):
        with TemporaryDirectory() as temporary_directory:
            data_dir = Path(temporary_directory)
            for file_name in (
                "coaches.csv",
                "coachees.csv",
                "goals.csv",
                "sessions.csv",
            ):
                shutil.copyfile(DATA_DIR / file_name, data_dir / file_name)

            coachees_path = data_dir / "coachees.csv"
            source = coachees_path.read_text(encoding="utf-8-sig")
            source = source.replace(
                "CE01,Coachee 01,",
                "CE01, Coachee 01 ,",
                1,
            )
            coachees_path.write_text(source, encoding="utf-8-sig")
            dataset = load_dataset(data_dir)
            source_after_load = coachees_path.read_text(
                encoding="utf-8-sig"
            )

        self.assertTrue(
            any(
                issue.record_id == "CE01"
                and issue.code == "whitespace_normalized"
                for issue in dataset.issues
            )
        )
        self.assertEqual(
            data_issues_view(dataset)["summary"]["normalized_records"],
            3,
        )
        self.assertIn("CE01, Coachee 01 ,", source_after_load)

    def test_missing_source_file_has_a_clear_error(self):
        with TemporaryDirectory() as temporary_directory:
            data_dir = Path(temporary_directory)
            for file_name in ("coaches.csv", "coachees.csv", "goals.csv"):
                shutil.copyfile(DATA_DIR / file_name, data_dir / file_name)

            with self.assertRaisesRegex(
                FileNotFoundError,
                "Required input file missing: sessions.csv",
            ):
                load_dataset(data_dir)

    def test_gas_averages_latest_goal_ratings_equally(self):
        self.assertEqual(coachee_gas(self.dataset, "CE03"), 1.67)

    def test_invalid_commitment_row_is_excluded_from_ratio(self):
        flags = coachee_flags(self.dataset, "CE09")
        self.assertEqual(flags["commitments_made"], 50)
        self.assertEqual(flags["commitments_kept"], 42)
        self.assertEqual(flags["commitment_rate"], 0.84)

    def test_missing_recent_rating_does_not_break_stalled_goal_history(self):
        dataset = copy.deepcopy(self.dataset)
        sessions = eligible_sessions(
            dataset, coachee_id="CE01", goal_id="G001"
        )
        self.assertGreaterEqual(len(sessions), 4)

        for session in sessions[-4:-1]:
            index = next(
                index
                for index, item in enumerate(dataset.sessions)
                if item.session_id == session.session_id
            )
            dataset.sessions[index] = replace(session, gas_rating=1)

        latest_session = sessions[-1]
        index = next(
            index
            for index, item in enumerate(dataset.sessions)
            if item.session_id == latest_session.session_id
        )
        dataset.sessions[index] = replace(latest_session, gas_rating=None)

        flags = coachee_flags(dataset, "CE01")
        self.assertIn("G001", flags["stalled_goal_ids"])

    def test_over_capacity_coach_is_flagged(self):
        caseload = coach_caseload(self.dataset, "C04")
        self.assertEqual(caseload["coach"]["active_coachee_count"], 6)
        self.assertTrue(caseload["coach"]["over_maximum_caseload"])

    def test_partner_summary_includes_role_and_nationalisation_splits(self):
        summary = partner_summary(self.dataset)
        splits = summary["cohort_splits"]
        self.assertIn("Finance", splits["role_type"])
        self.assertIn("Non-finance", splits["role_type"])
        self.assertIn("Emiratisation", splits["nationalisation_track"])
        self.assertIn("Saudisation", splits["nationalisation_track"])
        self.assertIn("No track", splits["nationalisation_track"])
        self.assertEqual(
            sum(group["n"] for group in splits["role_type"].values()),
            21,
        )

    def test_unassigned_coachee_remains_in_cohort_views(self):
        self.assertEqual(
            coach_assignment_label(self.dataset, "CE21"),
            "Unassigned",
        )
        summary = partner_summary(self.dataset)
        ce21 = next(
            row
            for row in summary["coachee_scores"]
            if row["coachee_id"] == "CE21"
        )
        self.assertEqual(ce21["coach_assignment"], "Unassigned")

    def test_missing_baseline_has_display_label_without_fabricated_value(self):
        pathway = coachee_pathway(self.dataset, "CE03")
        goal = next(goal for goal in pathway["goals"] if goal["goal_id"] == "G005")
        self.assertIsNone(goal["baseline_rating"])
        self.assertEqual(goal["baseline_display"], "Baseline missing")


class PrivacyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = load_dataset(DATA_DIR)

    def test_sponsor_pathway_never_contains_private_notes(self):
        pathway = sponsor_pathway(self.dataset, "CE17")
        self.assertNotIn("private_note", str(pathway))

    def test_escalated_coach_view_shows_alert_not_private_note(self):
        detail = coach_session_detail(self.dataset, "C04", "S0190")
        self.assertEqual(
            detail["escalation_alert"],
            "Refer under the wellbeing protocol",
        )
        self.assertNotIn("private_note", detail)

    def test_pre_session_brief_includes_progress_commitments_and_safe_notes(self):
        brief = coach_pre_session_brief(self.dataset, "C04", "CE17")

        self.assertTrue(brief["goals"])
        self.assertTrue(brief["previous_session"]["commitments_valid"])
        self.assertEqual(brief["previous_session"]["commitments_made"], 4)
        self.assertEqual(brief["previous_session"]["commitments_kept"], 3)
        self.assertEqual(
            brief["previous_session"]["private_note"],
            "Private coach note (placeholder)",
        )
        self.assertEqual(
            brief["escalation_alert"],
            "Refer under the wellbeing protocol",
        )

    def test_pre_session_brief_calculates_trends_from_latest_valid_ratings(self):
        brief = coach_pre_session_brief(self.dataset, "C01", "CE03")
        goals = {goal["goal_id"]: goal for goal in brief["goals"]}

        self.assertEqual(goals["G005"]["recent_ratings"], (0, 1, 2))
        self.assertEqual(goals["G005"]["trend"], "Improving")
        self.assertEqual(
            [point["rating"] for point in goals["G005"]["rating_history"]],
            [0, 0, 1, 2],
        )
        self.assertNotIn(
            3,
            [point["rating"] for point in goals["G005"]["rating_history"]],
        )
        self.assertEqual(goals["G006"]["recent_ratings"], (0, 1, 1))
        self.assertEqual(goals["G006"]["trend"], "Improving")

    def test_pre_session_brief_marks_mixed_and_insufficient_rating_trends(self):
        dataset = copy.deepcopy(self.dataset)
        replacements = {
            "S0022": 2,
            "S0024": 0,
            "S0025": 1,
        }
        dataset.sessions = [
            replace(session, gas_rating=replacements[session.session_id])
            if session.session_id in replacements
            else replace(session, gas_rating=None)
            if session.goal_id == "G006"
            else session
            for session in dataset.sessions
        ]

        brief = coach_pre_session_brief(dataset, "C01", "CE03")
        goals = {goal["goal_id"]: goal for goal in brief["goals"]}

        self.assertEqual(goals["G005"]["trend"], "Mixed")
        self.assertEqual(goals["G006"]["trend"], "Insufficient data")

    def test_pre_session_brief_distinguishes_invalid_and_missing_commitments(self):
        dataset = copy.deepcopy(self.dataset)
        session_index = next(
            index
            for index, session in enumerate(dataset.sessions)
            if session.session_id == "S0195"
        )
        dataset.sessions[session_index] = replace(
            dataset.sessions[session_index],
            commitments_made=None,
            commitments_kept=3,
            commitments_valid=False,
        )
        missing_brief = coach_pre_session_brief(dataset, "C04", "CE17")
        missing_session = missing_brief["previous_session"]
        self.assertEqual(missing_session["commitments_status"], "missing")
        self.assertEqual(missing_session["commitments_made_status"], "missing")
        self.assertEqual(missing_session["commitments_kept_status"], "incomplete")

        dataset.sessions[session_index] = replace(
            dataset.sessions[session_index],
            commitments_made=2,
            commitments_kept=3,
            commitments_valid=False,
        )
        invalid_brief = coach_pre_session_brief(dataset, "C04", "CE17")
        invalid_session = invalid_brief["previous_session"]
        self.assertEqual(invalid_session["commitments_status"], "invalid")
        self.assertEqual(invalid_session["commitments_made_status"], "valid")
        self.assertEqual(invalid_session["commitments_kept_status"], "invalid")

    def test_pre_session_brief_result_is_deeply_read_only(self):
        brief = coach_pre_session_brief(self.dataset, "C04", "CE17")

        with self.assertRaises(TypeError):
            brief["attention_flags"]["escalation_flag_set"] = False
        with self.assertRaises(TypeError):
            brief["goals"][0]["trend"] = "Improving"
        with self.assertRaises(TypeError):
            brief["coachee"]["display_name"] = "Changed name"

    def test_pre_session_brief_hides_note_when_latest_session_is_escalated(self):
        dataset = copy.deepcopy(self.dataset)
        session_index = next(
            index
            for index, session in enumerate(dataset.sessions)
            if session.session_id == "S0195"
        )
        dataset.sessions[session_index] = replace(
            dataset.sessions[session_index],
            escalation_flag=True,
            private_note="Do not expose this escalated note",
        )

        brief = coach_pre_session_brief(dataset, "C04", "CE17")
        previous_session = brief["previous_session"]
        self.assertEqual(
            previous_session["escalation_alert"],
            "Refer under the wellbeing protocol",
        )
        self.assertIsNone(previous_session["private_note"])
        self.assertNotIn("Do not expose this escalated note", str(brief))

    def test_pre_session_brief_requires_assigned_coach(self):
        with self.assertRaises(PermissionError):
            coach_pre_session_brief(self.dataset, "C01", "CE17")

    def test_unknown_coach_cannot_access_orphaned_assignment(self):
        with self.assertRaisesRegex(KeyError, "Unknown coach ID: C05"):
            coach_pre_session_brief(self.dataset, "C05", "CE21")
        with self.assertRaisesRegex(KeyError, "Unknown coach ID: C05"):
            coach_session_detail(self.dataset, "C05", "S0231")

    def test_unassigned_coach_cannot_read_session_detail(self):
        with self.assertRaises(PermissionError):
            coach_session_detail(self.dataset, "C01", "S0190")

    def test_unknown_escalation_flag_has_explicit_coach_status(self):
        dataset = copy.deepcopy(self.dataset)
        session_index = next(
            index
            for index, session in enumerate(dataset.sessions)
            if session.session_id == "S0190"
        )
        dataset.sessions[session_index] = replace(
            dataset.sessions[session_index],
            escalation_flag=None,
        )
        detail = coach_session_detail(dataset, "C04", "S0190")
        self.assertEqual(
            detail["escalation_status"],
            "Unknown - review source flag",
        )
        self.assertNotIn("private_note", detail)

    def test_data_issue_csv_export_contains_only_safe_issue_fields(self):
        with TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "issues.csv"
            row_count = export_data_issues_csv(self.dataset, path)
            with path.open("r", encoding="utf-8-sig", newline="") as file_handle:
                rows = list(csv.DictReader(file_handle))

        self.assertEqual(row_count, 12)
        self.assertEqual(len(rows), 12)
        self.assertIn("S0023", {row["record_id"] for row in rows})
        self.assertNotIn("private_note", rows[0])

    def test_data_quality_summary_uses_source_and_loaded_record_counts(self):
        quality = data_issues_view(self.dataset)
        summary = quality["summary"]

        self.assertEqual(
            summary["total_source_records"],
            sum(self.dataset.source_record_counts.values()),
        )
        self.assertEqual(
            summary["loaded_records"],
            len(self.dataset.coaches)
            + len(self.dataset.coachees)
            + len(self.dataset.goals)
            + len(self.dataset.sessions),
        )
        self.assertEqual(
            summary["excluded_source_records"],
            summary["total_source_records"] - summary["loaded_records"],
        )
        self.assertEqual(summary["normalized_records"], 2)
        self.assertEqual(summary["error_issues"], 2)

    def test_data_issue_filters_apply_to_view_and_csv(self):
        quality = data_issues_view(
            self.dataset,
            severity="error",
            issue_type="orphan_coachee",
        )
        csv_text = data_issues_csv_bytes(
            self.dataset,
            severity="error",
            issue_type="orphan_coachee",
        ).decode("utf-8-sig")

        self.assertEqual(quality["issue_count"], 1)
        self.assertEqual(quality["issues"][0]["code"], "orphan_coachee")
        self.assertIn("orphan_coachee", csv_text)
        self.assertNotIn("rating_out_of_range", csv_text)

    def test_noncoach_role_views_strip_private_fields_and_alerts(self):
        sensitive_keys = {
            "private_note",
            "escalation_flag",
            "escalation_alert",
        }
        escalated_notes = [
            session.private_note
            for session in self.dataset.sessions
            if session.coachee_id in {"CE02", "CE17"}
            and session.private_note
        ]
        views = [
            role_view(self.dataset, "coachee", coachee_id=coachee_id)
            for coachee_id in ("CE02", "CE17")
        ]
        views.extend(
            role_view(self.dataset, "sponsor", coachee_id=coachee_id)
            for coachee_id in ("CE02", "CE17")
        )
        views.append(role_view(self.dataset, "partner"))
        for view in views:
            self.assertTrue(sensitive_keys.isdisjoint(_nested_keys(view)))
            for note in escalated_notes:
                self.assertNotIn(note, str(view))


class AIGuardrailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = load_dataset(DATA_DIR)

    def test_escalated_coachee_notes_never_enter_goal_prompts(self):
        escalated_coachee_ids = {"CE02", "CE17"}
        notes = [
            session.private_note
            for session in self.dataset.sessions
            if session.coachee_id in escalated_coachee_ids
            and session.private_note
        ]
        goals = [
            goal
            for goal in self.dataset.goals
            if goal.coachee_id in escalated_coachee_ids
        ]
        for goal in goals:
            prompt = build_gas_draft_prompt(goal)
            for note in notes:
                self.assertNotIn(note, prompt)

    def test_ai_is_off_and_provider_is_never_called(self):
        self.assertFalse(AI_ENABLED)
        provider_calls = []
        goal = next(
            goal for goal in self.dataset.goals if goal.coachee_id == "CE17"
        )
        with self.assertRaisesRegex(RuntimeError, "AI drafting is disabled"):
            generate_gas_draft(
                goal,
                lambda prompt: provider_calls.append(prompt),
            )
        self.assertEqual(provider_calls, [])

    def test_draft_requires_approval_metadata_before_pathway_use(self):
        draft = AIGasDraft(
            goal_id="G001",
            levels={level: "level {}".format(level) for level in (-2, -1, 0, 1, 2)},
        )
        self.assertEqual(draft.draft_view()["label"], "Draft")
        with self.assertRaises(PermissionError):
            draft.approved_levels_for_pathway()

        approved = approve_gas_draft(
            draft,
            "Coach Amal",
            datetime(2026, 12, 18, 6, 30, tzinfo=timezone.utc),
        )
        self.assertEqual(approved.approved_by, "Coach Amal")
        self.assertEqual(approved.label, "Draft")
        self.assertEqual(approved.approval_status, "Approved")
        self.assertEqual(
            approved.approved_levels_for_pathway(),
            draft.levels,
        )

    def test_approval_revalidates_manually_constructed_gas_levels(self):
        valid_levels = {
            level: "level {}".format(level)
            for level in (-2, -1, 0, 1, 2)
        }
        invalid_levels = [
            (
                {
                    key: value
                    for key, value in valid_levels.items()
                    if key != 2
                },
                "exactly",
            ),
            ({**valid_levels, 3: "extra level"}, "exactly"),
            ({**valid_levels, 0: "  "}, "non-empty"),
            ({**valid_levels, -1: 1}, "non-empty"),
            (
                {
                    -2: "level -2",
                    -1: "level -1",
                    0: "level 0",
                    True: "boolean key",
                    2: "level 2",
                },
                "integers",
            ),
        ]
        for levels, message in invalid_levels:
            with self.subTest(levels=levels):
                draft = AIGasDraft(goal_id="G001", levels=levels)
                with self.assertRaisesRegex(ValueError, message):
                    approve_gas_draft(
                        draft,
                        "Coach Amal",
                        datetime(2026, 12, 18, 6, 30, tzinfo=timezone.utc),
                    )

    def test_approval_requires_valid_identity_and_aware_timestamp(self):
        levels = {
            level: "level {}".format(level)
            for level in (-2, -1, 0, 1, 2)
        }
        approved_at = datetime(2026, 12, 18, 6, 30, tzinfo=timezone.utc)
        for approver in ("  ", None, 42):
            with self.subTest(approver=approver):
                draft = AIGasDraft(goal_id="G001", levels=levels)
                with self.assertRaisesRegex(ValueError, "Approver name"):
                    approve_gas_draft(draft, approver, approved_at)

        for timestamp in (
            datetime(2026, 12, 18, 6, 30),
            None,
            "2026-12-18T06:30:00Z",
        ):
            with self.subTest(timestamp=timestamp):
                draft = AIGasDraft(goal_id="G001", levels=levels)
                with self.assertRaisesRegex(ValueError, "timezone"):
                    approve_gas_draft(draft, "Coach Amal", timestamp)

    def test_only_a_clean_pending_draft_can_be_approved(self):
        levels = {
            level: "level {}".format(level)
            for level in (-2, -1, 0, 1, 2)
        }
        approved_at = datetime(2026, 12, 18, 6, 30, tzinfo=timezone.utc)
        altered_drafts = (
            AIGasDraft(
                goal_id="G001",
                levels=levels,
                label="Final",
            ),
            AIGasDraft(
                goal_id="G001",
                levels=levels,
                approval_status="Approved",
            ),
            AIGasDraft(
                goal_id="G001",
                levels=levels,
                approved_by="Coach Amal",
            ),
            AIGasDraft(goal_id=" ", levels=levels),
        )
        for draft in altered_drafts:
            with self.subTest(draft=draft):
                with self.assertRaises(ValueError):
                    approve_gas_draft(draft, "Coach Amal", approved_at)

    def test_pathway_use_revalidates_forged_approved_draft(self):
        incomplete_levels = {
            level: "level {}".format(level)
            for level in (-2, -1, 0, 1)
        }
        forged_draft = AIGasDraft(
            goal_id="G001",
            levels=incomplete_levels,
            approval_status="Approved",
            approved_by="Coach Amal",
            approved_at=datetime(
                2026,
                12,
                18,
                6,
                30,
                tzinfo=timezone.utc,
            ),
        )

        with self.assertRaisesRegex(ValueError, "exactly"):
            forged_draft.approved_levels_for_pathway()

    def test_draft_levels_are_copied_and_approved_values_are_returned_safely(
        self,
    ):
        source_levels = {
            level: "level {}".format(level)
            for level in (-2, -1, 0, 1, 2)
        }
        draft = AIGasDraft(goal_id="G001", levels=source_levels)
        source_levels[-2] = "changed outside the draft"
        self.assertEqual(draft.levels[-2], "level -2")

        approved = approve_gas_draft(
            draft,
            "Coach Amal",
            datetime(2026, 12, 18, 6, 30, tzinfo=timezone.utc),
        )
        pathway_levels = approved.approved_levels_for_pathway()
        pathway_levels[-2] = "changed by a caller"
        self.assertEqual(
            approved.approved_levels_for_pathway()[-2],
            "level -2",
        )


if __name__ == "__main__":
    unittest.main()
