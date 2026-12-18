# Partner memo: Coaching Pathway Tracker

**As of:** 10 December 2026  
**Data:** Synthetic sample data; 21 unique coachees with a calculable GAS.

## What the tool does

The tracker turns coaching goals and session ratings into a shared progress
pathway. Each goal has five written Goal Attainment Scaling levels from -2 to
+2. A coachee's GAS is the equal-weight mean of the latest valid rating for
each eligible goal. Coach, coachee, sponsor, and partner views show different
information. Private coach notes and escalation details are restricted to the
coach view.

## Headline results

- **21 of 21 coachees (100%)** have a GAS of 0 or above.
- **Mean coachee GAS: 1.17** on the -2 to +2 scale.
- Finance roles: **11 coachees**, mean GAS **1.32**.
- Non-finance roles: **10 coachees**, mean GAS **1.00**.
- By nationalisation track: Emiratisation **6** (mean **1.03**), Saudisation
  **4** (mean **0.88**), and no track recorded **11** (mean **1.35**).

These are descriptive results from intentionally synthetic sample data, not
evidence of real programme impact.

## Top operational risks

1. **Caseload capacity:** one coach has 6 active coachees against a maximum of
   4.
2. **Follow-up and progress:** two coachees have had no session in 28 days; one
   goal has had no change across its last three valid ratings.
3. **Commitment follow-through:** one coachee is below the 50% commitments-kept
   threshold using valid rows. An impossible commitment count is excluded and
   recorded rather than capped.

The data checks report 12 issues, including a duplicate coachee row, an
unassigned coach, missing or invalid values, and date inconsistencies. See
`Data_Issues_Log.csv` for the row-by-row log. Wellbeing and escalation details
are intentionally not included in this partner memo.

## Recommended next steps

Resolve the over-capacity assignment and unassigned coach record, then review
the overdue follow-ups and commitment plans with the appropriate coach. Confirm
the data issues with the data owner before using these figures beyond the
demonstration. Next, add a clear workflow for updating goals and commitments;
keep real authentication and HR integration out of this prototype.

