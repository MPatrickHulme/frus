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
  Cuban, not in full text, Jul 1962 to Jun 1963). Not yet extracted; same PDF/OCR route as
  newspapers. Lawmaker questions and statements to witnesses become position rows with
  contact_type `hearing_statement`.
