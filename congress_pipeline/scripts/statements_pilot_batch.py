"""Run the CSUMF three-model batch machinery (06_code/war_batch.py) on the CMC all-sources pilot corpora, one corpus
(and output tag) per prompt family, without editing war_batch.py.

Run from the directory used for the summer runs (it holds .env with the three API keys, data/ and out/), with this
file, statements_pilot_prompts.py and the cmc_corpus_*.csv files in one folder (PILOT_DIR, default = this file's
folder), and 06_code (war_batch.py, quorum_tri_pilot.py, quorum_8item.py, src/) on CSUMF_CODE:

  python3 cmc_pilot/statements_pilot_batch.py submit            # every run x luna/gemini/grok x its schemes
  python3 cmc_pilot/statements_pilot_batch.py status
  python3 cmc_pilot/statements_pilot_batch.py retrieve          # safe to repeat; appends only new results
  (add run names after the command to limit it, e.g. ... submit cmc_bill)

Outputs: out/<tag>_<provider>_<scheme>.jsonl keyed by speech_id; tags below. Re-running submit skips chunks already
submitted (war_batch manifests in data/).
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.environ.get('CSUMF_CODE', os.path.expanduser('~/Documents/CSUMF_WARS_RELEASE/06_code'))
for p in (HERE, CODE):
    if p not in sys.path: sys.path.insert(0, p)
import war_batch as wb
from statements_pilot_prompts import config

PILOT = os.environ.get('PILOT_DIR', HERE)
RUNS = {  # run name: (prompt family, output tag, corpus file, schemes)
    'cmc_first':    ('first',    'cmf',  'cmc_corpus_first.csv', ('tri', '8item')),
    'cmc_first_v2': ('first_v2', 'cmf2', 'cmc_corpus_first.csv', ('tri',)),
    'cmc_third':    ('third',    'cmt',  'cmc_corpus_third.csv', ('tri', '8item')),
    'cmc_pres':     ('pres',     'cmp',  'cmc_corpus_pres.csv',  ('tri', '8item')),
    'cmc_bill':     ('bill',     'cmb',  'cmc_corpus_bill.csv',  ('tri', '8item')),
    'cmc_report':   ('report',   'cmr',  'cmc_corpus_report.csv', ('tri', '8item')),
    # Vietnam 1964-65 pilot (crises 210 Tonkin, 213 Pleiku, 10121 escalation)
    'vn_first':     ('first',    'vnf',  'vn_corpus_first.csv',  ('tri', '8item')),
    'vn_first_v2':  ('first_v2', 'vnf2', 'vn_corpus_first.csv',  ('tri',)),
    'vn_third':     ('third',    'vnt',  'vn_corpus_third.csv',  ('tri', '8item')),
    'vn_pres':      ('pres',     'vnp',  'vn_corpus_pres.csv',   ('tri', '8item')),
    'vn_bill':      ('bill',     'vnb',  'vn_corpus_bill.csv',   ('tri', '8item')),
    'vn_report':    ('report',   'vnr',  'vn_corpus_report.csv', ('tri', '8item')),
    'vn_letter':    ('letter',   'vnl',  'vn_corpus_letter.csv', ('tri', '8item')),
    # Re-code after the Dec 7 fixes (corpus v2.3 + prompt v2; run from cmc_pilot_v2 / vn_pilot_v2 folders with
    # PROMPT_V=2, the default). Bills are unchanged and keep their first-run labels.
    'cmc2_first':    ('first',    'c2f',  'cmc_corpus_first.csv', ('tri', '8item')),
    'cmc2_first_v2': ('first_v2', 'c2f2', 'cmc_corpus_first.csv', ('tri',)),
    'cmc2_third':    ('third',    'c2t',  'cmc_corpus_third.csv', ('tri', '8item')),
    'cmc2_pres':     ('pres',     'c2p',  'cmc_corpus_pres.csv',  ('tri', '8item')),
    'vn2_first':     ('first',    'v2f',  'vn_corpus_first.csv',  ('tri', '8item')),
    'vn2_first_v2':  ('first_v2', 'v2f2', 'vn_corpus_first.csv',  ('tri',)),
    'vn2_third':     ('third',    'v2t',  'vn_corpus_third.csv',  ('tri', '8item')),
    'vn2_pres':      ('pres',     'v2p',  'vn_corpus_pres.csv',   ('tri', '8item')),
    'vn2_letter':    ('letter',   'v2l',  'vn_corpus_letter.csv', ('tri', '8item')),
    # Lebanon 1983-84 pilot (crisis 10104), built on the v2.3 corpus with prompt v2; run from ~/css-relabel/leb_pilot
    'leb_first':     ('first',    'lbf',  'leb_corpus_first.csv',  ('tri', '8item')),
    'leb_first_v2':  ('first_v2', 'lbf2', 'leb_corpus_first.csv',  ('tri',)),
    'leb_third':     ('third',    'lbt',  'leb_corpus_third.csv',  ('tri', '8item')),
    'leb_pres':      ('pres',     'lbp',  'leb_corpus_pres.csv',   ('tri', '8item')),
    'leb_bill':      ('bill',     'lbb',  'leb_corpus_bill.csv',   ('tri', '8item')),
    'leb_report':    ('report',   'lbr',  'leb_corpus_report.csv', ('tri', '8item')),
}
_orig = wb.war_config


def _cfg(w):
    if w in RUNS:
        fam, tag, f, _ = RUNS[w]
        return config(fam, tag, os.path.join(PILOT, f))
    return _orig(w)


wb.war_config = _cfg
PROVS = ('luna', 'gemini', 'grok')

if __name__ == '__main__':
    cmd = sys.argv[1]
    for w in (sys.argv[2:] or list(RUNS)):
        fam, tag, f, schemes = RUNS[w]
        if not os.path.exists(os.path.join(PILOT, f)):
            print(f'{w}: no corpus file {f}, skipped', flush=True); continue
        if cmd == 'status':
            print(f'== {w} ({tag})', flush=True); wb.status(w); continue
        for p in PROVS:
            for s in schemes:
                print(f'== {cmd} {w} ({tag}) {p} {s}', flush=True)
                try:
                    if cmd == 'submit': wb.submit(w, p, s)
                    elif cmd == 'retrieve': wb.retrieve(w, p, s)
                except Exception as e:
                    print(f'ERROR {w} {p} {s}: {str(e)[:300]}', flush=True)
