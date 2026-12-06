# Text sources: CQ, newspapers, hearings

All subscription access was through Michael's own signed-in browser (Claude in Chrome).
Raw text is saved to `data/raw/<family>/<source_id>.txt` (not committed) and is what
quotes are verified against.

## CQ Almanac
* Search box on library.cqpress.com/cqalmanac (full-text, relevance-ranked); queries in
  `search_log.csv`. Selection: the Almanac's main write-up of the crisis's congressional
  action (highest-hit article whose title names the crisis).
* Retrieval: `document.php?id=<cqal id>`; page innerText from "An article from CQ Almanac"
  onward. Limit: at most 50,000 characters per read (Lebanon 1983 article truncated at
  ~50k of ~70k; the remainder, covering Oct-Dec 1983, was not coded).

## Newspapers (ProQuest Historical Newspapers, NYT)
* Advanced search, query text:
  `(Cuba OR Cuban) AND (Senator OR Representative OR Congressman) AND pd(19621016-19621120)`
  (366 hits, relevance-sorted). Pattern for other crises: `(<crisis terms>) AND (Senator OR
  Representative OR Congressman) AND pd(<start>-<end>)`.
* Sampling: pilot crises only (Michael, 2026-12-05). Articles read in relevance order;
  selected when the headline/snippet indicates named lawmakers' reactions.
* Retrieval: the docview page embeds pdf.js. The page image (no OCR text layer) is rendered
  in-browser at ~2.2x (756 x 2172 px for a one-column article), converted to grayscale JPEG
  (quality 0.75), moved in 48,000-character base64 chunks, reassembled (`csp/bridge.py`),
  and OCR'd with `tesseract <img> <out> -l eng` (tesseract 5.3.4). OCR text is the source
  of record for quote verification; quotes were chosen from clean OCR spans.

## Hearings (ProQuest Congressional)
* Document set: `cmc_pilot/cmc_congress_hearings_resolutions.csv` (pilot query: Cuba OR
  Cuban, not in full text, Jul 1962 to Jun 1963).
* Retrieval: Michael downloaded the hearing PDFs from ProQuest Congressional into his
  Dropbox Downloads folder; the session staged them from there (2026-12-05).
* Text: `pdftotext -layout <pdf> data/raw/hearing/<id>.txt` (the PDFs carry a noisy OCR
  text layer; no re-OCR). Turns are split on all-caps speaker labels (`SENATOR X.`,
  `CHAIRMAN RUSSELL.`); inline labels inside a turn (e.g. `Senator HUMPHREY.`) are
  attributed by hand and flagged in uncertainty_note.
* Coding: each senator's questions and statements in the hearing give at most one
  position row per lawmaker per hearing (dominant position across the session), with
  contact_type `hearing_testimony` (witness) or `hearing_question` (committee member).
  Positions inferred only from the direction of questioning are uncertain=True.
  Quotes are short spans chosen to avoid OCR errors and page breaks so they verify.
* Done: HRG-1962-FOR-0008 "Situation in Cuba" (joint SFRC/SASC, Sept 17, 1962, 121 pp):
  16 positions, 5 sentiment rows, 21/21 quotes verified. Extract:
  `extracts/196_hearing_hrg-1962-for-0008.json`.
* Done: Executive Sessions of the SFRC, Historical Series vol. XIV (1962, pub. 1986),
  Google Books scan in Michael's Downloads ("1962 SFRC Exec Sessions Cuba.pdf"); text via
  `pdftotext` (no -layout; the layout mode garbles the library watermark). Coded sessions
  Sept 5 (world situation briefing), Sept 11 (UN), Sept 17 (deleted portions of the
  public hearing; nothing new), Sept 19 (joint mark-up of S.J.Res. 230), Oct 10 (Berlin
  resolution, Cuba references): 24 positions, 5 sentiment rows, 29/29 quotes verified.
  Extract `extracts/196_hearing_sfrc-exec-1962-cuba.json`. Rows carry the session date.
