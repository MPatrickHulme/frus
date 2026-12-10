# PSUMF: Presidential Support for the Use of Military Force (release PSUMF_20261210b, 2026-12-10)

PSUMF is the presidential companion to CSUMF. CSUMF covers Congress only, so the presidents' statements live in these separate files. Each row is one presidential statement × one crisis (or war). The columns are **exactly** those of the final CSUMF files (final_20261210b), in the same order. The build checks the headers byte for byte against copies of the CSUMF headers.

| File | Rows | Columns | Units |
|---|---|---|---|
| PSUMF_crises_full.csv.gz | 30,379 | 153 (= CSUMF_crises_full) | 262 of 263 crises |
| PSUMF_crises_analysis.csv.gz | 30,306 | 152 (= CSUMF_crises_analysis) | 262 of 263 crises |
| PSUMF_wars_full.csv.gz | 7,821 | 137 (= CSUMF_wars_full) | 7 wars |
| PSUMF_wars_analysis.csv.gz | 7,772 | 136 (= CSUMF_wars_analysis) | 7 wars |

Other files:
- `PSUMF_<set>_dedupe_map.csv.gz`: each dropped row and the row that was kept in its place.
- `PSUMF_<set>_excluded_not_sitting.csv`: rows removed because the speaker was not the sitting president.
- `PSUMF_<set>_build_log.json`: counts, checksums of every input, and the verification results.

## Sources

| setting | source_collection | What a row holds | Crises (analysis) | Wars (analysis) |
|---|---|---|---|---|
| public | American Presidency Project (UCSB) | Excerpt of a UCSB document around the crisis terms. Covers speeches, news conferences, interviews, messages, letters, press briefings and White House statements. | 24,812 (255 crises) | 4,020 |
| private | Foreign Relations of the United States | FRUS documents that involve the sitting President, in three kinds: his own letters and memos; his turns in meeting and call transcripts; and sentences where officials report what he said or decided (third person). | 5,494 (134 crises) | 3,752 |

Labels:
- **Tripartite and 8-item labels:** Grok, Luna and Gemini, with the same CSUMF instruments. The FRUS rows use the `pres_private` prompt family; the UCSB rows use the CSUMF statement prompts (family `pres`, prompt v3).
- **Opus tiebreak (claude-opus-5-5):** on three-way splits and one-model-only stances, as in CSUMF.

**What changed from PSUMF_20261210 (v1):**
1. **UCSB coverage gap filled.** The Dec 8 all-crises build kept a UCSB document only if it matched the crisis's FRUS topic regex or, failing that, a CQ query phrase, and skipped crises with neither; most post-1980s crises lost nearly every document. The harvest itself had been searched with each crisis's CSUMF Terms (stems as wildcards; hand lists only for the 72 crises without CSUMF Terms). `psumf_ucsb_gap_build.py` rebuilt every harvested document with those same terms and the same rules (focus excerpt ≤ 6,000 characters, ≥ 100 characters, inside the window, sitting president): 13,678 statements in 78 crises that had no UCSB row and 3,590 more in 57 crises that had some. They were coded on 2026-12-10 with the same prompts as the existing UCSB rows (checked against the request file of the Dec 8 run): three models tri + 8-item, then Opus on 180 split3 and 2,560 one_rel units. Cost about $45 + $11 (Opus measured, three models estimated), within Michael's typed caps of $110 and $30. Grok: 5 units have no answer (xAI left them stuck) and count as irrelevant under the CSUMF rule; Gemini has 3 parse errors.
2. **Opus on one-model-only stances** (one_rel) for the v1 rows: $3.48, 2026-12-10 (`inputs/psumf_opus_one_labels_20261210.csv`).
3. **Three-way-split rule fixed to CSUMF's** (final_20261210b `tb_assemble.kinds`): split3 = the three labels all differ, *irrelevant included*. v1 required three different stances, so support/oppose/irrelevant rows got no Opus label. Every split3 row now has one (crises 351, wars 134).
Old rows' labels are otherwise unchanged; 13 old rows changed `multi_crisis_stance` because the same text now appears in more crises.

## How the CSUMF columns are filled for a president

