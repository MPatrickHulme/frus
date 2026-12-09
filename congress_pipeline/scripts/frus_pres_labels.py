#!/usr/bin/env python3
"""Unit-level label export for the President's private FRUS series (2026-12-09), in the column layout of the
Mac's new_media_labels_*.csv.gz exports, so fill_labels.py can fill the 102-column frus_pres_*_csumf files.

Usage: python3 frus_pres_labels.py RESULTS_DIR OUTDIR
  RESULTS_DIR  <tag>_<luna|gemini|grok>_<tri|8item>.jsonl and <tag>_opus_tri.jsonl (run_frus_pres.sh collect)
               tags: fq (crises); x1q x2q xkq xvq (WWI, WWII, Korea, Vietnam)
Writes OUTDIR/frus_pres_labels_crises.csv.gz and frus_pres_labels_wars.csv.gz:
  per model tri class / num / conf / kq and 8 items / conf / kq; ensemble_tri = 2-of-3 majority, else irrelevant
  (a missing model answer counts as irrelevant, statements_tiebreak.ens); ensemble_8 item = at least 2 of 3;
  tb_tri_class = Opus on three-way splits (TB_ONE=0); ens_tb = ensemble with splits decided by Opus;
  grok_pending = 1 where Grok has no answer yet (stragglers; patch later by passing a second labels file).
"""
import json, os, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from statements_tiebreak import norm, ens, kind

ITEMS = ['GenSupp', 'GrdSupp', 'AirSupp', 'NavSupp', 'GenOpp', 'GrdOpp', 'AirOpp', 'NavOpp']
LABS = ['luna', 'gemini', 'grok']
CN = {'support': '1.0', 'mixed': '0.5', 'oppose': '0.0'}
SETS = {'crises': ['fq'], 'wars': ['x1q', 'x2q', 'xkq', 'xvq']}
RUN_DATE = '2026-12-08'   # batches submitted 2026-12-08 ~22:20 UTC


def load(p):
    d = {}
    if not p.exists(): return d
    for line in open(p):
        if not line.strip(): continue
        j = json.loads(line.replace('NaN', 'null'))
        if j.get('error'): continue
        d[str(j['speech_id'])] = j          # last valid answer wins
    return d


def s(v):
    return '' if v is None else str(v)


def build(res, tags):
    out = []
    for t in tags:
        T = {m: load(res / f'{t}_{m}_tri.jsonl') for m in LABS}
        E = {m: load(res / f'{t}_{m}_8item.jsonl') for m in LABS}
        O = load(res / f'{t}_opus_tri.jsonl')
        ids = sorted(set().union(*T.values(), *E.values()))
        for i in ids:
            r = {'speech_id': i, 'tag': t}
            labs = []
            for m in LABS:
                a = T[m].get(i)
                c = norm(a.get('classification')) if a else ''
                labs.append(c or 'irrelevant')
                r[f'{m}_tri_class'] = c
                r[f'{m}_tri_num'] = CN.get(c, '')
                r[f'{m}_tri_conf'] = s(a.get('confidence')) if a else ''
                r[f'{m}_tri_kq'] = (a.get('key_quote') or '') if a else ''
                b = E[m].get(i)
                for k in ITEMS:
                    r[f'{m}_8_{k}'] = '' if not b or b.get(k) is None else str(int(b[k]))
                r[f'{m}_8_conf'] = s(b.get('confidence')) if b else ''
                r[f'{m}_8_kq'] = (b.get('key_quote') or '') if b else ''
            e = ens(labs)
            r['ensemble_tri_class'] = e
            r['ensemble_tri_num'] = CN.get(e, '')
            for k in ITEMS:
                n = sum(int(r[f'{m}_8_{k}'] or 0) for m in LABS)
                r[f'ensemble_8_{k}'] = '1' if n >= 2 else '0'
            r['OpenAI_Model'], r['OpenAI_run_date'] = 'GPT-5.6 Luna', RUN_DATE
            r['xAI_Model'], r['xAI_run_date'] = 'grok-4-fast-non-reasoning', RUN_DATE
            r['Google_Model'], r['Google_run_date'] = 'gemini-3.5-flash-lite', RUN_DATE
            k = kind(labs)
            o = norm(O[i].get('classification')) if i in O else ''
            r['tb_tri_class'] = o
            r['split_kind'] = k or 'none'
            et = (o or e) if k == 'split3' else e
            r['ens_tb_class'] = et
            r['ens_tb_num'] = CN.get(et, '')
            r['grok_pending'] = '0' if i in T['grok'] else '1'
            out.append(r)
    return pd.DataFrame(out)


def main(res, outdir):
    res, outdir = Path(res), Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    log = {}
    for name, tags in SETS.items():
        L = build(res, tags)
        L.to_csv(outdir / f'frus_pres_labels_{name}.csv.gz', index=False)
        sp = L.split_kind == 'split3'
        log[name] = dict(units=len(L), grok_pending=int((L.grok_pending == '1').sum()),
                         split3=int(sp.sum()), split3_with_opus=int((sp & (L.tb_tri_class != '')).sum()),
                         ensemble=L.ensemble_tri_class.value_counts().to_dict(),
                         ens_tb=L.ens_tb_class.value_counts().to_dict(),
                         by_tag=L.tag.value_counts().to_dict())
    json.dump(log, open(outdir / 'frus_pres_labels_log.json', 'w'), indent=1)
    print(json.dumps(log, indent=1))


if __name__ == '__main__':
    main(*sys.argv[1:3])
