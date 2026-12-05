# Lawmaker ID matching (`csp/ids.py`)

* Universe: Voteview `HSall_members.csv` rows with chamber House or Senate.
* Congress on a date: n = (year - 1789)//2 + 1, minus 1 in odd years before the new
  Congress starts (Mar 4 through 1933, Jan 3 from 1935).
* Roll calls: ICPSR given by Voteview; name/party/state/bioguide looked up for that Congress.
* Bills: bioguide from congress.gov joined to HSall_members for that Congress.
* Text: drop titles (Sen., Rep., Jr...), take last token as surname, restrict to the sitting
  Congress (and chamber when the text gives it). If several candidates: state, then first
  name prefix. `match_method` = exact / surname+state / surname_unique / ambiguous / none;
  ambiguous and none rows are flagged uncertain with the candidate list.
* Note: ICPSR 99369 is Strom Thurmond (post-switch ID), not a president; presidents are
  identified by chamber == President in HSall_members.