* HRG-1962-SAS-0063 (Sept 19 mark-up transcript, Ward & Paul) duplicates the Sept 19
  session in the SFRC volume; text saved but not coded, to avoid double counting.
* Done: HRG-1962-ASH-0035 House Armed Services on H.J.Res. 876 (Reserve call-up), Sept
  13-14, 1962. The PDF text layer is unusable, so pages were rendered with
  `pdftoppm -r 300 -gray` and OCR'd with tesseract; the OCR text is the verification
  base. 11 positions, 5 sentiment rows, 16/16 quotes verified (quotes are verbatim OCR,
  including OCR misspellings).
* Committee roll calls in mark-ups (e.g. the unanimous Sept 19 vote, with proxies, to report S.J.Res. 230) are kept
  in the sentiment log, not as position rows, because the floor roll call is already in
  the vote rows.
* Lebanon 1983-84 (crisis 10104): ProQuest Congressional advanced search "Lebanon OR
  Beirut", anywhere except full text, content type Hearings, years 1983-1984: 64 hits.
  12 in-window hearings on the Marines/MNF/War Powers were kept (list in search_log.csv);
  embassy-security-only, foreign-aid, budget and off-topic hits were dropped.
* Retrieval: the PDF endpoint
  `/congressional/result/congresult:pdfevent?rsId=<rsId>&pdf=<app-bin path>&uri=/app-gis/hearing/<id>`
  fetched from a signed-in ProQuest tab, saved via a blob download into Michael's Downloads
  as `<id>.lebanon.pdf` (Chrome allows one scripted download per tab, so one tab per file).
  Fetching the bare `/app-bin/...pdf` path returns an HTML page, not the PDF.
* Text: `pdftotext` (no -layout); all 12 have usable text layers (~390k words).
* Coding: four parallel Claude subagents (claude-opus-5-5), each reading its hearings in
  full under `replication/lebanon_hearing_brief.md` (one row per lawmaker per hearing;
  recorded committee votes inform rows; executive witnesses only in sentiment rows).
  All 153 position quotes and all sentiment quotes verify against the saved text.
* HRG-1983-FOR-0129 is the unedited transcript of the Nov 15, 1983 SFRC meeting that is
  also printed in HRG-1983-FOR-0035; its extract is kept in `extracts/duplicates/` and
  not merged, to avoid double counting.

## CQ Almanac, all non-pilot crises (collection + statement parsing; stance NOT coded)

Michael's instruction (2026-12-05): beyond the pilots (196, 10104), collect each source and parse lawmaker
statements, but leave stance classification for later.

* Coverage: UF's CQ Almanac Online holds volumes 1945-2010. 229 crises start 1945+ (minus pilots and Vietnam
  210/213/10121, already coded); 164 have windows overlapping 1945-2010, and 65 later ones are logged as not searched.
* Queries: `scripts_cq_queries.py` builds them (auto from crisname plus hand-written OVERRIDES, period place names
  such as Formosa, Rumania, Viet Nam). Output: `data/cq_scan/queries.json`. Multi-word queries are AND.
  19 crises returned 0 results and were re-run once with a broader term; both queries are logged.
* Search (run in Chrome, signed in through UF, 2026-12-05): POST `search.php` with action=newsearch, fulltext=<q>,
  source=some, sources[]="CQ Almanac YYYY" for each window year, sort=hitrank,d, pagesize=30. Page 1 only (top 30 by hits).
* Selection: drop roll-call PDF items; keep results with >=2 term hits (all results if fewer than 3 qualify).
  That gives 1,077 unique articles and 1,561 crisis-article links across 154 crises. 10 crises had no usable article:
  10134, 102, 108, 111, 370, 421, 452, 454, 461, 464.
* Text: `document.php?id=<id>`, element #doc_content2, with block elements joined by blank lines. The articles were
  bundled in-page into `cq_bundle_all.json` (sha256 55188f97...05fa, 57 MB) and moved via the Downloads folder.
* Tables: `scripts/cq_build_tables.py` produces cq_docs.jsonl, cq_documents.csv, cq_crisis_docs.csv,
  cq_search_results.csv (every result row with a selected flag) and search_log rows.