| Column(s) | PSUMF value |
|---|---|
| `speaker_id`, `icpsr`, `bioname` | Voteview president code (`icpsr:99886` … `icpsr:99913`) and Voteview bioname. The president is chosen by date: whoever held office that day (`psumf_presidents.csv`). |
| `lawmaker` | Common name (e.g. "Lyndon B. Johnson"). |
| `orig_bioname` | The source's own speaker label (e.g. "President Johnson", "William J. Clinton"). |
| `state` / `chamber` / `leadership` | `USA` / `P` / `President` |
| `party` | Voteview party (D/R). |
| `district`, `fp_elite`, `cmte_*` | Blank (not applicable). |
| `setting` | `public` (UCSB) or `private` (FRUS). This is the public/private flag. |
| `voice` | `own words`, `third person` (FRUS officials' accounts; UCSB digests and pool reports), or **`spokesperson`**, a PSUMF-only value for press-secretary briefings and White House or NSC statements. |
| `medium_group` | `President` |
| `medium` (UCSB) | From the UCSB document title: Address · Remarks · Press conference or interview · Written statement, letter or message · White House press briefing or statement · White House digest or pool report · Social media post · Other presidential document. |
| `medium` (FRUS) | Presidential letter or memorandum (FRUS) · Presidential meeting or call remarks (FRUS) · Government record of the President (FRUS). |
| `medium_short` | Presidential public statement · Presidential private letter or memorandum · Presidential private remarks · Executive branch record (the last is the same label CSUMF uses for FRUS third-person records). |
| `source_doc_id`, `source_url` | `app-<node>` with its presidency.ucsb.edu URL, or the FRUS document id with its history.state.gov URL. |
| `source_access` | `public` (both sources are open). |
| Congress-only flags (`junk_caption`, `witness_suspect`, `is_retweet`, `record_inside`, `cp_matches_post22_terms`, `icpsr_proposed`, `orig_icpsr`, `speaker_check`) and `recheck_*` | Present and blank. |

## Rules (CSUMF's where they exist)

1. **P1, not the sitting president (PSUMF rule):** 274 crisis rows and 176 war rows were removed. UCSB files candidates' and vice presidents' documents under the later presidency. Examples: Kennedy and Nixon in the 1960 campaign; Obama in 2007–08; Biden as senator, vice president and candidate. This is the presidential analogue of CSUMF's service-date drop. The rows are listed in `*_excluded_not_sitting.csv`. The gap build applied the same rule before coding and left out 576 more UCSB documents (`replication/inputs_gap/gap_excluded_not_sitting.csv`).
2. **CSUMF cell rules:**
   - F3 combat_status;
   - F4 8-item ensemble;
   - F5 crisis end dates from CSUMF_Crises_v2 (1,024 crisis rows: the live crises 20039 and 20040 end 2026-12-08, as in CSUMF);
   - F7 ftfy and T1 text repair (no changes).
3. **Dedupe:** CSUMF's `medium_dedupe_v4.py`, run unchanged, with the PSUMF crosswalk.
   - **Copy within source:** same speaker, crisis and date, with the same text, or the same opening that is at least 70% contained in the other row.
   - **Copy of a higher-priority source:** the UCSB text and FRUS letters by the President share a pool, and UCSB has priority. A FRUS letter that UCSB also publishes (19 rows) is therefore a copy of the public text and leaves the analysis file.
   - Then F10 `near_date_copy_1d` and E1 empty text.
   - Dropped from analysis: crises 73 rows (58 within source, 11 higher-priority copies, 4 near-date copies), wars 49.
4. **Tiebreak columns:** these follow the CSUMF definitions.
   - `tri_split_kind`: split3 means three different labels; one_rel means exactly one model found a stance.
   - `ensemble_tb3_*`: Opus on split3 rows. This is complete.
   - `ensemble_tb_*`: Opus on split3 + one_rel rows, as in CSUMF. Crises: 351 split3 + 4,296 one_rel rows with Opus; 3 one_rel rows have no parsable Opus answer and keep the 2-of-3 label. Wars: 134 + 776, complete.
5. **Flags:**
   - `multi_crisis_stance`: 1,121 crisis rows (771 in 2 crises, 350 in 3+) and 174 war rows. One UCSB document often covers overlapping crises.
   - `pre_trigger`: 8,503 crisis rows (crises 20001+, 90-day lead-in).
   - `near_date_copy_3d`: 2 rows.
   - `date_precision`: day.

## Known limits

- **UCSB rows are excerpts:** the windows around the crisis terms, joined with "[...]". They are not whole documents.
- **Shorter lead-in on the public side:** UCSB was harvested from 60 days before a crisis starts. CSUMF and FRUS use 90 days.
- **One crisis has no rows:** 10115 Suriname (1983): no UCSB match and no FRUS volume.
- **2 old UCSB rows have no tripartite labels** (140:app-231918, 10106:app-275922; never coded in the Dec 8 run): blank ensemble.
- **Recent crises are mostly pool reports and press briefings** (Trump 2025-26, Biden): filter on `voice` for the President's own words.
- **Grok served model:** the runs request grok-4-fast-non-reasoning; xAI reports grok-4.3 (Dec 8 and Dec 10 alike).
- **Thin war coverage in UCSB:**
  - WWII public rows stop on 1945-01-06 (Truman's 1945 statements are missing).
  - Korea has 165 public rows.
- **FRUS ends at about 1980:** there are no private rows after Carter, apart from 17 Reagan rows.
- **Old annual FRUS volumes** (1931 and earlier) carry off-topic documents. The models code them irrelevant.
- **Press-briefing rows** are the White House speaking, not the President. Filter on `voice != 'spokesperson'` for his own words only.

## Rebuild

From the repository root, on branch `claude/project-thread-4qe9je`:

```
pip install pandas ftfy
# 1. UCSB gap units (needs the Mac's crisis_lut.csv: env CRISIS_LUT)
python3 congress_pipeline/psumf/psumf_ucsb_gap_build.py GAPDIR
# 2. their labels (results of the Mac run, gap_kit/psumf_gap_batch.py; copies in replication/inputs_gap/)
python3 congress_pipeline/psumf/psumf_gap_labels.py RESULTS_DIR GAPDIR apg,apc
# 3. PSUMF
TB_ONE_LABELS=congress_pipeline/psumf/inputs/psumf_opus_one_labels_20261210.csv \
PUBLIC_EXTRA_CRISES=GAPDIR/Presidents_public_gap_crises_wide.csv.gz SIDE_EXTRA_CRISES=GAPDIR/gap_sidecar.csv.gz \
python3 congress_pipeline/psumf/psumf_build.py OUTDIR
```

Inputs are named, with their sha256, in the build logs. The build is deterministic: the gzip timestamp is set to 0 and rows are sorted by unit, date and uid.
