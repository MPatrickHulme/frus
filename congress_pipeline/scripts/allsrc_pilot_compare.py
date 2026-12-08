"""All-sources pilots (CMC, Vietnam 1964-65): fill the CSUMF label columns from the three-model run and compare with
Opus (2026-12-07). Generalises cmc_pilot_compare.py; env PILOT=cmc (default) or vn picks file names, tags and Opus codes.

Usage: PILOT=vn python3 allsrc_pilot_compare.py RESULTS_DIR PILOT_DIR OUTDIR
  Vietnam: OPUS_POS = vietnam_6465/vn_merged_lawmaker_positions.csv (Opus FRUS + CQ codes; supports_admin = support,
  since the administration was pressing force in all three crises); tags vnf/vnf2/vnt/vnl/vnp/vnb.
  RESULTS_DIR  <tag>_<luna|gemini|grok>_<tri|8item>.jsonl from statements_pilot_batch.py retrieve
               tags: cmf first person, cmf2 first person + wording-fight lines (tri), cmt third person, cmp presidential,
               cmb bills (one unit per bill)
  PILOT_DIR    cmc_pilot_csumf.csv, cmc_pilot_sidecar.csv (cmc_pilot_build.py)
  env OPUS_POS        cmc_full_positions.csv (Opus CMC all-media codes, Dec 6)
  env OPUS_PRES       president_statements_all.csv and OPUS_PRES_DOCS docs_reviewed_all.csv (Presidency Project codes)
Writes OUTDIR/cmc_pilot_csumf_labeled.csv (102 columns; label blocks filled as build_quorum_wide.py does: per-model
tri class/num/conf/kq and 8 items, ensemble = 2-of-3 majority, no majority -> irrelevant, 8-item ensemble item = at
least 2 of 3; first-person rows use the base prompt), cmc_pilot_units.csv (one row per coded unit with every model's
label under both first-person prompts), cmc_pilot_opus_pairs.csv, cmc_pilot_pres_docs.csv, cmc_pilot_comparison.json/.md.

Opus comparison unit = lawmaker x document (hearing / executive-session volume / tape meeting / FRUS document /
CQ article). Opus stance -> direction: hawk = support; dove = oppose; supports_admin = support from Oct 22 (the
quarantine) on, and "admin (pre-Oct 22)" before, when the administration argued against force (not a direction);
unclear = no position. Model labels per unit collapse as in pilot_compare.py (support only -> support, oppose only ->
oppose, both or mixed -> mixed, nothing -> irrelevant).
"""
import csv, json, os, sys, collections, datetime as dt
from pathlib import Path
import numpy as np
import pandas as pd
csv.field_size_limit(10 ** 9)
ITEMS = ['GenSupp', 'GrdSupp', 'AirSupp', 'NavSupp', 'GenOpp', 'GrdOpp', 'AirOpp', 'NavOpp']
LABS = ['grok', 'luna', 'gemini']
CN = {'support': 1.0, 'mixed': 0.5, 'oppose': 0.0, 'irrelevant': np.nan}
NAME = os.environ.get('PILOT', 'cmc')
PCFG = {'cmc': dict(pre='cm', cids=['196'], admin_date='1962-10-22'),
        'vn': dict(pre='vn', cids=['210', '213', '10121'], admin_date=None),
        'leb': dict(pre='lb', cids=['10104'], admin_date=None),
        'gulf': dict(pre='gf', cids=['393'], admin_date=None),
        # Dien Bien Phu: the administration explored intervention only on conditions and then held back, so
        # "supports_admin" is not a direction (admin_date in the future -> every such row is admin_pre)
        'dbp': dict(pre='db', cids=['145'], admin_date='9999-12-31')}[NAME]
_p = os.environ.get('TAGPRE', PCFG['pre'])   # Dec 8 re-code: TAGPRE=c2 (CMC) / v2 (Vietnam)
TAG = {'first': _p + 'f', 'third': _p + 't', 'pres': _p + 'p', 'bill': _p + 'b', 'letter': _p + 'l', 'report': _p + 'r'}
if NAME == 'dbp': TAG['pres'] = 'dbpp'
if os.environ.get('TAG_BILL'): TAG['bill'] = os.environ['TAG_BILL']   # re-code reuses the first-run bill labels
V2 = _p + 'f2'
res, pdir, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)

