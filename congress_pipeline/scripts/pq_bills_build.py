"""ProQuest Congressional 'Bills and Laws' (Bill Profile records), all crises: collect only, direction/stance NOT coded.

Input : data/pq_bills/in/pq_bills_all.json  (in-browser export; see scripts/pq_bills_browser.js)
        data/pq_bills/in/pq_bills_pilots.json (five pilot crises, same shape; scripts/pq_pilots_add.py)
        {log: {crisno|query: {c,q,y0,y1,found,got,rs,t} or {err}}, recs: {crisno|query: [bill profile records]}}
        Search: advanced search, content type Bills and Laws, document type Bill Profile only, query in
        'Anywhere except full text', year-between = window years. A search with no hits returns no result set
        (logged as found=0).
Output: data/pq_bills/pq_bill_crisis_measures.csv  one row per crisis x bill profile, introduced inside window
        data/pq_bills/pq_bill_lawmaker_crisis.csv  crisno x sponsor ICPSR (n_sponsored, first/last date)
        data/pq_bills/pq_bill_search_log_rows.csv
"""
import json, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp import ids
from csp.crises import load_crises

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / 'data' / 'pq_bills'
j = json.load(open(D / 'in' / 'pq_bills_all.json'))
pil = D / 'in' / 'pq_bills_pilots.json'  # five pilot crises, searched 2026-12-07 (scripts/pq_pilots_add.py)
if pil.exists():
    jp = json.load(open(pil)); j['log'].update(jp['log']); j['recs'].update(jp['recs'])
cs = load_crises().set_index('crisno')
m = ids.members()
m['bio'] = m.bioguide_id.astype(str).str.upper()
mk = m.drop_duplicates(['bio', 'congress']).set_index(['bio', 'congress'])
rows, log = [], []
for key, lg in j['log'].items():
    c, q = key.split('|', 1)
    cr = cs.loc[c]
    recs = j['recs'].get(key, [])
    seen, kept = set(), 0
    for r in recs:
        if r['uri'] in seen: continue
        seen.add(r['uri'])
        d = pd.to_datetime(r.get('pub'), errors='coerce')
        if pd.isna(d) or not (cr.win_start <= d <= cr.win_end): continue
        kept += 1
        bio = (r.get('spBio') or '').upper()
        try: cg = int(r.get('congress'))
        except (TypeError, ValueError): cg = None
        hit = mk.loc[(bio, cg)] if bio and cg and (bio, cg) in mk.index else None
        rows.append(dict(crisno=c, crisname=cr.crisname, query=q, bill=r.get('cite') or r.get('title'), congress=cg,
                         introduced=r.get('pub'), title_summary=r.get('summary'), latest_action=r.get('last'),
                         latest_action_date=r.get('lastDate'), sponsor=r.get('sp'), sponsor_bioguide=bio,
                         sponsor_party=r.get('spParty'), sponsor_state=r.get('spState'),
                         icpsr=int(hit.icpsr) if hit is not None else '', chamber=hit.chamber if hit is not None else '',
                         pq_uri=r.get('uri'), direction='', stance=''))
    log.append(dict(date_utc=(lg.get('t') or '2026-12-06')[:10], family='bill_pq', database='ProQuest Congressional (Bills and Laws: Bill Profile)',
                    crisno=c, query=q, filters=f"Anywhere except full text; year {lg.get('y0', cr.win_start.year)}-{lg.get('y1', cr.win_end.year)}; Bill Profile only",
                    hits=0 if lg.get('err') else lg.get('found'), selected=kept,
                    notes='no result set returned (0 hits)' if lg.get('err') else 'selected = introduced inside window'))
df = pd.DataFrame(rows); df.to_csv(D / 'pq_bill_crisis_measures.csv', index=False)
pd.DataFrame(log).to_csv(D / 'pq_bill_search_log_rows.csv', index=False)
x = df[df.icpsr != '']
g = x.groupby(['crisno', 'icpsr']).agg(crisname=('crisname', 'first'), lawmaker=('sponsor', 'first'), party=('sponsor_party', 'first'),
    state=('sponsor_state', 'first'), chamber=('chamber', 'first'), n_sponsored=('pq_uri', 'nunique'),
    first_date=('introduced', 'min'), last_date=('introduced', 'max')).reset_index()
g['stance'] = ''
g.to_csv(D / 'pq_bill_lawmaker_crisis.csv', index=False)
print('crisis-bill rows', len(df), 'crises', df.crisno.nunique(), 'with sponsor', (df.sponsor_bioguide != '').sum(),
      'icpsr matched', (df.icpsr != '').sum(), 'lawmaker-crisis', len(g), 'lawmakers', g.icpsr.nunique())
print('pre-1973 rows', (pd.to_datetime(df.introduced) < '1973-01-01').sum(), 'crises', df[pd.to_datetime(df.introduced) < '1973-01-01'].crisno.nunique())
