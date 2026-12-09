"""Members' press releases for crises with windows from 2001 on (Congress Press, Derek Willis:
github.com/dwillis/congress-press, monthly JSONL data/YYYY/YYYY-MM.jsonl with full text + member bioguide).
Collection only, stance NOT coded. Keeps member releases dated inside the crisis window whose title or text matches the
crisis place pattern (keywords/bill_patterns_all.csv). Coverage is incomplete for departed members (see repo caveats).
Output: data/press/press_crisis_statements.csv, press_lawmaker_crisis.csv, press_log.csv
"""
import json, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd, requests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp import ids
from csp.crises import load_crises

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / 'data' / 'press'; (D / 'months').mkdir(parents=True, exist_ok=True)
RAW = 'https://raw.githubusercontent.com/dwillis/congress-press/main/data/{y}/{y}-{m:02d}.jsonl'
START = pd.Timestamp('2001-01-01')

def month(y, m):
    f = D / 'months' / f'{y}-{m:02d}.jsonl'
    if f.exists(): return f
    for a in range(4):
        try:
            r = requests.get(RAW.format(y=y, m=m), timeout=120)
            if r.status_code == 404: f.write_text(''); return f
            r.raise_for_status(); f.write_bytes(r.content); return f
        except Exception: time.sleep(5 * (a + 1))
    return None

cs = load_crises()
pat = pd.read_csv(ROOT / 'keywords' / 'bill_patterns_all.csv', dtype=str).drop_duplicates('crisno').set_index('crisno').pattern.to_dict()
cs = cs[(cs.win_end >= START) & cs.crisno.isin(pat)].drop_duplicates('crisno')
now = pd.Timestamp.today()
months = sorted({(d.year, d.month) for _, c in cs.iterrows() for d in pd.date_range(max(c.win_start, START), min(c.win_end, now), freq='D')})
print('crises', len(cs), 'months', len(months), flush=True)
with ThreadPoolExecutor(8) as ex:
    list(ex.map(lambda ym: month(*ym), months))
recs = {}
for y, m in months:
    f = D / 'months' / f'{y}-{m:02d}.jsonl'
    if not f.exists(): continue
    recs[(y, m)] = [json.loads(l) for l in f.open() if l.strip()]
mm = ids.members(); mm['bio'] = mm.bioguide_id.astype(str)
mk = mm.drop_duplicates(['bio', 'congress']).set_index(['bio', 'congress']).icpsr.to_dict()
rows, log = [], []
for _, c in cs.iterrows():
    rx = re.compile(pat[c.crisno], re.I); n = kept = 0
    w0, w1 = max(c.win_start, START), min(c.win_end, now)
    for (y, m) in sorted({(d.year, d.month) for d in pd.date_range(w0, w1)}):
        for r in recs.get((y, m), []):
            mem = r.get('member') or {}
            if not mem.get('bioguide_id') or not r.get('date'): continue
            d = pd.to_datetime(r['date'], errors='coerce')
            if pd.isna(d) or not (w0 <= d <= w1): continue
            n += 1
            if not (rx.search(r.get('title') or '') or rx.search(r.get('text') or '')): continue
            kept += 1
            rows.append(dict(crisno=c.crisno, crisname=c.crisname, date=r['date'], bioguide_id=mem['bioguide_id'], lawmaker=mem.get('name'),
                             party=mem.get('party'), state=mem.get('state'), chamber=mem.get('chamber'),
                             icpsr=mk.get((mem['bioguide_id'], ids.congress_of(d)), ''), title=r.get('title'), url=r.get('url'),
                             date_source=r.get('date_source'), title_match=bool(rx.search(r.get('title') or '')), text=r.get('text'), stance=''))
    log.append(dict(date_utc=time.strftime('%Y-%m-%d'), family='press_release', database='Congress Press (dwillis/congress-press)',
                    crisno=c.crisno, query=pat[c.crisno], filters=f'member releases; {w0.date()}..{w1.date()}; regex on title or text',
                    hits=n, selected=kept, notes='hits = member releases in window; selected = pattern matches'))
    print(c.crisno, n, kept, flush=True)
df = pd.DataFrame(rows); df.to_csv(D / 'press_crisis_statements.csv', index=False)
pd.DataFrame(log).to_csv(D / 'press_log.csv', index=False)
x = df[df.icpsr != '']
g = x.groupby(['crisno', 'icpsr']).agg(crisname=('crisname', 'first'), lawmaker=('lawmaker', 'first'), party=('party', 'first'),
    state=('state', 'first'), chamber=('chamber', 'first'), n_releases=('url', 'nunique'), n_title_match=('title_match', 'sum'),
    first_date=('date', 'min'), last_date=('date', 'max')).reset_index()
g['stance'] = ''; g.to_csv(D / 'press_lawmaker_crisis.csv', index=False)
print('releases', len(df), 'crises', df.crisno.nunique() if len(df) else 0, 'lawmaker-crisis', len(g), 'icpsr matched', len(x))
