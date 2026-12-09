"""Coding kit for the new-source items (Dec 9 2026): Congress Press releases that Quorum lacks (family 'quorum') and
MediaSum broadcast interview remarks (family 'interview'), crises and wars, tripartite + 8-item, with the same
three-model machinery and Opus split tiebreak as every other new-media run.

Inputs
  RESOURCE_DIR  newsrc_resource.py output: cpress_{crises,wars}_new_wide.csv.gz + cpress_{crises,wars}_new_sidecar.csv.gz
  MEDIASUM_DIR  mediasum_build.py output: mediasum_{crises,wars}_wide.csv.gz + mediasum_{crises,wars}_sidecar.csv.gz
Writes OUTDIR/
  newsrc_corpus_quorum.csv            run newsrc_quorum     (statements_pilot_batch, tag npq)
  newsrc_corpus_interview.csv         run newsrc_interview  (statements_pilot_batch, tag nmi)
  newsrcw_corpus_<war>_quorum.csv     run newsrcw_<war>_quorum     (statements_war_batch, tag q<W>p; Afghanistan, Iraq)
  newsrcw_corpus_<war>_interview.csv  run newsrcw_<war>_interview  (statements_war_batch, tag q<W>m)
  newsrc_kit_log.json                 units, characters and a cost estimate per run and scheme
Corpus columns = the 19 used by every new-media run (unid_build.CORPUS_COLS) (+ names_war, in_crisis_file for wars).

Cost estimate: average prompt size (system + user prompt, from the real configs) relative to the Dec 8 runs, whose
actual cost per 1,000 units is known (crisis tri $1.03 at 8,401 chars, 8-item $1.54 at 11,920; war tri $1.33 at
12,176, 8-item $1.98 at 16,662; all three models, batch prices). Opus split tiebreak adds ~0.4% of units at ~$3.5 per
1,000 splits.
Usage: python3 newsrc_kit.py RESOURCE_DIR MEDIASUM_DIR OUTDIR   (CSUMF_CODE = 06_code, for the prompt modules)
"""
import csv, json, os, sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
CODE = os.environ.get('CSUMF_CODE', os.path.expanduser('~/Documents/CSUMF_WARS_RELEASE/06_code'))
if CODE not in sys.path: sys.path.insert(0, CODE)
import statements_pilot_prompts as P
import statements_war_prompts as WP

CORPUS_COLS = ['speech_id', 'date', 'chamber', 'lastname', 'firstname', 'party', 'state', 'speakerid', 'crisis_id',
               'crisis_name', 'start_date', 'end_date', 'document_type', 'text', 'prev_context', 'target', 'doc_title',
               'lawmaker', 'source']
