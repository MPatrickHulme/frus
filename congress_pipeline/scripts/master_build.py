"""Master lawmaker x crisis x source table (collect-only; stance columns only where already coded).
Outer-joins per-source lawmaker-crisis tables on (crisno, icpsr).
Usage: python3 scripts/master_build.py [PROJECT_FILES_ROOT]
"""
import sys, os, pandas as pd
R = sys.argv[1] if len(sys.argv) > 1 else '/mnt/project-files'
CP = f'{R}/congress_pipeline'
OUT = f'{CP}/master'
os.makedirs(OUT, exist_ok=True)

def load(path, count_cols, date_cols=('first_date', 'last_date'), prefix=None, **kw):
    if not os.path.exists(path):
        print('missing', path); return None
    d = pd.read_csv(path, low_memory=False, **kw)
    d = d[d['icpsr'].notna()].copy()
    d['icpsr'] = d['icpsr'].astype(float).astype(int)
    d['crisno'] = d['crisno'].astype(int)
    keep = ['crisno', 'icpsr'] + [c for c in count_cols if c in d]
    out = d[keep].groupby(['crisno', 'icpsr'], as_index=False).sum(numeric_only=True)
    out = out.rename(columns={c: f'{prefix}_{c}' for c in count_cols if c in out})
    dates = d[['crisno', 'icpsr'] + [c for c in date_cols if c in d]]
    return out, dates

src = {}
# roll calls (tagged use-of-force votes)
rc = pd.read_csv(f'{CP}/all_rollcall_positions.csv.gz', low_memory=False)
rc = rc[rc.icpsr.notna()].copy(); rc['icpsr'] = rc.icpsr.astype(float).astype(int)
g = rc.groupby(['crisno', 'icpsr'])
r = g.size().rename('rollcall_n_votes').to_frame()
r['rollcall_n_supports_admin'] = g.stance.apply(lambda s: (s == 'supports_admin').sum())
r['rollcall_n_hawk'] = g.stance.apply(lambda s: (s == 'hawk').sum())
r['rollcall_n_dove'] = g.stance.apply(lambda s: (s == 'dove').sum())
src['rollcall'] = (r.reset_index(), rc.groupby(['crisno', 'icpsr']).date.agg(first_date='min', last_date='max').reset_index())

src['frus'] = load(f'{R}/frus_all/frus_all_lawmaker_by_crisis.csv', ['n_docs', 'n_rows'], prefix='frus', encoding='utf-8-sig')
src['hearing'] = load(f'{CP}/hearings_all/hearing_lawmaker_crisis.csv', ['n_hearings', 'n_turns', 'n_chars', 'n_turns_term'], prefix='hearing')
_e = [load(f'{CP}/hearings_all/exec_sessions/{f}', ['n_turns', 'n_chars'], date_cols=('first_date', 'last_date'), prefix='execsess')
      for f in ('exec_session_lawmaker_crisis.csv', 'exec6768_lawmaker_crisis.csv', 'exec5152_lawmaker_crisis.csv')]  # 1947-66 relinked + 1967-68 govinfo + 1951-52 missed volumes
_e = [x for x in _e if x is not None]
src['execsess'] = (pd.concat([x[0] for x in _e]).groupby(['crisno', 'icpsr'], as_index=False).sum(), pd.concat([x[1] for x in _e]))
# unpublished committee hearings 1969-84 (scripts/unpub_hearings_add.py; mostly closed sessions). Added 2026-12-06.
src['unpub'] = load(f'{CP}/hearings_all/unpublished/unpub_lawmaker_crisis.csv', ['n_hearings', 'n_turns', 'n_turns_crisis_term', 'n_turns_strong', 'n_chars'], prefix='unpub')
src['cq'] = load(f'{CP}/cq_all/cq_lawmaker_crisis.csv', ['n_statements', 'n_statements_crisis_para', 'n_docs'], date_cols=(), prefix='cq')
cos = f'{CP}/bills_all/pq_bill_lawmaker_crisis_all.csv'
if os.path.exists(cos):
    src['bill'] = load(cos, ['n_sponsored', 'n_cosponsored'], prefix='bill')
else:
    src['bill'] = load(f'{CP}/bills_all/pq_bill_lawmaker_crisis.csv', ['n_sponsored'], prefix='bill')
src['report'] = load(f'{CP}/reports_all/report_lawmaker_crisis.csv', ['n_reports', 'n_views'], prefix='report')
src['news'] = load(f'{CP}/news/crisis_166/nyt_166_statements.csv', [], date_cols=(), prefix='news') if False else None
crf = f'{CP}/master/inputs/cr_quorum_lawmaker_crisis.csv'
if os.path.exists(crf):
    src['floor'] = load(crf, ['n_speeches_cr', 'n_docs_quorum', 'n_relevant_cr_quorum', 'n_support_csumf', 'n_oppose_csumf', 'n_mixed_csumf'], prefix='floor')

