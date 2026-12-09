"""Fingerprint the prompts of the unidentified-turn runs (Dec 9 2026), so the Mac can confirm they are exactly the
prompts already used: crisis 'first' (all_first, full run) and war '<war>:first' (war_<war>_first, warh_<war>_first).

For every run and scheme (tri, 8item) prints the sha256 and length of the system prompt and of the user message built
from the corpus's first row. Run it twice on the SAME corpus folder, once with this kit's prompt modules and once with
the modules of a run already done (e.g. ~/css-relabel/war2_run, which holds statements_pilot_prompts.py and
statements_war_prompts.py of Dec 8); the two outputs must be identical.

usage: SCRIPTS=<folder with statements_pilot_prompts.py + statements_war_prompts.py> CSUMF_CODE=~/css-relabel \
       python3 unid_check.py CORPUS_DIR > unid_check_<new|old>.csv
"""
import csv, hashlib, os, sys
csv.field_size_limit(10 ** 9)
for p in (os.environ.get('CSUMF_CODE', ''), os.environ['SCRIPTS']):   # SCRIPTS ends up first on sys.path
    if p: sys.path.insert(0, os.path.abspath(os.path.expanduser(p)))
import statements_pilot_prompts as SP
import statements_war_prompts as WP

D = sys.argv[1]
WL = {'wwi': '1', 'wwii': '2', 'korea': 'k', 'vietnam': 'v', 'gulf': 'g', 'afghanistan': 'a', 'iraq': 'i'}
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
runs = [('unid_first', 'uf', 'unid_corpus_first.csv', lambda c: SP.config('first', 'uf', c))]
runs += [(f'warn_{w}_first', f'z{wl}f', f'warn_corpus_{w}_first.csv',
          (lambda w, wl: lambda c: WP.config(w, 'first', f'z{wl}f', c))(w, wl)) for w, wl in WL.items()]
out = csv.writer(sys.stdout)
out.writerow(['run', 'tag', 'scheme', 'system_sha256', 'system_chars', 'user1_sha256', 'user1_chars'])
print(f'# modules: {os.path.abspath(SP.__file__)} {os.path.abspath(WP.__file__)}', file=sys.stderr)
for run, tag, f, mk in runs:
    c = os.path.join(D, f)
    if not os.path.exists(c):
        continue
    cfg = mk(c)
    with open(c, newline='') as fh:
        r = next(row for row in csv.DictReader(fh) if (row.get('text') or '').strip())
    for scheme in ('tri', '8item'):
        u = cfg[scheme]['up'](r)
        out.writerow([run, tag, scheme, h(cfg[scheme]['system']), len(cfg[scheme]['system']), h(u), len(u)])
