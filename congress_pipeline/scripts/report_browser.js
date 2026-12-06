/* Committee reports, ProQuest Congressional (2026-12-06), signed-in Chrome on a congressional.proquest.com results page.
   Search: same form POST as bills (scripts/pq_bills_browser.js) with hsd=on instead of bl/chkBillProfile; pagination
   contentType 'hsd'; one search per crisis (BQ), 4 in parallel -> RPT / RPTLOG -> pq_reports_search.json.
   Text: Reports only (gisDocType contains 'Reports', not 'Documents'): 1,272 docs. PDFs via ResultObj.getPdfsUrl
   {uri,gisType,gisDocType,pubDate}; if a non-split PDF exists use it, else all _from_X_to_Y parts. Text with ProQuest's
   pdf.js 4.5.136 (same routine as hearings), 3 tabs, stored in IndexedDB 'reports'/'rep'; exported as 4 gz JSONL chunks
   (REXPORTER, one new tab per download). Worker source kept in localStorage 'RWORKER' during the run. */
