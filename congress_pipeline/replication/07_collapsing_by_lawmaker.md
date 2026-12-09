# Collapsing position rows by lawmaker (`csp/summary.py`)

Row-level tables keep one row per lawmaker per piece of evidence (each roll call,
bill, document). Per Michael's instruction (2026-12-05), each lawmaker must count once
per crisis, so two summary tables are added:

**`<crisno>_lawmaker_summary.csv` / `all_lawmaker_crisis_summary.csv`** (one row per
lawmaker per crisis). Key: ICPSR; rows with no ICPSR (delegates, unidentified names) are
keyed by name and flagged `matched_by_name_only`.
* `n_rows`, `n_rollcall`, `n_bill`, `n_frus`, `n_cq`, `n_newspaper`, `n_hearing`
* `share_hawk/supports_admin/dove/unclear`: shares of that lawmaker's rows
* `modal_stance`: most frequent non-unclear stance across all rows; ties = `mixed`;
  only unclear rows = `unclear`. Same rule within `modal_stance_votes`,
  `modal_stance_bills`, `modal_stance_text` (FRUS + CQ + newspapers + hearings).
* `changed`: more than one non-unclear stance appears; `stances_seen` lists them.
* `first_date`, `last_date`.
Because roll calls contribute many rows per member, use `modal_stance_text` and
`modal_stance_votes` separately when the source matters.

**`all_lawmaker_overall_summary.csv`** (one row per lawmaker across crises):
`n_crises`, `crisnos`, `n_rows`, count of crises by modal stance, and
`modal_stance_across_crises` (mode of per-crisis modal stances, ignoring mixed).
