"""Fill the CSUMF label columns of the full-run statement file from the three-model run and the tiebreaker (2026-12-08).

Usage: python3 full_labels.py RESULTS_DIR FULL_DIR OUTDIR
       PREFIX=war python3 full_labels.py RESULTS_DIR WAR_DIR OUTDIR   (war files: war_csumf.csv + war_sidecar.csv,
               tags x<war letter><family letter> as in statements_war_batch.py; outputs war_csumf_labeled.csv etc.)
  RESULTS_DIR  <tag>_<luna|gemini|grok>_tri.jsonl (statements_pilot_batch.py retrieve) and <tag>_<tb>_tri.jsonl
               (statements_tiebreak.py retrieve; tb = opus unless env TB=sonnet|haiku). Tags: af first person,
               at third person, al letters by lawmakers, ap presidential, ab bills, ar report views.
  FULL_DIR     all_csumf.csv + all_sidecar.csv (all_build.py / all_merge.py)
Writes OUTDIR/all_csumf_labeled.csv: the 102 CSUMF columns, label blocks filled as build_quorum_wide.py does
(per model tri class / num / conf / kq; ensemble = CSUMF 2-of-3 rule, no majority -> irrelevant; the 8-item columns
stay empty: tripartite-only run). A bill or report-view unit's labels go to every sponsor / cosponsor / signer row.
OUTDIR/all_labels_sidecar.csv: uid, unit, family, tag, kind (split3 / one_rel / ''), ens, tiebreak label, ens_tb
(ens with three-way splits and one-of-three relevance calls decided by the tiebreaker), served models.
env EXCLUDE=flags.csv (service_check.py): rows whose speech_id is listed are left out of the labelled file and
written to OUTDIR/<prefix>_csumf_excluded_service.csv (statements dated when the lawmaker was not in Congress).
OUTDIR/full_labels_log.json: counts, errors, missing labels, label distributions.
Model columns: the model each provider reports in its responses when the results keep it, else the requested name;
xAI serves the retired grok-4-fast-non-reasoning as grok-4.3 (reasoning none), so xAI_Model says both.
"""
import csv, datetime as dt, json, os, sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from statements_tiebreak import norm, ens, ens_tb, kind
csv.field_size_limit(10 ** 9)

TAGS = {'first': 'af', 'third': 'at', 'letter': 'al', 'pres': 'ap', 'bill': 'ab', 'report': 'ar'}
LABS = ['grok', 'luna', 'gemini']
CN = {'support': '1.0', 'mixed': '0.5', 'oppose': '0.0'}
MODEL_DEFAULT = {'luna': 'gpt-5.6-luna', 'gemini': 'gemini-3.5-flash-lite',
                 'grok': 'grok-4.3 (requested grok-4-fast-non-reasoning, retired 2026-05-15; served as grok-4.3, reasoning none)'}
TB = os.environ.get('TB', 'opus')   # Michael Dec 8 14:27 UTC: Opus tiebreak on three-way splits only
PREFIX = os.environ.get('PREFIX', 'all')
EXCLUDE = os.environ.get('EXCLUDE', '')   # service_check.py output: rows dated when the lawmaker was not in Congress
TB_ONE = os.environ.get('TB_ONE', '0') == '1'   # one-of-three relevance calls stay irrelevant (CSUMF rule) unless TB_ONE=1
WL = {'wwi': '1', 'wwii': '2', 'korea': 'k', 'vietnam': 'v', 'gulf': 'g', 'afghanistan': 'a', 'iraq': 'i'}
FL = {'first': 'f', 'third': 't', 'pres': 'p', 'bill': 'b', 'report': 'r', 'letter': 'l'}
ALLTAGS = list(TAGS.values()) + ['ax'] if PREFIX == 'all' else [f'x{w}{f}' for w in WL.values() for f in FL.values()]


def load(path):
    d, err = {}, 0
    if not path.exists(): return d, None, 0, ''
    for line in open(path):
        if not line.strip(): continue
        try: o = json.loads(line)
        except ValueError: err += 1; continue
        if o.get('error'): err += 1
        d[str(o['speech_id'])] = o
    return d, dt.date.fromtimestamp(path.stat().st_mtime).isoformat(), err, \
        next((o.get('served_model') for o in d.values() if o.get('served_model')), '')