* Statements: `scripts/cq_parse_statements.py` is rule-based and fully deterministic, with no model involved. The rules
  are in the script header:
  - CQ's "Name (D Ind.)" and "Name, D-Neb." mentions build a per-article roster.
  - A sentence is a statement if it names a roster member and contains a quote or a speech/position verb.
  - Pronoun or quote continuations carry the previous speaker.
  - ICPSR is matched on Voteview surname + state for the almanac year's Congress, falling back to adjacent Congresses.
  - Results: 28,302 article-level rows, 98.6% matched; 214 unmatched (mostly ex-members or governors), 22 ambiguous.
  - `cq_statements_crisis.csv` (48,292 rows) joins each statement to every crisis that selected its article.
    `crisis_term_in_para` = 1 when the paragraph contains the crisis query term; 4,306 rows across 118 crises.
  - stance / position_category columns are blank.
* `scripts/cq_lawmaker_table.py` produces cq_lawmaker_crisis.csv: one row per lawmaker per crisis with counts
  (10,163 rows; 1,596 with at least one statement in a crisis-term paragraph).
* Known limits:
  - Articles are whole-year summaries, so many statements concern other topics. Filter on crisis_term_in_para
    before analysis.
  - Only the top 30 results per crisis are taken.
  - Bare surname references are matched only after a full roster mention in the same article.

### CQ Almanac, the five pilot crises (2026-12-06)
* The all-crises query list skipped 196, 10104, 210, 213 and 10121 because they had hand-coded pilot rows. The same search
  was run for them on 2026-12-06: `scripts/cq_add_pilots.py` (docstring has the in-page method). Queries: 196 Cuba (1962-63),
  10104 Lebanon (1983-84), 210 Viet Nam (1964), 213 Viet Nam (1964-65), 10121 Viet Nam (1965). "Viet Nam" is CQ's 1960s
  spelling ("Vietnam" finds 6 results in 1964 vs 20, and 1 in 1965 vs 58).
* The results page now links each hit through javascript:popupDocLink(...); the doc id is the first cell ("Select <id>").
* Same selection rule: 140 result rows, 128 crisis-article links, 99 articles (57 new, 42 already collected for other crises).
  Raw bundle data/cq_scan/in/cq_pilots_bundle.json (sha256 ca3b2d24...9808), not committed.
* Rerun of cq_parse_statements.py and cq_lawmaker_table.py: rows for all other crises are identical. 867 new article-level
  statement rows (98.9% matched to ICPSR); 560 new lawmaker-crisis rows (10104: 140, 10121: 113, 196: 132, 210: 64, 213: 111).
  Stance left blank, as for the other crises; the coded pilot rows stay in the master's pilot_ columns.
* 2011-2020 volumes: rechecked 2026-12-06 18:25 UTC. The search form lists 66 volumes (1945-2010), a search over all
  sources finds nothing after 2010, and a 2017 article opens as a preview only. Sage's landing page says 1945-2020 for the
  product, but UF's licence stops at 2010.

## Hearings, all crises (collection + speaker-turn parsing; stance NOT coded) — 2026-12-05/06

* Queries: `scripts/hearing_queries.py` -> `data/hearing_scan/queries.json` (229 crises from 1945 on: the CQ terms,
  plus H_OVERRIDES for post-2010 crises). The 29 pre-1945 crises were added later with hand-written terms in
  `queries_pre1945.json` (e.g. 'battleship Maine', 'lend-lease', 'neutrality', 'national defense').
* Search (Chrome, signed in through UF, congressional.proquest.com): POST
  `/congressional/search/advanced/advanced.advsearchbox.advsearchform` with hrg=on, field
  all-fields-except-full-text, multiDateRange=year-between over the window years; then all result pages at 100/page via
  the page's own `Base.Methods.getData` (code in `scripts/hearing_browser_extract.js`). Zero-hit searches were re-run
  once with a broader term; both are logged in search_log.csv.
