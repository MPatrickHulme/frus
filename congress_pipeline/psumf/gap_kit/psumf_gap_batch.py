"""PSUMF UCSB gap run (Dec 10 2026): the as-run full-run machinery (statements_pilot_batch.py + statements_pilot_prompts.py
in FULL_RUN_DIR, default ~/css-relabel/full_run; war_batch.py on CSUMF_CODE) on the UCSB documents the Dec 8 build
left out, with the SAME prompts as the UCSB 'ap' run (family 'pres', PROMPT_V=3, tri + 8item). Nothing in the as-run
scripts is edited: this module swaps in its own RUNS and PILOT dir.

  gap_pres      tag apg   gap_corpus_pres_new.csv   78 crises with no UCSB row so far, 13,678 units
                          (APPROVED: Michael typed "OK PSUMF UCSB gap coding up to $110", Dec 10 15:33 UTC)
  gap_cov_pres  tag apc   gap_corpus_pres_cov.csv   57 crises that already had UCSB rows, 3,590 more units
                          (NOT approved yet: submit only after Michael types an OK naming an amount)

Run from ~/css-relabel (holds .env, data/, out/):
  caffeinate -i env CSUMF_CODE=~/css-relabel PILOT_DIR=~/css-relabel/psumf_gap_run PROMPT_V=3 \
      .venv/bin/python psumf_gap_run/psumf_gap_batch.py submit gap_pres      # or status | retrieve
Tiebreak (Opus on split3 + one_rel, TB_ONE=1): the as-run statements_tiebreak.py with TB_BATCH=psumf_gap_batch and
psumf_gap_run on PYTHONPATH, e.g.
  env CSUMF_CODE=~/css-relabel PILOT_DIR=~/css-relabel/psumf_gap_run PROMPT_V=3 TB_BATCH=psumf_gap_batch TB_ONE=1 \
      TB_MODEL=claude-opus-5-5 PYTHONPATH=~/css-relabel/psumf_gap_run \
      .venv/bin/python full_run/statements_tiebreak.py select gap_pres     # then submit | status | retrieve
Outputs: out/apg_<luna|gemini|grok>_<tri|8item>.jsonl, out/apg_opus_tri.jsonl."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
FULL = os.environ.get('FULL_RUN_DIR', os.path.expanduser('~/css-relabel/full_run'))
if FULL not in sys.path: sys.path.insert(0, FULL)
os.environ.setdefault('PILOT_DIR', HERE)
import statements_pilot_batch as _spb   # as-run copy (sets up war_batch on CSUMF_CODE and patches its war_config)
from statements_pilot_prompts import config   # noqa: F401  (statements_tiebreak reads it from here)

wb = _spb.wb
PILOT = os.environ['PILOT_DIR']
_spb.PILOT = PILOT
RUNS = _spb.RUNS          # same dict object the patched war_config reads
RUNS.clear()
RUNS.update({
    'gap_pres':     ('pres', 'apg', 'gap_corpus_pres_new.csv', ('tri', '8item')),
    'gap_cov_pres': ('pres', 'apc', 'gap_corpus_pres_cov.csv', ('tri', '8item')),
})
PROVS = _spb.PROVS

if __name__ == '__main__':
    cmd = sys.argv[1]
    runs = sys.argv[2:]
    if not runs: sys.exit('name the run(s): gap_pres and/or gap_cov_pres')
    for w in runs:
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