P = pd.read_csv(pdir / f'{NAME}_pilot_csumf.csv', dtype=str, keep_default_na=False)
S = pd.read_csv(pdir / f'{NAME}_pilot_sidecar.csv', dtype=str, keep_default_na=False)
H = list(P.columns)
S = S.set_index('uid')
P['family'] = P.uid.map(S.family)
P['unit'] = [S.at[u, 'unit'] if S.at[u, 'unit'] else u for u in P.uid]
rep = {'rows_102col': len(P), 'rows_by_corpus': P.corpus.value_counts().to_dict()}

R, runinfo = {}, {}
for tag in list(TAG.values()) + [V2]:
    for m in LABS + ['opus']:
        for sch in ('tri', '8item'):
            f = res / f'{tag}_{m}_{sch}.jsonl'
            if not f.exists(): continue
            d = {}
            for l in open(f):
                if l.strip():
                    o = json.loads(l); d[str(o['speech_id'])] = o
            R[(tag, m, sch)] = d
            runinfo[m] = dt.date.fromtimestamp(f.stat().st_mtime).isoformat()
            rep.setdefault('results', {})[f'{tag}_{m}_{sch}'] = dict(units=len(d), errors=sum(1 for o in d.values() if o.get('error')))


def get(tag, m, sch, unit):
    return (R.get((tag, m, sch)) or {}).get(unit) or {}


W = P.copy()
for m in LABS:
    W[f'{m}_tri_class'] = [get(TAG[f], m, 'tri', u).get('classification') or '' for f, u in zip(W.family, W.unit)]
    W[f'{m}_tri_num'] = W[f'{m}_tri_class'].map(lambda c: '' if c in ('', 'irrelevant') else str(CN[c]))
    W[f'{m}_tri_conf'] = [str(get(TAG[f], m, 'tri', u).get('confidence') or '') for f, u in zip(W.family, W.unit)]
    W[f'{m}_tri_kq'] = [get(TAG[f], m, 'tri', u).get('key_quote') or '' for f, u in zip(W.family, W.unit)]
    for k in ITEMS:
        W[f'{m}_8_{k}'] = ['' if get(TAG[f], m, '8item', u).get(k) is None else str(int(get(TAG[f], m, '8item', u)[k]))
                           for f, u in zip(W.family, W.unit)]
    W[f'{m}_8_conf'] = [str(get(TAG[f], m, '8item', u).get('confidence') or '') for f, u in zip(W.family, W.unit)]
    W[f'{m}_8_kq'] = [get(TAG[f], m, '8item', u).get('key_quote') or '' for f, u in zip(W.family, W.unit)]


def ensemble(df, cols):
    cnt = pd.DataFrame({c: sum((df[col] == c).astype(int) for col in cols) for c in ['support', 'oppose', 'mixed', 'irrelevant']})
    mx, win = cnt.max(axis=1), cnt.idxmax(axis=1)
    return np.where(mx >= 2, win, np.where(mx >= 1, 'irrelevant', ''))


W['ensemble_tri_class'] = ensemble(W, [f'{m}_tri_class' for m in LABS])
W['ensemble_tri_num'] = W.ensemble_tri_class.map(lambda c: '' if c in ('', 'irrelevant') else str(CN[c]))
for k in ITEMS:
    s = sum(pd.to_numeric(W[f'{m}_8_{k}'], errors='coerce').fillna(0) for m in LABS)
    W[f'ensemble_8_{k}'] = (s >= 2).astype(int).astype(str)