* Result: 1945+ searches: 225 of 229 crises returned hearings (2,593 hearings; 2,171 with PDFs; the rest are listed
  without a PDF). Pre-1945: 17 of 29 crises returned hearings (272, all with PDFs). Links: `hearing_crisis_links.csv`
  (3,390 crisis x hearing rows). Matches are keyword + years, so some links are loose; see crisis_term_in_turn.
* Text: each PDF was opened with ProQuest's own pdf.js 4.5.136 in the browser (text layer, no re-OCR), 9-13 tabs in
  parallel, results held in IndexedDB and exported as 20 gzip JSONL chunks (sha256 in `hearing_text_exports.sha256`).
  2,443 hearings, 0 errors. `scripts/hearing_build_text.py` drops ProQuest's duplicate split PDFs (the whole-hearing
  file `_from_1_to_N.pdf` is kept when present) -> `hearing_text.jsonl` (1.89 billion characters) and
  `hearing_text_files.csv`.
* Turns: `scripts/hearing_parse_turns.py` (rules in its header). Speaker labels (Senator/Representative/Mr./Mrs./
  Chairman X., The CHAIRMAN.) start a turn; members matched to Voteview for the hearing date's Congress and the
  committee's chamber; OCR-garbled surnames fuzzy-matched only against members whose surname is spelled correctly
  elsewhere in the same hearing; Mr./Ms. labels with no member of that name are treated as witnesses and dropped.
  Result: 1,177,471 lawmaker turns in 2,358 hearings; 83.6% matched to one ICPSR (70.0% exact surname, 13.7% fuzzy),
  7.2% ambiguous, 4.9% unmatched explicit Senator/Representative labels, 4.3% unresolved "The Chairman".
* Matcher v2.1 (2026-12-06, `scripts/hearing_parse_turns_v2.py`, run with `scripts/hearing_v2_run.py` per text part, then
  `scripts/hearing_v2_swap.py`): same turn rules, better ICPSR matching. (1) "of <State>" labels mapped to postal codes
  (v1 never used the state); (2) shared surnames narrowed by given name or state next to the surname in the hearing;
  (3) hearing-level propagation of a surname's unique resolution; (4) "The Chairman" resolved from "(chairman)" /
  "Present: Chairman X" / roster lines; (5) one OCR-aware fuzzy step: label and member surnames normalised for OCR
  confusions (g/o, l/i, ii/h, rn/m, vv/w, lower-case "rr" as "it" or "ft"), candidates = members whose surname is spelled
  correctly elsewhere in the hearing; cutoff 0.75 for Senator/Representative/Chairman labels, 0.8 for visibly garbled
  "Mr." labels, exact-after-normalisation for clean "Mr." labels (often witnesses), never for Mrs./Miss/Ms.; 0.6 inside
  the label's state. v1's loose fuzzy step had matched witnesses to members (e.g. "Mr. SECORD" -> Ford, "Mr. LEGGE" ->
  Blair Lee, "Mr. ANSELL" -> Haskell, 2,766 turns); those are gone. Result: 1,113,788 lawmaker turns, 92.1% matched to one
  ICPSR (v1 83.6%). The v1 tables are kept as hearings_all/v1/hearing_lawmaker_crisis_v1.csv. Tables below are v2.1.
* `hearing_statements_crisis.csv` joins every turn to each crisis whose search returned the hearing (1,490,873 rows)
  and flags `crisis_term_in_turn` (any crisis search word of 4+ letters in the turn).
* `scripts/hearing_lawmaker_table.py` -> `hearing_lawmaker_crisis.csv`: one row per matched lawmaker per crisis
  (v2.1: 15,333 rows; 2,935 lawmakers; 191 crises; 8,381 rows with at least one crisis-term turn; v1 had 15,436). stance blank.
* Known limits: turn text capped at 8,000 characters (truncated flag); fuzzy matches are unverified beyond spot checks;
  committee chamber is taken from the ProQuest committee name, so joint committees fall back to the label title only.

