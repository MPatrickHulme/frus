# Roll calls

## Which votes
1. **Reused set.** All votes in `07_aux/vote_data_v3.csv` with a `crisno` (360 votes, 49 crises;
   155 rows with `crisno = NONE` are not attached to any crisis). These come from Michael's
   2026 expansion: 24 era agents swept all 113,512 Voteview roll calls; an independent verifier
   re-derived each For/Against-force coding (515 KEEP, 129 KEEP_CORRECTED, 127 DROP); dates and
   tallies were overwritten from Voteview. `Against or For Force?` = F if Yea supports using or
   continuing force, A if Yea restricts it; tabling/recommittal flip the sign.
2. **Additions** (`keywords/added_votes.csv`, status `proposed` until Michael confirms).
   `votes.candidate_votes(crisis, patterns)` searches Voteview descriptions (`dtl_desc`,
   `vote_desc`, `vote_question`, `bill_number`) for every roll call dated from crisis start
   minus 60 days to end plus 60 days, using the crisis keyword patterns. Each hit was read and
   kept only if it is about authorizing, funding, limiting or ending force in that crisis.
   2026-12-05 searches: 196 `cuba|cuban|reserv|soviet|missile|castro` (7 hits, 4 added);
   10104 `lebanon|beirut|marines|war powers|multinational` (16 hits, 3 added).

## Member rows
For each vote, every member with cast_code 1-6 or 7-9 becomes a row (cast_code 0 = not
seated, dropped; the president's Voteview position row is used for coding, not output).
* Yea = cast 1-3, Nay = 4-6, otherwise `abstained`.
* `position_category`: voted_for_force if (Yea and F) or (Nay and A), else voted_against_force.

## Stance rule
1. If the vote is hand-coded in `added_votes.csv`: `yea_stance` / `nay_stance`.
2. Else if Voteview records the president's position on the roll call: member on the same side
   = supports_admin; on the other side = hawk if their vote was pro-force, dove if anti-force.
3. **Fallback (no presidential position; ~51% of rows across 49 crises):** pro-force =
   supports_admin, anti-force = dove. Flagged `uncertain`, note `stance via guess_no_president_position`.
4. Abstentions = unclear.

Known misread: members who voted against a measure as too weak (Prouty, S.J.Res. 230, 1962)
come out dove; reconcile with text rows for the same lawmaker.
