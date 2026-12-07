"""Build cosponsor tables from the ProQuest bill-page harvest (scripts/pq_cosponsors_browser.js).
Input : data/pq_bills/in/pq_cosponsors.json  {uri: {p:[bio,name,party,state,title,type], c:[[...],...], key, idx}}
        data/pq_bills/in/pq_cosponsors_pilots.json (five pilot crises, 2026-12-07; same shape under 'b')
Output: data/pq_bills/pq_bill_cosponsors.csv          one row per crisis bill x cosponsor (crisis bills = pq_bill_crisis_measures)
        data/pq_bills/pq_bill_lawmaker_crisis_all.csv crisno x ICPSR with n_sponsored, n_cosponsored (sponsors from
        pq_bill_crisis_measures; cosponsors from the harvest). Collect only; no stance."""
import json, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp import ids
ROOT = Path(__file__).resolve().parents[1]; D = ROOT/'data'/'pq_bills'
j = json.load(open(D/'in'/'pq_cosponsors.json')); j = j.get('b', j)  # export may wrap as {b, k}
_pil = D/'in'/'pq_cosponsors_pilots.json'  # five pilot crises, harvested 2026-12-07 (pq_pilots_add.py)
if _pil.exists(): j.update(json.load(open(_pil)).get('b', {}))
cm = pd.read_csv(D/'pq_bill_crisis_measures.csv', dtype=str)
m = ids.members(); m['bio'] = m.bioguide_id.astype(str).str.upper()
mk = m.drop_duplicates(['bio','congress']).set_index(['bio','congress'])
rows = []
for _, r in cm.iterrows():
    h = j.get(r.pq_uri)
    if h is None: continue
    try: cg = int(r.congress)
    except: cg = None
    for c in h.get('c') or []:
        bio = (c[0] or '').upper(); ic = ''
        if bio and cg and (bio, cg) in mk.index: ic = int(mk.loc[(bio, cg)].icpsr)
        rows.append(dict(crisno=r.crisno, crisname=r.crisname, bill=r.bill, congress=r.congress, introduced=r.introduced,
                         pq_uri=r.pq_uri, cosponsor=c[1], cosponsor_bioguide=bio, party=c[2], state=c[3], title=c[4], icpsr=ic))
co = pd.DataFrame(rows)
co.to_csv(D/'pq_bill_cosponsors.csv', index=False)
cov = cm.pq_uri.isin(j.keys())
sp = cm[cm.icpsr.notna() & (cm.icpsr != '')].assign(role='sponsor')[['crisno','crisname','icpsr','sponsor','sponsor_party','sponsor_state','chamber','introduced','role']]
sp.columns = ['crisno','crisname','icpsr','lawmaker','party','state','chamber','introduced','role']
cs = co[co.icpsr != ''].assign(role='cosponsor', chamber='')[['crisno','crisname','icpsr','cosponsor','party','state','chamber','introduced','role']]
cs.columns = sp.columns
a = pd.concat([sp, cs]); a['icpsr'] = a.icpsr.astype(str)
g = a.groupby(['crisno','icpsr']).agg(crisname=('crisname','first'), lawmaker=('lawmaker','first'), party=('party','first'),
        state=('state','first'), n_sponsored=('role', lambda x: (x=='sponsor').sum()), n_cosponsored=('role', lambda x: (x=='cosponsor').sum()),
        first_date=('introduced','min'), last_date=('introduced','max')).reset_index()
g['stance'] = ''
g.to_csv(D/'pq_bill_lawmaker_crisis_all.csv', index=False)
print('crisis bills', len(cm), 'with harvest', cov.sum(), '| cosponsor rows', len(co), 'icpsr matched', (co.icpsr!='').sum(),
      '| lawmaker-crisis', len(g), 'crises', g.crisno.nunique(), 'lawmakers', g.icpsr.nunique())