def main(res, full, out):
    res, full, out = Path(res), Path(full), Path(out); out.mkdir(parents=True, exist_ok=True)
    W = pd.read_csv(full / f'{PREFIX}_csumf.csv', dtype=str, keep_default_na=False)
    COLS = list(W.columns)
    S = pd.read_csv(full / f'{PREFIX}_sidecar.csv', dtype=str, keep_default_na=False,
                    usecols=['uid', 'family', 'unit'] + (['war'] if PREFIX == 'war' else [])).set_index('uid')
    W['family'] = W.uid.map(S.family).fillna('')
    W['unit'] = [u2 if u2 else u for u, u2 in zip(W.uid, W.uid.map(S.unit).fillna(''))]
    if EXCLUDE:   # former lawmakers in executive posts, witnesses matched to an ex-member's id: not lawmaker statements
        X = set(pd.read_csv(EXCLUDE, dtype=str, usecols=['speech_id']).speech_id)
        drop = W.uid.isin(X) | W.unit.isin(X)
        W[drop][COLS].to_csv(out / f'{PREFIX}_csumf_excluded_service.csv', index=False, quoting=csv.QUOTE_ALL,
                             lineterminator='\n')
        W = W[~drop].reset_index(drop=True)
    if PREFIX == 'war':
        wr = W.uid.map(S.war).fillna('')
        W['tag'] = ['x' + WL[w] + FL[f] if w in WL and f in FL else '' for w, f in zip(wr, W.family)]
    else:
        W['tag'] = W.family.map(TAGS).fillna('')
    log = dict(rows=len(W), excluded_service=int(drop.sum()) if EXCLUDE else 0, rows_by_family=W.family.value_counts().to_dict(), results={})
    R, dates, served = {}, {}, {}
    for tag in ALLTAGS:
        for m in LABS + [TB]:
            d, day, err, sm = load(res / f'{tag}_{m}_tri.jsonl')
            R[(tag, m)] = d
            if day: dates[m] = max(dates.get(m, ''), day)
            if sm: served[m] = sm
            if d: log['results'][f'{tag}_{m}'] = dict(units=len(d), errors=err)
    if PREFIX == 'all':   # CQ 2000s add-on (all_third_cq2000, tag ax) is third-person: same tag family as 'at'
        for m in LABS + [TB]:
            R[('at', m)] = {**(R.get(('at', m)) or {}), **(R.get(('ax', m)) or {})}
    get = lambda tag, m, u: (R.get((tag, m)) or {}).get(u) or {}
    for m in LABS:
        o = [get(t, m, u) for t, u in zip(W.tag, W.unit)]
        W[f'{m}_tri_class'] = [norm(x.get('classification')) if not x.get('error') else '' for x in o]
        W[f'{m}_tri_num'] = W[f'{m}_tri_class'].map(lambda c: CN.get(c, ''))
        W[f'{m}_tri_conf'] = [str(x.get('confidence') or '') for x in o]
        W[f'{m}_tri_kq'] = [x.get('key_quote') or '' for x in o]
    have = (W[[f'{m}_tri_class' for m in LABS]] != '').any(axis=1)
    lab = W[[f'{m}_tri_class' for m in LABS]].replace('', 'irrelevant').values.tolist()
    W['ensemble_tri_class'] = np.where(have, [ens(x) for x in lab], '')
    W['ensemble_tri_num'] = W.ensemble_tri_class.map(lambda c: CN.get(c, ''))
    W['kind'] = np.where(have, [kind(x) for x in lab], '')
    W['tb'] = [norm(get(t, TB, u).get('classification')) if not get(t, TB, u).get('error') else '' for t, u in zip(W.tag, W.unit)]
    W['ens_tb'] = np.where(have, [ens_tb(x, b or None, one=TB_ONE) for x, b in zip(lab, W.tb)], '')
    W['OpenAI_Model'] = np.where(have, served.get('luna') or MODEL_DEFAULT['luna'], '')
    W['xAI_Model'] = np.where(have, MODEL_DEFAULT['grok'], '')
    W['Google_Model'] = np.where(have, served.get('gemini') or MODEL_DEFAULT['gemini'], '')
    W['OpenAI_run_date'] = np.where(have, dates.get('luna', ''), '')
    W['xAI_run_date'] = np.where(have, dates.get('grok', ''), '')
    W['Google_run_date'] = np.where(have, dates.get('gemini', ''), '')
    W[COLS].to_csv(out / f'{PREFIX}_csumf_labeled.csv', index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
    W[['uid', 'unit', 'family', 'tag', 'kind', 'ensemble_tri_class', 'tb', 'ens_tb']].rename(
        columns={'ensemble_tri_class': 'ens', 'tb': f'{TB}_tri_class'}).assign(tiebreak_model=served.get(TB, f'claude-{TB}-5-5')) \
        .to_csv(out / f'{PREFIX}_labels_sidecar.csv', index=False)
    U = W[have].drop_duplicates('unit')
    log.update(rows_labelled=int(have.sum()), rows_unlabelled=int((~have).sum()),
               unlabelled_by_family=W[~have].family.value_counts().to_dict(), units=len(U),
               missing_model_label={m: int((U[f'{m}_tri_class'] == '').sum()) for m in LABS},
               ens=U.ensemble_tri_class.value_counts().to_dict(), ens_tb=U.ens_tb.value_counts().to_dict(),
               kinds=U.kind.value_counts().to_dict(), tiebreak_answered=int((U.tb != '').sum()),
               tiebreak_needed=int(U.kind.isin(['split3', 'one_rel']).sum()), served_models=served, run_dates=dates)
    json.dump(log, open(out / f'{PREFIX}_labels_log.json', 'w'), indent=1)
    print(json.dumps(log, indent=1))


if __name__ == '__main__':
    main(*sys.argv[1:4])
