"""Compare the three-model hearings pilot (war_batch.py outputs, tag hp) and fill the CSUMF label columns (2026-12-07).

Usage: python3 pilot_compare.py RESULTS_DIR PILOT_DIR OUTDIR
  RESULTS_DIR: hp_{luna,gemini,grok}_{tri,8item}.jsonl from statements_batch.py retrieve
  PILOT_DIR:   hearings_pilot_csumf.csv + hearings_pilot_corpus.csv
Writes OUTDIR/hearings_pilot_csumf_labeled.csv (102 columns, label blocks filled exactly as build_quorum_wide.py
does: per-model tri class/num/conf/kq, 8 items/conf/kq, ensemble = 2-of-3 majority, no majority -> irrelevant,
8-item ensemble item = at least 2 of 3) and OUTDIR/pilot_comparison.json + pilot_comparison.md.

Opus check: Cuban Missiles (cmc_full_positions.csv, HEARING/EXEC rows) and Lebanon 1983 (10104_lawmaker_positions.csv,
source_family hearing) were coded by Opus at lawmaker x hearing level on hawk / supports_admin / dove / unclear.
Model labels are collapsed to lawmaker x hearing (any support and no oppose -> support, etc.) and compared on the
force direction: hawk -> support, dove -> oppose; supports_admin -> support for Lebanon (the administration kept
the Marines in) and left out for Cuba (before Oct 22 the administration argued against force).
"""
import csv, json, sys, collections, datetime as dt
from pathlib import Path
import pandas as pd
import numpy as np
csv.field_size_limit(10 ** 9)
ITEMS = ['GenSupp', 'GrdSupp', 'AirSupp', 'NavSupp', 'GenOpp', 'GrdOpp', 'AirOpp', 'NavOpp']
LABS = ['grok', 'luna', 'gemini']
CN = {'support': 1.0, 'mixed': 0.5, 'oppose': 0.0, 'irrelevant': np.nan}
PROJ = Path('/mnt/project-files')   # Opus files; or set OPUS_CSV to a compact export
res, pdir, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)

P = pd.read_csv(pdir / 'hearings_pilot_csumf.csv', dtype=str, keep_default_na=False)
C = pd.read_csv(pdir / 'hearings_pilot_corpus.csv', dtype=str, keep_default_na=False)
H = list(P.columns)
W = P.set_index('uid')
rep = {'n_rows': len(W)}
runinfo = {}
for m in LABS:
    for sch in ('tri', '8item'):
        f = res / f'hp_{m}_{sch}.jsonl'
        if not f.exists():
            rep[f'{m}_{sch}'] = 'missing'; continue
        rows = [json.loads(l) for l in open(f) if l.strip()]
        d = {}
        for o in rows: d[str(o['speech_id'])] = o          # last write wins (retrieve appends)
        err = sum(1 for o in d.values() if o.get('error'))
        rep[f'{m}_{sch}'] = dict(lines=len(rows), uids=len(d), errors=err, missing=len(set(W.index) - set(d)))
        runinfo[m] = dt.date.fromtimestamp(f.stat().st_mtime).isoformat()
        if sch == 'tri':
            W[f'{m}_tri_class'] = W.index.map(lambda u: (d.get(u) or {}).get('classification') or '')
            W[f'{m}_tri_num'] = W[f'{m}_tri_class'].map(lambda c: '' if c in ('', 'irrelevant') else str(CN[c]))
            W[f'{m}_tri_conf'] = W.index.map(lambda u: str((d.get(u) or {}).get('confidence') or ''))
            W[f'{m}_tri_kq'] = W.index.map(lambda u: (d.get(u) or {}).get('key_quote') or '')
        else:
            for k in ITEMS:
                W[f'{m}_8_{k}'] = W.index.map(lambda u, k=k: '' if (d.get(u) or {}).get(k) is None else str(int((d.get(u) or {}).get(k))))
            W[f'{m}_8_conf'] = W.index.map(lambda u: str((d.get(u) or {}).get('confidence') or ''))
            W[f'{m}_8_kq'] = W.index.map(lambda u: (d.get(u) or {}).get('key_quote') or '')
for m in LABS:   # a model whose batches have not come back yet: empty columns, ensemble from the others
    for col in [f'{m}_tri_class', f'{m}_tri_num', f'{m}_tri_conf', f'{m}_tri_kq', f'{m}_8_conf', f'{m}_8_kq'] + [f'{m}_8_{k}' for k in ITEMS]:
        if col not in W.columns or rep.get(f"{m}_{'tri' if 'tri' in col else '8item'}") == 'missing': W[col] = ''