W['OpenAI_Model'] = 'GPT-5.6 Luna'; W['xAI_Model'] = 'grok-4-fast-non-reasoning'; W['Google_Model'] = 'gemini-3.5-flash-lite'
W['OpenAI_run_date'] = runinfo.get('luna', ''); W['xAI_run_date'] = runinfo.get('grok', ''); W['Google_run_date'] = runinfo.get('gemini', '')
W[H].to_csv(out / f'{NAME}_pilot_csumf_labeled.csv', index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')

# ---------------------------------------------------------------- unit table
U = W.drop_duplicates('unit').copy()
U['source'] = U.uid.map(S.source); U['doc_id'] = U.uid.map(S.doc_id)
for m in LABS:
    U[f'{m}_v2'] = [get(V2, m, 'tri', u).get('classification') or '' if f == 'first' else '' for f, u in zip(U.family, U.unit)]
U['ensemble_v2'] = np.where(U.family == 'first', ensemble(U, [f'{m}_v2' for m in LABS]), '')
# Opus tiebreaker (statements_tiebreak.py): three-way splits and one-of-three relevance calls take Opus's label
from statements_tiebreak import ens_tb as _tb
U['opus_tri_class'] = [get(TAG[f], 'opus', 'tri', u).get('classification') or '' for f, u in zip(U.family, U.unit)]
U['ens_tb'] = [(_tb([a, b, c], o or None) if a and b and c else e) for a, b, c, o, e in
               zip(U.luna_tri_class, U.gemini_tri_class, U.grok_tri_class, U.opus_tri_class, U.ensemble_tri_class)]
U['medium'] = np.select([U.document_type.str.contains('executive'), U.document_type.str.contains('unpublished'),
                         U.document_type.str.contains('hearing'), U.source == 'kennedy_tapes', U.source == 'cq_almanac',
                         U.source == 'frus', U.source == 'presidency_project', U.source == 'proquest_bills'],
                        ['EXEC', 'HEARING_UNPUB', 'HEARING', 'TAPE', 'CQ', 'FRUS', 'PRES', 'BILL'], 'OTHER')
keep = ['unit', 'family', 'medium', 'source', 'doc_id', 'date', 'icpsr', 'lawmaker', 'party', 'document_type'] + \
       [f'{m}_tri_class' for m in LABS] + ['ensemble_tri_class', 'opus_tri_class', 'ens_tb'] + [f'{m}_v2' for m in LABS] + ['ensemble_v2'] + \
       [f'{m}_tri_kq' for m in LABS] + ['text']
U[keep].to_csv(out / f'{NAME}_pilot_units.csv', index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')


def dist(s): return {k: int(v) for k, v in s.value_counts().items()}


PRESENT = [m for m in LABS if (U[f'{m}_tri_class'] != '').any()]
rep['models_present'] = PRESENT
rep['units_by_medium'] = dist(U.medium)
rep['ensemble_by_medium'] = {md: dist(g.ensemble_tri_class) for md, g in U.groupby('medium')}
rep['ens_tb_by_medium'] = {md: dist(g.ens_tb) for md, g in U.groupby('medium')}
rep['ensemble_v2_by_medium'] = {md: dist(g.ensemble_v2) for md, g in U[U.family == 'first'].groupby('medium')}
rep['model_by_medium'] = {md: {m: dist(g[f'{m}_tri_class']) for m in PRESENT} for md, g in U.groupby('medium')}
X = U[(U[[f'{m}_tri_class' for m in PRESENT]] != '').all(axis=1)]
rep['all_models_agree_share'] = {md: round(float((g[[f'{m}_tri_class' for m in PRESENT]].nunique(axis=1) == 1).mean()), 3)
                                 for md, g in X.groupby('medium')}
F = U[U.family == 'first']
ch = F[(F.ensemble_tri_class != '') & (F.ensemble_v2 != '')]
rep['v1_vs_v2'] = dict(units=len(ch), changed=int((ch.ensemble_tri_class != ch.ensemble_v2).sum()),
                       crosstab={f'{a}->{b}': int(n) for (a, b), n in ch.groupby(['ensemble_tri_class', 'ensemble_v2']).size().items() if a != b},
                       by_model={m: int((F[f'{m}_tri_class'] != F[f'{m}_v2']).sum()) for m in PRESENT})
rep['bills'] = U[U.family == 'bill'][['unit', 'date', 'lawmaker'] + [f'{m}_tri_class' for m in PRESENT] + ['ensemble_tri_class']].to_dict('records')


# ---------------------------------------------------------------- Opus comparison (lawmaker x document)
def collapse(cls):
    s = set(cls) - {'irrelevant', ''}
    if not s: return 'irrelevant'
    if s == {'support'}: return 'support'
    if s == {'oppose'}: return 'oppose'
    return 'mixed'


def odir(r):
    if r.stance == 'hawk': return 'support'
    if r.stance == 'dove': return 'oppose'
    if r.stance == 'supports_admin': return 'support' if not PCFG['admin_date'] or str(r.date) >= PCFG['admin_date'] else 'admin'
    return None


def ocollapse(ds):
    s = set(d for d in ds if isinstance(d, str) and d)   # unclear rows are None, NaN after groupby
    if not s: return 'unclear'
    if s == {'admin'}: return 'admin_pre'
    s -= {'admin'}
    return 'support' if s == {'support'} else 'oppose' if s == {'oppose'} else 'mixed'


op = os.environ.get('OPUS_POS')
if op and Path(op).exists():
    O = pd.read_csv(op, dtype=str, keep_default_na=False)
    if 'force_stance' in O.columns:   # frus_all_lawmaker_positions.csv (all-crises FRUS run): to the pilot format
        O = O[O.crisno.isin(PCFG['cids'])].copy()
        O['stance'] = O.force_stance; O['source_family'] = 'frus'; O['source_id'] = O.vol + '/' + O.doc
    if 'source_family' in O.columns:   # Opus pilot codes (Vietnam, Lebanon): FRUS / CQ / hearing rows in the window
        O = O[O.source_family.isin(['frus', 'cq', 'hearing'])].copy()
        if 'in_crisis_window' in O.columns: O = O[O.in_crisis_window == 'True']
        O['medium'] = O.source_family.str.upper()
        O['doc_id'] = np.where(O.medium == 'FRUS', O.url.str.extract(r'historicaldocuments/([^/]+/d\d+)')[0], O.source_id)
    O = O[O.medium.isin(['HEARING', 'EXEC', 'TAPE', 'FRUS', 'CQ']) & (O.icpsr != '')].copy()
    O['icpsr'] = O.icpsr.str.replace(r'\.0$', '', regex=True)
    O['key'] = np.where(O.medium == 'EXEC', 'EXEC|' + O.icpsr, O.medium.replace({'HEARING': 'HRG'}) + '|' + O.doc_id + '|' + O.icpsr)
    O['d'] = [odir(r) for r in O.itertuples()]
    OK = O.groupby('key').agg(medium=('medium', 'first'), doc_id=('doc_id', 'first'), icpsr=('icpsr', 'first'),
                              lawmaker=('lawmaker', 'first'), opus=('d', lambda s: ocollapse(list(s))),
                              opus_stances=('stance', lambda s: ';'.join(sorted(set(s)))), opus_quote=('quote', 'first'))
    M = U[U.medium.isin(['EXEC', 'HEARING', 'HEARING_UNPUB', 'TAPE', 'FRUS', 'CQ'])].copy()
    M['key'] = np.where(M.medium == 'EXEC', 'EXEC|' + M.icpsr,
                        M.medium.replace({'HEARING': 'HRG', 'HEARING_UNPUB': 'HRG'}) + '|' + M.doc_id + '|' + M.icpsr)
    agg = {f'{c}': (c, lambda s: collapse(list(s))) for c in [f'{m}_tri_class' for m in PRESENT] + ['ensemble_tri_class', 'ens_tb', 'ensemble_v2'] + [f'{m}_v2' for m in PRESENT]}
    MK = M.groupby('key').agg(n_units=('unit', 'size'), m_medium=('medium', 'first'), **agg)
    J = OK.join(MK, how='outer')
    J['medium'] = J.medium.fillna(J.m_medium.replace({'HRG': 'HEARING', 'HEARING_UNPUB': 'HEARING'}))
    J['in_pilot'] = J.n_units.notna()
    J['opus'] = J.opus.fillna('not_coded')
    J.reset_index().to_csv(out / f'{NAME}_pilot_opus_pairs.csv', index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
    oc = {}
    for md, g in J.groupby('medium'):
        e = {}
        gi = g[g.in_pilot]
        e['opus_pairs'] = int((g.opus != 'not_coded').sum()); e['opus_pairs_found_in_pilot'] = int(((g.opus != 'not_coded') & g.in_pilot).sum())
        e['opus_by_class'] = dist(gi.opus)
        for lab in ['ensemble_tri_class', 'ens_tb', 'ensemble_v2'] + [f'{m}_tri_class' for m in PRESENT]:
            if lab == 'ensemble_v2' and md not in ('HEARING', 'EXEC', 'TAPE'): continue
            pos = gi[gi.opus.isin(['support', 'oppose', 'mixed', 'admin_pre'])]
            dirn = gi[gi.opus.isin(['support', 'oppose'])]
            rel = dirn[dirn[lab].isin(['support', 'oppose', 'mixed'])]
            e[lab] = dict(recall_on_opus_positions=f"{int(pos[lab].isin(['support','oppose','mixed']).sum())}/{len(pos)}",
                          directional_pairs=len(dirn), labelled=len(rel),
                          same=int((rel[lab] == rel.opus).sum()), mixed=int((rel[lab] == 'mixed').sum()),
                          opposite=int(((rel[lab] == 'support') & (rel.opus == 'oppose') | (rel[lab] == 'oppose') & (rel.opus == 'support')).sum()),
                          on_admin_pre=dist(gi[gi.opus == 'admin_pre'][lab]), on_unclear=dist(gi[gi.opus == 'unclear'][lab]),
                          relevant_where_opus_did_not_code=int((g[~(g.opus != 'not_coded')][lab].isin(['support', 'oppose', 'mixed'])).sum()))
        oc[md] = e
    rep['opus'] = oc

pp, pdd = os.environ.get('OPUS_PRES'), os.environ.get('OPUS_PRES_DOCS')
if pp and Path(pp).exists():
    Q = pd.read_csv(pp, dtype=str, keep_default_na=False); Q = Q[Q.crisno.isin(PCFG['cids'])]
    qd = Q.groupby('app_node').force_stance.apply(lambda s: collapse(['support' if x in ('favors_force', 'threatens_force') else 'oppose' if x == 'restraint' else '' for x in s]))
    D = U[U.medium == 'PRES'].copy(); D['node'] = D.doc_id
    D['opus'] = D.node.map(qd).fillna('irrelevant (reviewed, no statement row)' if pdd else 'not_coded')
    D[['unit', 'date', 'node', 'opus'] + [f'{m}_tri_class' for m in PRESENT] + ['ensemble_tri_class'] + [f'{m}_tri_kq' for m in PRESENT]] \
        .to_csv(out / f'{NAME}_pilot_pres_docs.csv', index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
    D['o2'] = D.opus.where(D.opus.isin(['support', 'oppose', 'mixed']), 'irrelevant')
    rep['presidential'] = dict(docs=len(D), crosstab={f'opus {a} / ensemble {b}': int(n) for (a, b), n in D.groupby(['o2', 'ensemble_tri_class']).size().items()},
                               same=int((D.o2 == D.ensemble_tri_class).sum()))

json.dump(rep, open(out / f'{NAME}_pilot_comparison.json', 'w'), indent=1, default=str)
md = [f'# {NAME.upper()} all-sources pilot: three-model labels', '', f"Models present: {', '.join(PRESENT)}", '',
      '## Ensemble labels by medium (base prompts)', '']
for k, v in rep['ensemble_by_medium'].items(): md.append(f'- {k}: {v}')
md += ['', '## First-person prompt with wording-fight lines (v2)', '', f"- {rep['v1_vs_v2']}", '']
for k, v in rep['ensemble_v2_by_medium'].items(): md.append(f'- {k}: {v}')
md += ['', '## All models agree (share of units)', '', f"- {rep['all_models_agree_share']}", '']
if 'opus' in rep:
    md += ['## Against Opus (lawmaker x document)', '']
    for k, v in rep['opus'].items(): md.append(f'### {k}\n\n```\n{json.dumps(v, indent=1)}\n```\n')
if 'presidential' in rep: md += ['## Presidential statements vs Presidency Project codes', '', f"- {rep['presidential']}", '']
md += ['## Bills (one unit per bill)', '']
for b in rep['bills']: md.append(f"- {b}")
open(out / f'{NAME}_pilot_comparison.md', 'w').write('\n'.join(md) + '\n')
print(json.dumps({k: rep[k] for k in ('models_present', 'units_by_medium', 'ensemble_by_medium')}, indent=1))