WAR_EXTRA = ['names_war', 'in_crisis_file']
KW = dict(index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
REF = {('crisis', 'tri'): (8401, 1.03), ('crisis', '8item'): (11920, 1.54),
       ('war', 'tri'): (12176, 1.33), ('war', '8item'): (16662, 1.98)}
WARS = ('afghanistan', 'iraq')
WL = {'afghanistan': 'a', 'iraq': 'i'}
RUNS_CRISIS = {'newsrc_quorum': ('quorum', 'npq', 'newsrc_corpus_quorum.csv'),
               'newsrc_interview': ('interview', 'nmi', 'newsrc_corpus_interview.csv')}
RUNS_WAR = {f'newsrcw_{w}_{f}': (f'{w}:{f}', f'q{WL[w]}{fl}', f'newsrcw_corpus_{w}_{f}.csv')
            for w in WARS for f, fl in (('quorum', 'p'), ('interview', 'm'))}


def corpus(W, S, source, title_of):
    S = S.set_index('uid')
    out = pd.DataFrame({
        'speech_id': W.uid, 'date': W.date, 'chamber': W.chamber,
        'lastname': W.bioname.str.split(',').str[0].str.strip(),
        'firstname': W.bioname.str.split(',', n=1).str[1].fillna('').str.strip(),
        'party': W.party, 'state': W.state, 'speakerid': W.icpsr, 'crisis_id': W.crisis_id,
        'crisis_name': W.crisis_name, 'start_date': W.start_date, 'end_date': W.end_date,
        'document_type': W.document_type, 'text': W.text,
        'prev_context': W.uid.map(S['prev_context']).fillna('') if 'prev_context' in S else '',
        'target': '', 'doc_title': [title_of(S.loc[u]) if u in S.index else '' for u in W.uid],
        'lawmaker': W.lawmaker, 'source': source})
    return out[CORPUS_COLS]


def avg_chars(cfg, df, scheme):
    if not len(df): return 0.0
    rows = df.sample(min(4000, len(df)), random_state=1).to_dict('records')
    return len(cfg[scheme]['system']) + float(np.mean([len(cfg[scheme]['up'](r)) for r in rows]))


def estimate(kind, cfg, df):
    est = {}
    for s in ('tri', '8item'):
        ch = avg_chars(cfg, df, s)
        rc, rd = REF[(kind, s)]
        est[s] = dict(avg_prompt_chars=round(ch), usd=round(len(df) / 1000 * rd * ch / rc, 2))
    est['opus_tiebreak_usd'] = round(len(df) * 0.004 * 3.5 / 1000, 2)
    est['usd_total'] = round(est['tri']['usd'] + est['8item']['usd'] + est['opus_tiebreak_usd'], 2)
    return est


def main(resource_dir, mediasum_dir, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    R, M = Path(resource_dir), Path(mediasum_dir)
    rd = lambda p: pd.read_csv(p, dtype=str, keep_default_na=False)
    cp_title = lambda s: s.get('title', '')
    ms_title = lambda s: f"{s.get('broadcaster', '')} {s.get('program', '')}: {s.get('title', '')}".strip(' :')
    src = {'quorum': {s: (rd(R / f'cpress_{s}_new_wide.csv.gz'), rd(R / f'cpress_{s}_new_sidecar.csv.gz'), 'CongressPress', cp_title)
                      for s in ('crises', 'wars')},
           'interview': {s: (rd(M / f'mediasum_{s}_wide.csv.gz'), rd(M / f'mediasum_{s}_sidecar.csv.gz'), 'MediaSum', ms_title)
                         for s in ('crises', 'wars')}}
    log = {'runs': {}}
    for run, (fam, tag, fn) in RUNS_CRISIS.items():
        W, S, source, tt = src[fam]['crises']
        C = corpus(W, S, source, tt)
        C.to_csv(out / fn, **KW)
        log['runs'][run] = dict(family=fam, tag=tag, corpus=fn, units=len(C), chars=int(C.text.str.len().sum()),
                                estimate=estimate('crisis', P.config(fam, tag, fn), C))
    for run, (fam, tag, fn) in RUNS_WAR.items():
        war, f = fam.split(':')
        W, S, source, tt = src[f]['wars']
        W = W[W.uid.str.split(':').str[0] == war]
        C = corpus(W, S, source, tt)
        cw, _ = src[f]['crises'][0], None
        keys = set(cw.uid.str.split(':', n=1).str[1])
        C['names_war'] = '1'
        C['in_crisis_file'] = W.uid.str.split(':', n=1).str[1].isin(keys).map({True: '1', False: '0'}).values
        C[CORPUS_COLS + WAR_EXTRA].to_csv(out / fn, **KW)
        log['runs'][run] = dict(family=fam, tag=tag, corpus=fn, units=len(C), chars=int(C.text.str.len().sum()),
                                estimate=estimate('war', WP.config(war, f, tag, fn), C) if len(C) else {})
    log['units_total'] = sum(v['units'] for v in log['runs'].values())
    log['usd_total'] = round(sum(v['estimate'].get('usd_total', 0) for v in log['runs'].values()), 2)
    json.dump(log, open(out / 'newsrc_kit_log.json', 'w'), indent=1)
    print(json.dumps(log, indent=1))


if __name__ == '__main__':
    main(*sys.argv[1:4])