cnt = {c: sum((W[f'{m}_tri_class'] == c).astype(int) for m in LABS) for c in ['support', 'oppose', 'mixed', 'irrelevant']}
cdf = pd.DataFrame(cnt); mx = cdf.max(axis=1); win = cdf.idxmax(axis=1)
W['ensemble_tri_class'] = np.where(mx >= 2, win, np.where(mx >= 1, 'irrelevant', ''))
W['ensemble_tri_num'] = W.ensemble_tri_class.map(lambda c: '' if c in ('', 'irrelevant') else str(CN[c]))
for k in ITEMS:
    s = sum(pd.to_numeric(W[f'{m}_8_{k}'], errors='coerce').fillna(0) for m in LABS)
    W[f'ensemble_8_{k}'] = (s >= 2).astype(int).astype(str)
W['OpenAI_Model'] = 'GPT-5.6 Luna'; W['xAI_Model'] = 'grok-4-fast-non-reasoning'; W['Google_Model'] = 'gemini-3.5-flash-lite'
W['OpenAI_run_date'] = runinfo.get('luna', ''); W['xAI_run_date'] = runinfo.get('grok', ''); W['Google_run_date'] = runinfo.get('gemini', '')
W = W.reset_index()[H]
W.to_csv(out / 'hearings_pilot_csumf_labeled.csv', index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')

# ---- comparisons
X = W.merge(C[['speech_id', 'pilot_part', 'topic_in_turn', 'hearing_id', 'relevance']].rename(columns={'speech_id': 'uid'}), on='uid')
X['decade'] = X.date.str[:3] + '0s'
def dist(s): return {k: int(v) for k, v in s.value_counts().items()}
rep['tri_distribution'] = {m: dist(X[f'{m}_tri_class']) for m in LABS + ['ensemble'] if (X[f'{m}_tri_class'] != '').any()}
PRESENT = [m for m in LABS if (W[f'{m}_tri_class'] != '').any()]
rep['models_present'] = PRESENT
pairs = {}
for i, a in enumerate(PRESENT):
    for b in PRESENT[i + 1:]:
        ok = (X[f'{a}_tri_class'] != '') & (X[f'{b}_tri_class'] != '')
        ag = (X.loc[ok, f'{a}_tri_class'] == X.loc[ok, f'{b}_tri_class']).mean()
        ra = ((X.loc[ok, f'{a}_tri_class'] != 'irrelevant') == (X.loc[ok, f'{b}_tri_class'] != 'irrelevant')).mean()
        both = ok & (X[f'{a}_tri_class'] != 'irrelevant') & (X[f'{b}_tri_class'] != 'irrelevant')
        same = (X.loc[both, f'{a}_tri_class'] == X.loc[both, f'{b}_tri_class'])
        flip = ((X.loc[both, f'{a}_tri_class'] == 'support') & (X.loc[both, f'{b}_tri_class'] == 'oppose')) | \
               ((X.loc[both, f'{a}_tri_class'] == 'oppose') & (X.loc[both, f'{b}_tri_class'] == 'support'))
        pairs[f'{a}-{b}'] = dict(n=int(ok.sum()), agree_class=round(float(ag), 3), agree_relevance=round(float(ra), 3),
                                 both_relevant=int(both.sum()), same_class_if_both_relevant=int(same.sum()),
                                 support_vs_oppose_flips=int(flip.sum()),
                                 only_a_relevant=int((ok & (X[f'{a}_tri_class'] != 'irrelevant') & (X[f'{b}_tri_class'] == 'irrelevant')).sum()),
                                 only_b_relevant=int((ok & (X[f'{a}_tri_class'] == 'irrelevant') & (X[f'{b}_tri_class'] != 'irrelevant')).sum()))
rep['pairwise_tri'] = pairs
rep['ensemble_note'] = 'ensemble = 2-of-3 majority over the models present; no majority -> irrelevant (build_quorum_wide.py rule)'
X['n_distinct'] = X[[f'{m}_tri_class' for m in PRESENT]].nunique(axis=1)
rep['all_three_agree'] = round(float((X.n_distinct == 1).mean()), 3)
rep['three_way_split'] = int((X.n_distinct == 3).sum())
X['ens_relevant'] = X.ensemble_tri_class.isin(['support', 'oppose', 'mixed'])
rep['relevant_share_by'] = {
    'pilot_part': X.groupby('pilot_part').ens_relevant.mean().round(3).to_dict(),
    'topic_in_turn': X.groupby('topic_in_turn').ens_relevant.mean().round(3).to_dict(),
    'relevance_class': X.groupby('relevance').ens_relevant.mean().round(3).to_dict(),
    'document_type': X.groupby('document_type').ens_relevant.mean().round(3).to_dict(),
    'decade': X.groupby('decade').ens_relevant.mean().round(3).to_dict(),
}
# tri vs 8-item consistency per model (relevant on tri <-> any 8-item flag)
cons = {}
for m in PRESENT:
    any8 = sum(pd.to_numeric(X[f'{m}_8_{k}'], errors='coerce').fillna(0) for k in ITEMS) > 0
    trirel = X[f'{m}_tri_class'].isin(['support', 'oppose', 'mixed'])
    cons[m] = round(float((any8 == trirel).mean()), 3)
rep['tri_vs_8item_relevance_agreement'] = cons
rep['confidence_mean'] = {m: round(float(pd.to_numeric(X[f'{m}_tri_conf'], errors='coerce').mean()), 2) for m in PRESENT}

# Opus check (lawmaker x hearing)
def collapse(cls):
    s = set(cls) - {'irrelevant', ''}
    if not s: return 'irrelevant'
    if s == {'support'}: return 'support'
    if s == {'oppose'}: return 'oppose'
    return 'mixed'
import os
if os.environ.get('OPUS_CSV'):    # compact export of the same rows (crisis_id, hearing_id, icpsr, stance, quote)
    OR = pd.read_csv(os.environ['OPUS_CSV'], dtype=str, keep_default_na=False)
else:
    c = pd.read_csv(PROJ / 'cmc_pilot/cmc_full/cmc_full_positions.csv', dtype=str, keep_default_na=False)
    c = c[c.medium.isin(['HEARING', 'EXEC'])]
    l = pd.read_csv(PROJ / 'congress_pipeline/10104_lawmaker_positions.csv', dtype=str, keep_default_na=False)
    l = l[l.source_family == 'hearing']
    OR = pd.concat([pd.DataFrame(dict(crisis_id='196', hearing_id=c.doc_id, icpsr=c.icpsr, stance=c.stance, quote=c.quote)),
                    pd.DataFrame(dict(crisis_id='10104', hearing_id=l.source_id, icpsr=l.icpsr, stance=l.stance, quote=l.quote))])
OR['icpsr'] = OR.icpsr.str.split('.').str[0]
op = []
for r in OR.itertuples():
    if r.crisis_id == '196': d = {'hawk': 'support', 'dove': 'oppose'}.get(r.stance)
    else: d = {'hawk': 'support', 'supports_admin': 'support', 'dove': 'oppose'}.get(r.stance)
    op.append(dict(crisis_id=r.crisis_id, hearing_id=r.hearing_id, icpsr=r.icpsr, opus=r.stance, opus_dir=d))
O = pd.DataFrame(op)
# statement level: the pilot turn (same hearing, same lawmaker) that contains a 40-character piece of Opus's quote
import re as _re
def _n(t): return _re.sub(r'[^a-z0-9]', '', str(t).lower())
qrows = []
src = [(r.crisis_id, r.hearing_id, r.icpsr, r.stance, r.quote) for r in OR.itertuples()]
XN = X[X.crisis_id.isin(['196', '10104'])].copy(); XN['tn'] = XN.text.map(_n)
for cid, hid, ic, st, q in src:
    qn = _n(q)
    if len(qn) < 30: continue
    pieces = [qn[i:i + 40] for i in range(0, max(1, len(qn) - 40), 40)][:4]
    cand = XN[(XN.crisis_id == cid) & (XN.hearing_id == hid) & (XN.icpsr == ic)]
    for r in cand.itertuples():
        if any(pc in r.tn for pc in pieces):
            qrows.append(dict(uid=r.uid, crisis_id=cid, lawmaker=r.lawmaker, opus=st, quote=q[:200],
                              **{m: getattr(r, f'{m}_tri_class') for m in LABS + ['ensemble']}))
            break
Q = pd.DataFrame(qrows)
Q.to_csv(out / 'pilot_opus_quote_matches.csv', index=False)
rep['opus_quote_matches'] = len(Q)
if len(Q):
    rep['opus_quote_crosstab'] = {m: {f'{a}|{b}': int(v) for (a, b), v in Q.groupby(['opus', m]).size().items()}
                                  for m in LABS + ['ensemble'] if (Q[m] != '').any()}
O = O.groupby(['crisis_id', 'hearing_id', 'icpsr']).agg(opus=('opus', lambda s: '/'.join(sorted(set(s)))),
                                                      opus_dir=('opus_dir', lambda s: collapse([x for x in s if x]) if any(s.notna()) else None)).reset_index()
M = X[X.crisis_id.isin(['196', '10104']) & (X.icpsr != '')].groupby(['crisis_id', 'hearing_id', 'icpsr']).agg(
    **{f'{m}': (f'{m}_tri_class', collapse) for m in PRESENT + ['ensemble']}, n_turns=('uid', 'size')).reset_index()
J = M.merge(O, on=['crisis_id', 'hearing_id', 'icpsr'], how='inner')
J.to_csv(out / 'pilot_opus_pairs.csv', index=False)
oc = {}
for m in PRESENT + ['ensemble']:
    k = J[J.opus_dir.isin(['support', 'oppose'])]
    rel = k[k[m].isin(['support', 'oppose', 'mixed'])]
    oc[m] = dict(pairs_with_opus_direction=len(k), model_relevant=len(rel),
                 same_direction=int((rel[m] == rel.opus_dir).sum()), mixed=int((rel[m] == 'mixed').sum()),
                 opposite=int(((rel[m] == 'support') & (rel.opus_dir == 'oppose')).sum() + ((rel[m] == 'oppose') & (rel.opus_dir == 'support')).sum()))
rep['opus_check'] = oc
rep['opus_pairs_total'] = len(J)
# same lawmaker, same crisis, OTHER media (Opus codes of CR, FRUS, CQ, tapes, news): compact export with
# crisis_id, icpsr, stance (modal hawk/supports_admin/dove/mixed/unclear), sources, n
if os.environ.get('OPUS_LMC'):
    LM = pd.read_csv(os.environ['OPUS_LMC'], dtype=str, keep_default_na=False)
    MM = X[X.icpsr != ''].groupby(['crisis_id', 'icpsr']).agg(
        **{f'{m}': (f'{m}_tri_class', collapse) for m in PRESENT + ['ensemble']}, n_turns=('uid', 'size')).reset_index()
    JL = MM.merge(LM, on=['crisis_id', 'icpsr'], how='inner')
    JL.to_csv(out / 'pilot_opus_other_media_pairs.csv', index=False)
    lc = {'pairs': len(JL)}
    for m in PRESENT + ['ensemble']:
        lc[m] = {f'{a}|{b}': int(v) for (a, b), v in JL.groupby(['stance', m]).size().items()}
        k = JL[JL.stance.isin(['hawk', 'dove']) & JL[m].isin(['support', 'oppose'])]
        lc[m + '_hawkdove_vs_support_oppose'] = dict(n=len(k), same=int(((k.stance == 'hawk') & (k[m] == 'support')).sum() + ((k.stance == 'dove') & (k[m] == 'oppose')).sum()))
    rep['opus_other_media_check'] = lc
json.dump(rep, open(out / 'pilot_comparison.json', 'w'), indent=1)

# eyeball sample
S = X[X.ens_relevant].sample(min(12, int(X.ens_relevant.sum())), random_state=1)
with open(out / 'pilot_comparison.md', 'w') as f:
    f.write('# Hearings pilot: three-model comparison\n\n```\n' + json.dumps(rep, indent=1) + '\n```\n\n## Sample of relevant rows\n\n')
    for r in S.itertuples():
        f.write(f"**{r.uid}** {r.crisis_name}, {r.date}, {r.lawmaker} ({r.party}-{r.state})  \n")
        f.write(f"grok {r.grok_tri_class} / luna {r.luna_tri_class} / gemini {r.gemini_tri_class} -> {r.ensemble_tri_class}  \n")
        f.write(f"kq: {r.luna_tri_kq or r.grok_tri_kq or r.gemini_tri_kq}  \n> {r.text[:600]}\n\n")
    if len(PRESENT) >= 2:   # where the first two models disagree, to judge which reading is right
        a, b = PRESENT[0], PRESENT[1]
        f.write(f'## Disagreements: {a} vs {b}\n\n')
        for lab, mask in ((f'{a} relevant, {b} irrelevant', (X[f'{a}_tri_class'] != 'irrelevant') & (X[f'{b}_tri_class'] == 'irrelevant')),
                          (f'{b} relevant, {a} irrelevant', (X[f'{a}_tri_class'] == 'irrelevant') & (X[f'{b}_tri_class'] != 'irrelevant')),
                          ('support vs oppose', X[f'{a}_tri_class'].isin(['support', 'oppose']) & X[f'{b}_tri_class'].isin(['support', 'oppose']) & (X[f'{a}_tri_class'] != X[f'{b}_tri_class']))):
            D = X[mask]
            f.write(f'### {lab} ({len(D)} rows; up to 6 shown)\n\n')
            for r in D.sample(min(6, len(D)), random_state=2).itertuples():
                f.write(f"**{r.uid}** {r.crisis_name}, {r.date}, {r.lawmaker}: {a} {getattr(r, a + '_tri_class')} ({getattr(r, a + '_tri_kq')[:120]}) / "
                        f"{b} {getattr(r, b + '_tri_class')} ({getattr(r, b + '_tri_kq')[:120]})  \n> {r.text[:450]}\n\n")
print(json.dumps(rep, indent=1))
