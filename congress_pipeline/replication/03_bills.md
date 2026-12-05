# Bill sponsorship

1. List every measure (hr, s, hjres, sjres, hconres, sconres, hres, sres) of each Congress
   spanning the crisis window via congress.gov API v3 (250 per page; cached in
   `data/congressgov/bills_<congress>.json`).
2. Keep titles matching the crisis pattern in `keywords/crisis_keywords.csv`
   (10104: `lebanon|beirut|multinational force` gave 41 titles).
3. Keep measures introduced inside the window (start minus 60 days to end plus 60 days).
4. Direction per measure: hand-coded in `keywords/bill_directions.csv` (pro / restrict /
   unclear / irrelevant; irrelevant measures dropped). Uncoded measures get a title-keyword
   guess (restrict: withdraw|prohibit|limit|terminat|remov|repeal|war powers...; pro:
   authorize the use|use of armed forces|support the President...) and are flagged.
5. Sponsor and each cosponsor become rows: `sponsored_/cosponsored_pro_force` = supports_admin
   when hand-coded; `_restrict_force` = dove; unclear otherwise. Date = introduced date
   (sponsor) or sponsorship date (cosponsor). ICPSR via bioguide + Congress in HSall_members;
   delegates and resident commissioners have no ICPSR.
6. Not covered: Congresses before the 93rd (no sponsor data in congress.gov).
