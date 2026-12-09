# Sources and access

| family | source | access route | accessed | coverage notes |
|---|---|---|---|---|
| crises | CSUMF v2 `CSUMF_Crises_v2.csv` (Michael's Mac, 01_masters) | copy in project files `csumf/` | 2026-12-05 | 320 rows, 263 unique crisno; deduped on crisno keeping min start / max end |
| roll calls | Voteview `static/data/out/{rollcalls,votes}/{H,S}NNN_*.csv` | direct download (from 13:15 UTC); before that, fetched inside a Chrome tab on voteview.com and transferred as page text | 2026-12-05 | 1789-present; members `HSall_members.csv` from CSUMF `08_inputs` |
| tagged votes | CSUMF `07_aux/vote_data_v3.csv` (515 votes, 50 crisno) + `War_votes_USABLE.csv` (yea_meaning, rationale) | Michael's folder | file mtimes 2026-08/09 | method in CSUMF `02_codebooks/README_expanded_votes.md` |
| bills | congress.gov API v3 (`/bill/{congress}/{type}`, `/bill/.../cosponsors`) | API key (api.data.gov) | 2026-12-05 | full sponsor data 93rd Congress (1973) on; 87th has 36 S.J.Res. and no sponsors, so pre-1973 sponsorship is NOT covered (candidate: Congressional Bills Project 1947-2008) |
| CQ | CQ Almanac Online Edition, library.cqpress.com/cqalmanac | UF subscription, Michael's browser session (Chrome) | 2026-12-05 | page text read in browser; long articles cut at 50,000 characters of page text (Lebanon 1983 article: 50k of ~70k read) |
| newspapers | ProQuest Historical Newspapers: The New York Times (WaPo, WSJ also available) | UF GatorLink sign-in in Chrome; ProQuest URLs carry accountid=10920 | 2026-12-05 | page images only (no OCR text layer); OCR with tesseract 5.3.4 |
| hearings | ProQuest Congressional | UF | (pilot list 2026-12-05) | document list in `cmc_pilot/cmc_congress_hearings_resolutions.csv` |
| FRUS | history.state.gov TEI (repo) | pilot thread | 2026-12-05 | see `cmc_pilot/SUMMARY.md` and `cmc_pilot/method/` |
| floor speech | excluded (already in CSUMF corpora) | | | |