## Unpublished committee hearings 1969-1984 (2026-12-06; collection + turns; stance NOT coded)
- 1,117 "Hearings Unpublished" records of SFRC, HFAC/HIR, SASC, HASC, SSCI (1969-84) not already in hearings_all;
  text read in Chrome (scripts/unpub_hearings_browser.js), export sha256 1cd4792d...a6a3.
- `python3 scripts/unpub_hearings_add.py <export> <outdir>`: transcript normaliser, parser v2.2, post-parse chair and
  surname resolution, crisis links (search_match / window_topic with FRUS topic regex). Details and counts in project
  files hearings_all/unpublished/README.md. 71,174 lawmaker turns, 93.8% matched; 478 crisis links, 44 crises.

## Bills, all crises: ProQuest Congressional bill profiles (collection only; direction/stance NOT coded)

- Run 2026-12-06 in Michael's signed-in Chrome on congressional.proquest.com (UF subscription). In-page code: scripts/pq_bills_browser.js.
- Search: advanced search, content type "Bills and Laws", document type "Bill Profile" only; query = the crisis term used for hearings
  (data/hearing_scan/queries.json + queries_pre1945.json) in "Anywhere except full text"; date = year-between window years.
  258 searches (one per crisis), 4 at a time, every result page fetched at 100/page. Each search is a row in search_log.csv (family=bill_pq).
  A search with no hits returns no result set (81 crises, logged hits=0).
- Raw export: pq_bills_all.json (sha256 in project files bills_all/pq_bills_all.sha256).
- Build: `python3 scripts/pq_bills_build.py` keeps bill profiles introduced inside the crisis window (start-60d..end+60d), maps the
  sponsor's bioguide id + Congress to ICPSR via Voteview HSall_members.
- Result: 3,901 crisis x bill rows, 161 crises (1,616 rows / 53 crises before 1973, back to the 1890s); 3,655 sponsor ICPSR matches;
  pq_bill_lawmaker_crisis.csv 2,287 crisis x sponsor rows, 1,209 lawmakers. Cosponsors are not in the result list; for 1973+
  they come from congress.gov (scripts/bills_all.py).
- Caveat: matching is on title/summary/index terms, so older bills whose titles omit the country (e.g. 1979 Central America aid)
  are missed; the hit set is broad and includes non-force bills (aid, trade, claims). Direction is left blank.

## Committee reports, all crises (ProQuest Congressional; collection + views parsing; stance NOT coded)

- Search 2026-12-06: content type House and Senate Documents/Reports (hsd), crisis term in "Anywhere except full text",
  year-between window years; 258 searches (search_log family=report_pq). 2,621 unique docs; 1,710 inside a crisis window (166 crises).
- Text extracted for the 1,272 Reports (Documents skipped: 40 GB of mostly presidential messages/statistical volumes).
- `python3 scripts/report_build.py`: views sections (MINORITY / ADDITIONAL / DISSENTING / INDIVIDUAL / SEPARATE / SUPPLEMENTAL
  VIEWS headers), signers matched by surname (+ first name when shared) to Voteview members of that Congress and chamber.
  Result: 226 reports with views, 723 sections, 1,630 signer rows (1,503 ICPSR, 127 ambiguous); report_lawmaker_crisis.csv
  1,027 crisis x lawmaker rows, 68 crises, 442 lawmakers. Caveat: header regex also catches some table-of-contents lines
  (63 sections < 1,500 chars); signature matching can miss members named only in the body.

## Roll calls (Voteview) and other sources
- scripts/votes_candidates_all.py: 903 candidate roll calls, 130 crises (230 already tagged); `confirmed` blank for Michael.
- Tweets (scripts/tweets_all.py) and press releases (scripts/press_all.py, Congress Press) were collected/partly downloaded,
  then parked: Quorum_crises_wide.csv already holds both for 1993+.

