# Coding brief for text sources

**Coder:** Claude (model ID `claude-opus-5-5`), reading each saved source text in full
(up to the limits noted in 04) on 2026-12-05. One coder, no second pass yet; every row
carries `uncertain` and `uncertainty_note`.

## Position rows (one per lawmaker per distinct stated position per document)
* Include a lawmaker only when the source attributes a view, act (motion, amendment,
  letter, vote explanation) or reported position to that named member.
* `quote`: a verbatim span from the source text that carries the position (empty if the
  source only paraphrases; then `uncertain`=True). Short spans are allowed.
* `date`: the date of the statement or act; when only approximate, note it.
* `contact_type`: floor_statement_reported, committee_statement_reported,
  public_statement_reported, letter_reported, tv_interview_reported, floor_motion_reported,
  committee_amendment_reported, hearing_exchange_reported, reported_position, etc.

## position_category (fine) and stance (coarse)
| position_category | stance |
|---|---|
| favors_stronger_force, critical_admin_too_weak | hawk |
| favors_force_as_taken, supports_admin_unspecified, favors_force_conditional | supports_admin |
| opposes_force_prefers_diplomacy, opposes_force_favors_withdrawal, favors_limits_on_force | dove |
| procedural_war_powers, no_clear_position | unclear |
The first seven are the FRUS pilot's codes; the last three of the dove/unclear rows were
added for post-1973 debates about limits and War Powers procedure.
`stance` matches the pilot's `force_stance`. Votes and bills: see 02 and 03.

## Sentiment rows
Passages discussing what lawmakers (named or collective) think or will think about force:
`anticipated_or_actual`, `direction` (pressure_for_more_force, pressure_for_restraint,
support_for_admin, mixed, unclear), speakers, lawmakers discussed, verbatim quote.

## Verification
`csp/records.py` normalizes quotes (curly quotes, dashes, whitespace, case) and checks the
quote is a substring of the saved source text; result in `quote_verified`. All 51 CQ (42 position, 9 sentiment) and 5
newspaper quotes with text verified on 2026-12-05.
