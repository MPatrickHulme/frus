# PSUMF: candidate added sources, size and cost (2026-12-10)

Coding cost is the per-unit rate of the FRUS-president run: about $50–55 for 9,340 units, all three models, tri + 8-item + Opus on splits, or **about $0.006 per unit**. Sizes marked ~ are estimates; the first step of any source is a free count (no API spend). Nothing here is coded without Michael's typed OK with an amount.

| # | Source | What it adds | Access | Est. size (units) | Est. coding cost | Notes |
|---|---|---|---|---|---|---|
| 0 | **Finish the Opus tiebreak on v1** (one_rel rows) | Makes `ensemble_tb_*` complete as in CSUMF (`tb3` is already complete) | none needed | 2,515 rows (1,739 crises + 776 wars) | **~$15–20** (Opus only) | Smallest step; brings PSUMF to the same label standard as CSUMF |
| 1 | Presidential library memcons, telcons, meeting notes | President's own words in private, **after FRUS ends** (Reagan to Obama) and gaps before | Text already collected: NARA bulk (14 libraries), LBJ, JFK, Nixon, Ford, Carter, Clinton, Bush 43, Obama web text; Bush 41 and Reagan partly | ~20k–60k units after a crisis-window + memcon/telcon + "The President" filter | ~$120–360 if units are cut by rule (as FRUS was); ~$100+ more if an LLM extraction step is needed first | Largest gain. OCR quality varies; FRUS duplicates need a dedupe step (Truman pilot found overlap). Run a free count first |
| 2 | White House tapes (Miller Center transcripts; Kennedy, Johnson, Nixon) | President's own words in meetings and calls | Browser only; Miller Center text is licensed (CSUMF marks it `licensed`) | ~2k–5k president turns in crisis windows | ~$15–30 | CMC tapes already parsed for Congress (cmc_pilot); same parser can take the President's turns |
| 3 | GovInfo Public Papers of the Presidents / Weekly and Daily Compilation | Full documents instead of UCSB excerpts; a check on UCSB | Public domain, reachable from the container | Mostly the same documents as UCSB | ~$0–5 (only documents UCSB lacks) | Low priority: UCSB is built from the Public Papers. Useful mainly for full text and for the 60- to 90-day lead-in gap |
| 4 | UCSB lead-in and gaps | Days 90 to 60 before each crisis; Truman 1945 (WWII); Korea | Chrome only (presidency.ucsb.edu) | ~1k–2k documents | ~$5–10 | Same harvest scripts (presidency_project/replication) |

Recommended order: 0 → free count for 1 and 2 → decide amounts.