# pilot crises (196, 10104, 210, 213, 10121): skipped by the all-crises query lists, so their coded pilot rows are
# folded in here (statements only; their roll calls are already in all_rollcall_positions). Added 2026-12-06.
def pilot_rows():
    parts = []
    p = f'{R}/cmc_pilot/cmc_full/cmc_full_positions.csv'
    if os.path.exists(p):
        d = pd.read_csv(p, low_memory=False)
        d = d[(d.in_scope == True) & (d.medium != 'VOTE')].copy(); d['crisno'] = 196
        d['family'] = d.medium.str.lower().map({'archive_memo': 'memo'}).fillna(d.medium.str.lower())
        parts.append(d)
    for p in (f'{R}/vietnam_6465/vn_merged_lawmaker_positions.csv', f'{CP}/10104_lawmaker_positions.csv'):
        if os.path.exists(p):
            d = pd.read_csv(p, low_memory=False)
            d = d[d.source_family != 'rollcall'].copy()
            d['family'] = d.source_family.replace({'newspaper': 'news'})
            parts.append(d)
    if not parts: return None
    d = pd.concat(parts, ignore_index=True)
    d = d[d.icpsr.notna() & (d.icpsr.astype(str).str.strip() != '')].copy()
    d['icpsr'] = d.icpsr.astype(float).astype(int); d['crisno'] = d.crisno.astype(int)
    g = d.groupby(['crisno', 'icpsr'])
    t = g.size().rename('pilot_n_rows').to_frame()
    for st in ('hawk', 'supports_admin', 'dove'):
        t[f'pilot_n_{st}'] = g.stance.apply(lambda s, st=st: (s == st).sum())
    fam = d.pivot_table(index=['crisno', 'icpsr'], columns='family', values='stance', aggfunc='size', fill_value=0).add_prefix('pilot_n_')
    t = t.join(fam).reset_index()
    dd = g.date.agg(first_date='min', last_date='max').reset_index()
    return t, dd
src['pilot'] = pilot_rows()

m = None; dates = []
for k, v in src.items():
    if v is None: continue
    t, d = v
    t[f'has_{k}'] = 1
    m = t if m is None else m.merge(t, on=['crisno', 'icpsr'], how='outer')
    if len(d.columns) > 2: dates.append(d)
hc = [c for c in m if c.startswith('has_')]
m[hc] = m[hc].fillna(0).astype(int)
num = [c for c in m if c not in hc + ['crisno', 'icpsr']]
m[num] = m[num].fillna(0)
m['n_sources'] = m[hc].sum(axis=1)
D = pd.concat(dates)
for c in ('first_date', 'last_date'):
    D[c] = pd.to_datetime(D[c], errors='coerce')
D = D.groupby(['crisno', 'icpsr']).agg(first_date=('first_date', 'min'), last_date=('last_date', 'max')).reset_index()
m = m.merge(D, on=['crisno', 'icpsr'], how='left')

# hearing relevance (scripts/hearing_relevance.py): counts restricted to core / core+related hearings. Not a separate
# source (no has_ flag), so n_sources is unchanged. Added 2026-12-06.
hr = f'{CP}/hearings_all/hearing_lawmaker_crisis_relevance.csv'
if os.path.exists(hr):
    H = pd.read_csv(hr)
    H = H.rename(columns={c: f'hearing_{c}' for c in H if c not in ('crisno', 'icpsr')})
    m = m.merge(H, on=['crisno', 'icpsr'], how='left')
    hc2 = [c for c in H if c.startswith('hearing_')]
    m[hc2] = m[hc2].fillna(0).astype(int)

# names / crisis labels
mem = pd.read_csv(f'{CP}/replication/inputs/HSall_members.csv', low_memory=False) if os.path.exists(f'{CP}/replication/inputs/HSall_members.csv') else pd.read_csv(f'{R}/frus_all/replication/inputs/HSall_members.csv', low_memory=False)
mem = mem.sort_values('congress').groupby('icpsr').agg(bioname=('bioname', 'last'), bioguide_id=('bioguide_id', 'last'), party_code=('party_code', 'last'), state_abbrev=('state_abbrev', 'last')).reset_index()
m = m.merge(mem, on='icpsr', how='left')
cr = pd.read_csv(f'{R}/csumf/CSUMF_Crises_v2.csv').drop_duplicates('crisno')[['crisno', 'crisname']]
m = m.merge(cr, on='crisno', how='left')
front = ['crisno', 'crisname', 'icpsr', 'bioname', 'bioguide_id', 'party_code', 'state_abbrev', 'n_sources'] + hc + ['first_date', 'last_date']
m = m[front + [c for c in m if c not in front]].sort_values(['crisno', 'icpsr'])
m.to_csv(f'{OUT}/master_lawmaker_crisis.csv', index=False)
cs = m.groupby(['crisno', 'crisname'])[hc].sum().reset_index()
cs['n_lawmakers'] = m.groupby('crisno').size().values
cs.to_csv(f'{OUT}/master_crisis_coverage.csv', index=False)
print(len(m), 'rows;', m.icpsr.nunique(), 'lawmakers;', m.crisno.nunique(), 'crises')
print(m[hc].sum())
