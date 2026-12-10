# PSUMF: Presidential Support for the Use of Military Force (v1b, 2026-12-10)

PSUMF is the presidential companion to CSUMF. CSUMF covers Congress only, so the presidents' statements live in these separate files. Each row is one presidential statement × one crisis (or war). The columns are **exactly** those of the final CSUMF files (final_20261210b), in the same order. The build checks the headers byte for byte against copies of the CSUMF headers.

| File | Rows | Columns | Units |
|---|---|---|---|
| PSUMF_crises_full.csv.gz | 13,111 | 153 (= CSUMF_crises_full) | 186 crises |
| PSUMF_crises_analysis.csv.gz | 13,046 | 152 (= CSUMF_crises_analysis) | 186 crises |
| PSUMF_wars_full.csv.gz | 7,821 | 137 (= CSUMF_wars_full) | 7 wars |
| PSUMF_wars_analysis.csv.gz | 7,772 | 136 (= CSUMF_wars_analysis) | 7 wars |

Other files:
- `PSUMF_<set>_dedupe_map.csv.gz`: each dropped row and the row that was kept in its place.
- `PSUMF_<set>_excluded_not_sitting.csv`: rows removed because the speaker was not the sitting president.
- `PSUMF_<set>_build_log.json`: counts, checksums of every input, and the verification results.

## Sources (v1: what was already coded)

| setting | source_collection | What a row holds | Crises (analysis) | Wars (analysis) |
|---|---|---|---|---|
| public | American Presidency Project (UCSB) | Excerpt of a UCSB document around the crisis terms. Covers speeches, news conferences, interviews, messages, letters, press briefings and White House statements. | 7,552 | 4,020 |
| private | Foreign Relations of the United States | FRUS documents that involve the sitting President, in three kinds: his own letters and memos; his turns in meeting and call transcripts; and sentences where officials report what he said or decided (third person). | 5,494 | 3,752 |

Labels come from the existing runs and nothing was re-coded:
- **Tripartite and 8-item labels:** Grok, Luna and Gemini, with the same CSUMF instruments. The FRUS rows use the `pres_private` prompt family; the UCSB rows use the CSUMF statement prompts.
- **Opus tiebreak:** applied to three-way splits.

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

1. **P1, not the sitting president (PSUMF rule):** 274 crisis rows and 176 war rows were removed. UCSB files candidates' and vice presidents' documents under the later presidency. Examples: Kennedy and Nixon in the 1960 campaign; Obama in 2007–08; Biden as senator, vice president and candidate. This is the presidential analogue of CSUMF's service-date drop. The rows are listed in `*_excluded_not_sitting.csv`.
2. **CSUMF cell rules:**
   - F3 combat_status;
   - F4 8-item ensemble;
   - F5 crisis end dates from CSUMF_Crises_v2 (14 crisis rows changed);
   - F7 ftfy and T1 text repair (no changes).
3. **Dedupe:** CSUMF's `medium_dedupe_v4.py`, run unchanged, with the PSUMF crosswalk.
   - **Copy within source:** same speaker, crisis and date, with the same text, or the same opening that is at least 70% contained in the other row.
   - **Copy of a higher-priority source:** the UCSB text and FRUS letters by the President share a pool, and UCSB has priority. A FRUS letter that UCSB also publishes (19 rows) is therefore a copy of the public text and leaves the analysis file.
   - Then F10 `near_date_copy_1d` and E1 empty text.
   - Dropped from analysis: crises 65 rows, wars 49.
4. **Tiebreak columns:** these follow the CSUMF definitions.
   - `tri_split_kind`: split3 means three different labels; one_rel means exactly one model found a stance.
   - `ensemble_tb3_*`: Opus on split3 rows. This is complete.
   - `ensemble_tb_*`: Opus on split3 + one_rel rows, as in CSUMF. Complete in v1b: the one_rel rows were coded on 2026-12-10 for $3.48. That covers 968 new FRUS answers plus 1,547 UCSB labels reused from the Dec 9 round-2 pass; the 2 unparsed rows fall back to the 2-of-3 label. Labels: `inputs/psumf_opus_one_labels_20261210.csv` (env TB_ONE_LABELS).
5. **Flags:**
   - `multi_crisis_stance`: about 330 crisis rows and 174 war rows (exact counts in the build logs). One UCSB document often covers overlapping crises.
   - `pre_trigger`: 2,235 crisis rows.
   - `near_date_copy_3d`: 1 row.
   - `date_precision`: day.

## Known limits

- **UCSB rows are excerpts:** the windows around the crisis terms, joined with "[...]". They are not whole documents.
- **Shorter lead-in on the public side:** UCSB was harvested from 60 days before a crisis starts. CSUMF and FRUS use 90 days.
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
TB_ONE_LABELS=congress_pipeline/psumf/inputs/psumf_opus_one_labels_20261210.csv python3 congress_pipeline/psumf/psumf_build.py OUTDIR
```

Inputs are named, with their sha256, in the build logs. The build is deterministic: the gzip timestamp is set to 0 and rows are sorted by unit, date and uid.
