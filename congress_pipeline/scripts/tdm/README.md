# Newspapers via ProQuest TDM Studio (prepared 2026-12-06, waiting for Michael's Workbench login)

Goal: full text of every NYT / WaPo / WSJ article for every crisis window, mined INSIDE the Workbench (full text may not
leave it); export only derived rows: lawmaker, ICPSR, date, article id/title, the quoting sentence.

Files
- tdm_dataset_specs.csv: 12 datasets (csumf_news_01..12), each ORs ~20 crisis clauses "(term) AND pd(start-end)" built from
  ../news_queries.csv (229 crises). query_all = every article; query_lawmaker_only adds a Congress filter to cut volume.
  Sources to tick in the builder: The New York Times, The Washington Post, The Wall Street Journal (historical + current).
- crisis_windows.csv: crisno, window, search term (used again in the notebook to assign articles to crises).
- members_for_tdm.csv: Voteview members (House/Senate, all Congresses) for ICPSR matching.
- tdm_lawmaker_statements.py: notebook (cell markers) -> ~/output/news_statements_crisis.csv and news_lawmaker_crisis.csv.
  Rules: named mention (Senator/Sen./Rep./Representative/Congressman/Speaker X; "X, Democrat of State"; "X (D-State)")
  + speech verb or quotation mark; pronoun/quote-led sentences carry the last named lawmaker (carry=1); ICPSR by surname
  + Congress (+ state, chamber, first name). Same output columns as the hearings/CQ statement tables. No stance.
- Dry run on the 10 OCR'd 1958 NYT articles (news/crisis_166/ocr): 69 rows, 17 lawmakers; carry errors come mostly from
  OCR line/page breaks, which TDM's text layer should not have. Validate on real TDM output before scaling.

Day one: Michael signs in -> build the 12 datasets (dataset builder) -> upload the three CSVs + the notebook -> run ->
request export of ~/output.
