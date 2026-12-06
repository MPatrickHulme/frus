# Replication package: per-crisis congressional sentiment pipeline

Built 2026-12-05. Code: `congress_pipeline/` on branch `claude/project-thread-pgbkdc`
of github.com/MPatrickHulme/frus (copy: `pipeline_code.tgz`). Outputs:
`<crisno>_lawmaker_positions.csv`, `<crisno>_sentiment_log.csv`.

## Documents in this folder
| file | covers |
|---|---|
| 01_sources_and_access.md | every source, how it was reached, access dates, coverage limits |
| 02_rollcalls.md | vote selection (reused 07_aux method), additions, member expansion, stance rule incl. presidential-position fallback |
| 03_bills.md | congress.gov bill search, keyword patterns, direction coding |
| 04_text_sources.md | CQ, newspapers, hearings: search queries, retrieval, OCR, extraction |
| 05_coding_brief.md | position categories, stance mapping, extraction rules, who/what coded, quote verification |
| 06_id_matching.md | name to ICPSR/bioguide rules |
| 07_collapsing_by_lawmaker.md | one row per lawmaker per crisis, and overall |
| search_log.csv | every database search run, with date, query and hit count |
| ../keywords/*.csv | crisis keyword patterns, hand-coded vote additions, bill directions |
| ../extracts/*.json | every text extraction (lawmaker rows + sentiment rows with quotes) |

## Run order
1. Environment: Python 3.11+, pandas, requests; tesseract-ocr 5.x for scanned newspapers.
2. `export CSUMF_DIR=/path/to/CSUMF_WARS_RELEASE` (needs `07_aux/vote_data_v3.csv`,
   `07_aux/War_votes_USABLE.csv`, `08_inputs/HSall_members.csv`) and
   `export CSUMF_CRISES=/path/to/CSUMF_Crises_v2.csv`.
3. `export CONGRESS_API_KEY=<your api.data.gov key>` (never committed; the code also
   reads an untracked `data/.congress_key`).
4. Text sources (subscription): for each crisis, run the searches in `search_log.csv`,
   save each document's text to `data/raw/<family>/<source_id>.txt` (scanned pages:
   OCR per 04_text_sources.md), and write `extracts/<crisno>_<family>_<source_id>.json`
   per 05_coding_brief.md. The committed extracts reproduce the published rows; the raw
   text is not redistributed (copyright) but is re-obtainable from the source IDs.
5. `python -m csp.run <crisno> [...]` (add `--merge-frus POS SENT` to fold in FRUS rows).
   Voteview and congress.gov files download and cache under `data/` automatically.
6. Every text row's quote is re-checked against the saved text (`quote_verified`).

## Status at 2026-12-05
* Roll calls: all 49 crises with tagged votes.
* CQ, newspapers, bills, FRUS: test crises 196 (Cuban Missiles) and 10104 (Lebanon 1983).
* Hearings: not yet extracted (pilot's ProQuest Congressional list is the document set).
* Newspapers held at the two pilot crises by Michael's decision (2026-12-05).

### CQ Almanac, all crises (no stance coding)
1. `python scripts_cq_queries.py` writes data/cq_scan/queries.json
2. Run the searches and fetch articles in Chrome (see 04_text_sources.md), producing cq_bundle_all.json
3. `python -I scripts/cq_build_tables.py data/cq_scan/in/cq_bundle_all.json data/cq_scan`
4. `python scripts/cq_parse_statements.py data/cq_scan`
5. `python scripts/cq_lawmaker_table.py data/cq_scan`

### Hearings, all crises (no stance coding)
1. `python scripts/hearing_queries.py` writes data/hearing_scan/queries.json (pre-1945 terms: queries_pre1945.json)
2. In Chrome on a signed-in congressional.proquest.com results page, run the search and worker code in
   `scripts/hearing_browser_extract.js` (search -> HPARTS -> HWORKER+HMOVER per tab -> HEXPORTER per new tab);
   save hearing_search_all.json, hearing_search_pre1945.json and hearing_text_c00..c19.jsonl.gz to data/hearing_scan/in/
3. `python scripts/hearing_build_text.py`
4. `python scripts/hearing_parse_turns.py`
5. `python scripts/hearing_lawmaker_table.py`
Outputs are copied to project files congress_pipeline/hearings_all/ (hearing text split in 4 gzip parts).

### Bills (ProQuest Congressional, all crises)
1. In Chrome on congressional.proquest.com: scripts/pq_bills_browser.js (BQ built from hearing queries), export pq_bills_all.json.
2. `python3 scripts/pq_bills_build.py` -> data/pq_bills/pq_bill_crisis_measures.csv, pq_bill_lawmaker_crisis.csv, pq_bill_search_log_rows.csv.
### Bills (congress.gov, 1973+, adds cosponsors)
1. `python3 scripts/bills_all.py list` (page cache in data/congressgov/pages; key in data/.congress_key, never committed)
2. `python3 scripts/bills_all.py build` (patterns: keywords/bill_patterns_all.csv)
### Committee reports
1. Chrome: scripts/report_browser.js (search + pdf.js extraction) -> pq_reports_search.json, report_text_c00..03.jsonl.gz
2. Build links/search log (inline in commit c2d3c58 notes; pq_report_crisis_links.csv), then `python3 scripts/report_build.py`.
### Roll-call candidates
`python3 scripts/votes_candidates_all.py`
