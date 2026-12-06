"""Candidate roll calls for every crisis (collection only; Michael confirms before any vote enters the dataset).

For each crisis: Voteview roll calls (House + Senate, every Congress overlapping the window) dated inside the window
(start-60d .. end+60d) whose description (dtl_desc | vote_desc | vote_question | bill_number) matches the crisis
place pattern (keywords/bill_patterns_all.csv; pre-1945 crises use their hearing query words). Already-tagged votes
(CSUMF vote_data_v3 / War_votes_USABLE) are flagged, not dropped.
Output: data/votes_scan/vote_candidates_all.csv, vote_candidates_log.csv
"""
import json, re, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp import votes
from csp.crises import load_crises

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'votes_scan'; OUT.mkdir(parents=True, exist_ok=True)
cs = load_crises().set_index('crisno')
pat = pd.read_csv(ROOT / 'keywords' / 'bill_patterns_all.csv', dtype=str).set_index('crisno').pattern.to_dict()
q = json.load(open(ROOT / 'data' / 'hearing_scan' / 'queries.json')) + json.load(open(ROOT / 'data' / 'hearing_scan' / 'queries_pre1945.json'))
GENERIC = {'war', 'aid', 'troops', 'bombing', 'defense', 'neutrality', 'invasion', 'airlift', 'armistice', 'offensive', 'mining'}
rows, log = [], []
for x in q:
    c = str(x['c'])
    if c not in cs.index: continue
    p = pat.get(c)
    if not p:
        ws = [w for w in re.findall(r"[A-Za-z][A-Za-z\-']+", x['q']) if w.lower() not in GENERIC] or re.findall(r"[A-Za-z][A-Za-z\-']+", x['q'])
        p = '|'.join(r'\b' + w for w in ws)
    try:
        df = votes.candidate_votes(cs.loc[c].rename(None).to_frame().T.assign(crisno=c).iloc[0], [p])
    except Exception as e:
        log.append(dict(crisno=c, pattern=p, n=None, error=str(e)[:200])); print(c, 'ERR', e, flush=True); continue
    df['crisname'] = cs.loc[c].crisname; df['pattern'] = p; df['confirmed'] = ''
    rows.append(df); log.append(dict(crisno=c, pattern=p, n=len(df), error=''))
    print(c, len(df), flush=True)
out = pd.concat(rows) if rows else pd.DataFrame()
out.to_csv(OUT / 'vote_candidates_all.csv', index=False)
pd.DataFrame(log).to_csv(OUT / 'vote_candidates_log.csv', index=False)
print('candidates', len(out), 'crises with any', out.crisno.nunique(), 'already tagged', int(out.already_tagged.sum()))
