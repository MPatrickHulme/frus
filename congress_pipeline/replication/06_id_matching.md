# Lawmaker ID matching (`csp/ids.py`)

* Universe: Voteview `HSall_members.csv` rows with chamber House or Senate.
* Congress on a date: n = (year - 1789)//2 + 1, minus 1 in odd years before the new
  Congress starts (Mar 4 through 1933, Jan 3 from 1935).
* Roll calls: ICPSR given by Voteview; name/party/state/bioguide looked up for that Congress.
* Bills: bioguide from congress.gov joined to HSall_members for that Congress.
* Text: drop titles (Sen., Rep., Jr...), take last token as surname, restrict to the sitting
  Congress (and chamber when the text gives it). If several candidates: state, then first
  name prefix. `match_method` = exact / surname+state / surname_unique / ambiguous / none;
  ambiguous and none rows are flagged uncertain with the candidate list.
* Note: ICPSR 99369 is Strom Thurmond (post-switch ID), not a president; presidents are
  identified by chamber == President in HSall_members.

## Matching audit (2026-12-06)

Files: project files `congress_pipeline/audit/` (samples with hand judgments, flag lists, scripts).

### 1. Hearing speaker matches (precision)
* Random sample of 210 matched lawmaker turns, stratified by match route (exact member title 30,
  exact "Mr." label 50, OCR-fuzzy 50, ambiguous surname narrowed by hearing evidence 40, "The Chairman" 40),
  each judged against the transcript (label, speech, committee roster, date): 201 correct, 5 uncertain, 4 wrong.
* Weighted by the size of each route (1.03M turns), precision is 96.1% (uncertain counted wrong) to
  97.8% (uncertain counted right).
* The 4 errors are witnesses who share a surname with a sitting member ("Mr. WOOLSEY" = R. James Woolsey matched
  to Lynn Woolsey; "Mr. COLE" in 2003; a garbled "Mr. SPBNcE" matched to Floyd Spence; "Mr. SMITH" 1913
  propagated to Ellison Smith). The matcher has no gender or roster-of-witnesses information to rule these out.
  `hearing_sample_judged.csv`.

### 2. Witness text inside lawmaker turns (fixed: parser v2.2)
* v2.1 split turns only at member titles, "Mr./Mrs." labels and "The CHAIRMAN.". A witness label such as
  "Secretary RUSK.", "General WHEELER." or "Dr. FOSTER." did not end the lawmaker's turn, so the witness's answer
  was attributed to the lawmaker. Scanning every turn for an embedded speaker label (title + surname in capitals +
  period, `own_text.py`): 22.6% of lawmaker turns contained one, carrying 25.4% of lawmaker-turn characters.
  98% of the embedded labels sat at the start of a line. In a check of 40 random cuts, 39 were a real change of
  speaker (the 40th was the same member's label behind a quotation mark).
* Fix (`hearing_parse_turns_v2.py`, v2.2): such labels, and member labels behind OCR junk ("-- Chairman PROXMIRE."),
  are boundary-only marks. They end the previous turn and open no lawmaker turn. ICPSR matching is unchanged.
* Effect on all hearings: lawmaker turns 1,183,748 -> 1,183,677; share matched to one ICPSR 92.0% (unchanged);
  lawmaker-turn characters 1.075B -> 0.794B (-26%). Residual embedded labels after the fix: 0.3% of turns,
  0.4% of characters (first 400k turns). Turn counts per lawmaker barely move; character counts and any text-based
  coding of hearing turns do.

### 3. Other sources (automatic checks against Voteview, `scripts/match_audit_sources.py`)
| Source | Matched rows | Checks | Rows failing | Real errors |
|---|---|---|---|---|
| CQ Almanac statements | 28,066 | surname in name string; seated in that Congress (+-1); printed party; printed state | 39 | 10 (fixed 9) |
| FRUS positions | 1,554 | surname; seated; reported party; reported chamber | 1 | 0 (Riegle switched party in 1973) |
| Committee-report signers | 1,503 | surname in the view's text; seated; chamber | 2 | 0 (Stafford moved House -> Senate in 1971) |
| Bill cosponsors (ProQuest) | 31,012 | bioguide -> ICPSR crosswalk; surname; seated | 189 | 0 (all are members with two ICPSR codes after a party switch: Thurmond, Shelby, Sinema...) |
* Hand check of 40 random matched rows per source (`*_sample.csv`): CQ 40/40, FRUS 40/40 and report signers 40/40
  name the right sitting member.
* CQ: most failing rows are CQ's party letter attached to the wrong name by the parser; the member is right.
  Real errors: "Robert C. Byrd, D-Va." (CQ misprint for W.Va., 9 rows, matched to Harry F. Byrd) and one 1976
  mention of Gerald R. Ford matched to William D. Ford. Fix in `cq_parse_statements.py`: when the printed first
  initial fits none of the matched member's given names and exactly one same-surname member of that Congress fits
  it, take that member (`match_method = surname+given_state_misprint`). It changed exactly the 9 Byrd rows.
  The Ford row stays (Ford was President then; no sitting member fits).
* Unmatched rows left blank, not guessed: CQ 236 (214 none, 22 ambiguous); report signers 127 ambiguous;
  cosponsors 173 without ICPSR (25 bioguide IDs not in Voteview).

### 4. Crisis-hearing link relevance (`hearing_relevance.py`)
* Random sample of 40 links per class, judged from title, committee, date vs crisis window and the passage with the
  most force terms around a crisis mention. Y = about this crisis; P = same conflict, an adjacent episode, or the
  crisis is one topic among several; N = not about it.

| Class | Y | P | N |
|---|---|---|---|
| core | 25 | 12 | 3 |
| related | 8 | 23 | 9 |
| peripheral | 2 | 10 | 28 |
* So core is 93% Y-or-P, related 78%, and peripheral is 70% N. The ordering holds; "related" is mostly the same
  war in a general hearing (appropriations, foreign aid, posture), and "peripheral" still holds a few real hearings
  with little extracted text (a 1981 El Salvador briefing, the 1914 Mexico intervention hearing).
* Fixes from the sample: the off-topic rule now uses the full committee too (a "Subcommittee on National Security"
  of Financial Services or Banking is off-topic), the no-text rule applies the off-topic check, Public Buildings,
  Pensions, Indian Affairs, Claims and Financial Services join the off-topic list, and 22 commission hearings
  (US-China Economic and Security Review Commission, Commission on Wartime Contracting, Merchant Marine Commission)
  are labelled `not_congressional`. New totals: 1,111 core, 732 related, 1,363 peripheral, 356 no text,
  22 not congressional.
* Two-place queries with a great-power second term (303 "Afghanistan Soviet", 471 "Ukraine Russia", 415 "Taiwan China")
  counted every Soviet/Russia/China mention as a crisis mention. The second term is now ignored when it is Soviet,
  Russia(n), China/Chinese or Communist(s): 15 core links became related and 7 related became peripheral (17 queries).
  `rel_sample_judged.csv`.

## Unpublished hearings 1969-84 (2026-12-06)
Typed transcripts need a normaliser before parser v2.2 (numbered lines, colon labels read by OCR as s/i/t). Senate
"Mr./Mrs./Ms." labels are dropped as witnesses/staff. Chair turns: "X presiding" (unique member) else the dominant
resolved chair of that (sub)committee and Congress (>=75%). Shared surnames: dominant resolution in the same parent
committee and year (>=90%, >=3 turns). Lawmaker turns matched 93.8% (parser alone 74.9%); 46-turn hand check all plausible.
Script: scripts/unpub_hearings_add.py; README in project files hearings_all/unpublished/.