## Executive-session compilations re-linked (2026-12-06)
- SFRC "Executive Sessions ... (Historical Series)" 1947-66 and HFAC "Selected Executive Session Hearings" were already in
  hearings_all but linked only to crises named in the abstract. `python3 scripts/exec_sessions_relink.py` links each volume
  to every crisis whose window overlaps the volume's year, keeping lawmaker turns that match the crisis's FRUS topic regex.
  Output project files hearings_all/exec_sessions/ (v2.1 turns: 925 lawmaker-crisis pairs, 45 crises, 452 new; SFRC turns 90.5%
  matched, v1 75.1%). Candidate links, not coded.
- Vols. XIX (1967, S. Prt. 110-20) and XX (1968, S. Prt. 111-23) were added 2026-12-06 from GPO HTML on govinfo
  (CPRT-110SPRT31436, CPRT-111SPRT34737; fetched in Chrome because the container cannot reach govinfo). Run
  `python3 scripts/exec_sessions_6768.py`: splits volumes into 154 dated sessions, parses 16,985 speaker turns
  (rerun with parser v2.1: 16,894 turns, 99.2% matched to ICPSR), links turns to 1967-68 crises by FRUS topic_regex
  (in_window flag by session date). Outputs hearings_all/exec_sessions/exec6768_* (144 lawmaker-crisis pairs, 6 crises).
- Vols. III pt 2 (1951) and IV (1952): scripts/exec_sessions_5152.py, parser v2.1, 15,832 turns, 92.3% matched, 35 pairs.

## Master table (2026-12-06)
- `python3 scripts/master_build.py` outer-joins all per-source lawmaker-crisis tables on (crisno, icpsr); see
  project files congress_pipeline/master/README.md. CR/Quorum counts come from an aggregate made on the Mac
  (master/inputs/cr_quorum_lawmaker_crisis.csv) because CR_crises_wide.csv is too large to move.

## Cosponsors from ProQuest bill pages (2026-12-06, done)
- scripts/pq_cosponsors_browser.js re-runs the 161 bill-profile searches with hits, opens each hit (viewitemevent) and reads
  the BillSponsors tab via the doc view's getdocumentevent (JSON with bioguide ids). One current document per session, so
  strictly sequential; results in IndexedDB pqcos on congressional.proquest.com. viewitemevent's index is relative to the
  result page the server last loaded, so the harvester loads page floor(i/100)+1 first (patch 2). Finished 05:02 UTC:
  5,160 bill pages, 3,873 of 3,901 crisis bills, 9 misses after 2 repair passes. Export = one blob download of IndexedDB
  (data/pq_bills/in/pq_cosponsors.json); `python3 scripts/pq_cos_build.py` builds bills_all/pq_bill_cosponsors.csv and
  pq_bill_lawmaker_crisis_all.csv.

## NYT, crisis 166 only (manual, 2026-12-06)
- One hand search in ProQuest Historical Newspapers (search_log family news_nyt), 221 hits; 23 lawmaker articles listed from
  headlines (news/crisis_166/nyt_166_lawmaker_articles.csv). 10 article PDFs fetched in-page and OCR'd with tesseract 300 dpi
  (news/crisis_166/ocr/); 25 verbatim statements, 16 lawmakers, in nyt_166_statements.csv. ProQuest's robot check returned
  after 10 PDFs; scripted reading stopped there.

## Pre-1993 bill text (2026-12-06)
- 329 war-relevant crisis bills before the 103rd Congress (same WAR_RE subset). scripts/pq_billtext_browser.js re-runs each
  crisis's bill search, opens each bill page in a hidden iframe (the 'BillText' tab call returns 500 unless the doc page
  has fully loaded), reads billTextLinkItemList (version, pdfId), fetches each PDF via congresult:pdfevent and extracts the
  text layer with ProQuest's pdf.js. 328 bills, 404 versions; results exported from IndexedDB pqbt as one JSON
  (data/bill_text/in/pq_billtext.json); `python3 scripts/bill_text_pre1993_build.py` -> bills_all/bill_text/bill_text_pre1993.csv.gz.
- Operational notes: big PDFs can freeze the tab (pdf.js), so PDFs >8 MB are skipped and a localStorage marker skips a PDF
  that froze the tab on restart (none ended up skipped). Transient 500s cleared on re-runs.
