# AI-assisted development log

**Runtime AI status:** Disabled. No external AI provider was called by the
application. The entries below document AI-assisted development and review,
not live AI coaching or generated records.

## Concrete mistakes caught

### 1. CE09 commitment rate

**What the AI got wrong:** It counted 53 commitments made and 42 kept
(79.25%), including the three commitments made in S0092 while excluding the
impossible five kept. An invalid row must be excluded from both totals.

**How I caught it:** Recalculating from valid rows in `sessions.csv` gave 50
commitments made and 42 kept, for a rate of 84%.

**What changed:** `test_invalid_commitment_row_is_excluded_from_ratio` checks
the totals and the resulting rate.

### 2. G005's latest valid rating

**What the AI got wrong:** It suggested falling back to an earlier rating when
S0023's rating was out of range. That would miss the later valid rating of 2 in
S0025.

**How I caught it:** I checked G005's sessions in date order and confirmed
S0025 is later than S0023 and has a valid rating.

**What changed:** `test_invalid_or_missing_ratings_do_not_replace_latest_valid_rating`
verifies that the latest valid rating is 2. Ratings are not imputed.

## Additional safeguards identified during review

### 3. Keep private notes out of future AI prompts

**Risk identified:** Building a prompt from complete session records could
include private coach notes.

**How I checked it:** I inspected the prompt builder and tested goals for
escalated coachees CE02 and CE17.

**Safeguard:** The prompt builder accepts a `Goal`, not a session. The test
`test_escalated_coachee_notes_never_enter_goal_prompts` verifies that private
session notes are absent. Runtime AI remains off.

### 4. Fail closed when escalation status is unknown

**Risk identified:** A missing or invalid escalation flag must not expose a
private note, and the coach should be told why the note is hidden.

**How I checked it:** I set an escalated session's flag to `None` in a test
copy and requested coach detail.

**Safeguard:** `test_unknown_escalation_flag_has_explicit_coach_status` verifies
that the note stays hidden and the coach sees an unknown-status message.

### 5. Validate GAS drafts at approval and use

**Risk identified:** Code must not assume a draft is valid just because it
came from the provider-facing generator; callers could construct a draft
directly.

**How I checked it:** Tests cover missing or extra levels, boolean keys,
blank or non-text values, invalid approval metadata, and mutation attempts.

**Safeguard:** Generation, approval, and pathway retrieval share the same
five-level validation. Draft mappings are copied and read-only. Runtime AI
remains off; approval identity is not authenticated or persisted.

