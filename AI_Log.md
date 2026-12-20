# AI-assisted development log

**Runtime AI status:** Disabled. No external AI provider was called by the
application. The entries below document AI-assisted development and review,
not live AI coaching or generated records.

| # | Task | AI output or error | How it was checked | Prevention / outcome |
|---|---|---|---|---|
| 1 | Calculate CE09's commitment rate | AI initially expected 53 commitments made and 42 kept (0.7925), retaining S0092's 3 commitments made while excluding its impossible 5 kept. That was inconsistent: the invalid row must be omitted from both numerator and denominator. | Running the data test against `sessions.csv` showed 50 valid commitments made and 42 kept (0.84). | `test_invalid_commitment_row_is_excluded_from_ratio` asserts the valid totals and rate. |
| 2 | Handle G005's out-of-range S0023 rating | AI initially suggested falling back to an earlier rating. That would miss the later valid S0025 rating of 2. | Checked the ordered G005 sessions; S0025 is valid and later than S0023. | `test_invalid_or_missing_ratings_do_not_replace_latest_valid_rating` verifies G005's latest valid rating is 2. Ratings are not imputed. |
| 3 | Prepare a future GAS-level drafting prompt | Privacy review identified a risk if an AI prompt were built from complete session records, which contain private notes. | Inspected the prompt builder and tested goals for escalated coachees CE02 and CE17. | The prompt builder accepts a `Goal` only; `test_escalated_coachee_notes_never_enter_goal_prompts` checks that their session notes are absent. Runtime AI remains off. |
| 4 | Handle an unrecognized escalation value | A missing/invalid flag must not cause the coach's private note to appear, and the coach should know why it is hidden. | Replaced an escalated session's flag with `None` in a test copy and requested coach detail. | `test_unknown_escalation_flag_has_explicit_coach_status` checks that the note stays hidden and the coach sees an unknown-status message. |
| 5 | Harden the future GAS-draft approval boundary | Approval must not trust that a draft came from the provider-validated generator; callers can construct drafts directly. | Added tests for missing/extra levels, boolean keys, blank/non-text values, invalid approval metadata, and mutation attempts. | Generation, approval, and pathway retrieval share five-level validation. Draft mappings are copied and read-only; AI remains disabled, and approval is still neither authenticated nor persisted. |

