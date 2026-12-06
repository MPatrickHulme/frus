"""Cosponsors for the ProQuest bill profiles introduced 1973+ (congress.gov API v3 bill detail + cosponsors; cached in
data/congressgov/detail/). Replaces the full congress.gov listing route (too slow: ~1,300 pages at 30-150 s each).
Output: data/pq_bills/pq_bill_cosponsors.csv (crisis x bill x cosponsor, ICPSR via bioguide + Congress),
        data/pq_bills/pq_bill_lawmaker_crisis_all.csv (crisis x ICPSR: n_sponsored, n_cosponsored)."""
import re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp import bills, ids

D = Path(__file__).resolve().parents[1] / 'data' / 'pq_bills'
T = {'H.R.': 'hr', 'S.': 's', 'H.J.Res.': 'hjres', 'S.J.Res.': 'sjres', 'H.Con.Res.': 'hconres', 'S.Con.Res.': 'sconres',
     'H.Res.': 'hres', 'S.Res.': 'sres'}
d = pd.read_csv(D / 'pq_bill_crisis_measures.csv', dtype=str)
d = d[pd.to_datetime(d.introduced) >= '1973-01-01'].copy()
def parse(c):
    m = re.match(r'(\d+)\s+([A-Z][A-Za-z.\s]+?)\s*(\d+)', str(c))
    if not m: return None
    t = T.get(m.group(2).replace(' ', ''))
    return (int(m.group(1)), t, int(m.group(3))) if t else None
d['key'] = d.bill.map(parse)
keys = sorted({k for k in d.key if k})
print('bills', len(keys), 'unparsed', d.key.isna().sum(), flush=True)
def safe(k):
    try: return k, bills._detail(*k)
    except Exception as e: print('fail', k, e, flush=True); return k, None
with ThreadPoolExecutor(16) as ex:
    det = dict(ex.map(safe, keys))
m = ids.members(); m['bio'] = m.bioguide_id.astype(str)
mk = m.drop_duplicates(['bio', 'congress']).set_index(['bio', 'congress']).icpsr.to_dict()
rows = []
for _, r in d.iterrows():
    x = det.get(r.key) if r.key else None
    if not x: continue
    for s in x['cosponsors']:
        rows.append(dict(crisno=r.crisno, crisname=r.crisname, bill=r.bill, introduced=r.introduced, role='cosponsor',
                         date=s.get('sponsorshipDate'), withdrawn=s.get('sponsorshipWithdrawnDate', ''), bioguide_id=s.get('bioguideId'),
                         lawmaker=s.get('fullName'), party=s.get('party'), state=s.get('state'),
                         icpsr=mk.get((s.get('bioguideId'), r.key[0]), ''), direction='', stance=''))
co = pd.DataFrame(rows); co.to_csv(D / 'pq_bill_cosponsors.csv', index=False)
sp = pd.read_csv(D / 'pq_bill_crisis_measures.csv', dtype=str)
a = sp[sp.icpsr.notna()][['crisno', 'crisname', 'icpsr', 'sponsor', 'introduced', 'pq_uri']].assign(role='sponsor').rename(columns={'sponsor': 'lawmaker', 'pq_uri': 'bill_ref'})
b = co[co.icpsr != ''][['crisno', 'crisname', 'icpsr', 'lawmaker', 'introduced', 'bill']].assign(role='cosponsor').rename(columns={'bill': 'bill_ref'})
b['icpsr'] = b.icpsr.astype(int).astype(str); a['icpsr'] = a.icpsr.astype(float).astype(int).astype(str)
x = pd.concat([a, b])
g = x.groupby(['crisno', 'icpsr']).agg(crisname=('crisname', 'first'), lawmaker=('lawmaker', 'first'),
    n_sponsored=('role', lambda s: (s == 'sponsor').sum()), n_cosponsored=('role', lambda s: (s == 'cosponsor').sum()),
    first_date=('introduced', 'min'), last_date=('introduced', 'max')).reset_index()
g['stance'] = ''; g.to_csv(D / 'pq_bill_lawmaker_crisis_all.csv', index=False)
print('cosponsor rows', len(co), 'matched', (co.icpsr != '').sum(), 'lawmaker-crisis (sponsor+cosponsor)', len(g))
