"""Fingerprint the prompts of the President's private FRUS run (Dec 8 2026) so the Mac can confirm it sends exactly what
was built in the container: for each run and scheme (tri, 8item), sha256 and length of the system prompt and of the user
message for the corpus's first row with text (csv.DictReader, as the batch drivers read it).
usage: CSUMF_CODE=<06_code or ~/css-relabel> PROMPT_V=3 python3 frus_pres_check.py CORPUS_DIR > frus_pres_prompts_sha256.csv
Runs: frus_pres_crises (statements_pilot_batch, family pres_private, tag fq) and war_<war>_pres_private for WWI, WWII,
Korea, Vietnam (statements_war_batch, tags x1q x2q xkq xvq).
"""
import csv, hashlib, os, sys
csv.field_size_limit(10 ** 9)
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.environ.get('CSUMF_CODE', '')):
    if p and p not in sys.path: sys.path.insert(0, p)
import statements_pilot_prompts as SP
import statements_war_prompts as WP
D = sys.argv[1]
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
RUNS = [('frus_pres_crises', 'fq', 'frus_pres_corpus_crises.csv', lambda: SP.config('pres_private', 'fq', 'x'))]
for war, wl in (('wwi', '1'), ('wwii', '2'), ('korea', 'k'), ('vietnam', 'v')):
    RUNS.append((f'war_{war}_pres_private', f'x{wl}q', f'war_corpus_{war}_pres_private.csv',
                 (lambda war=war, wl=wl: WP.config(war, 'pres_private', f'x{wl}q', 'x'))))
w = csv.writer(sys.stdout); w.writerow(['run', 'tag', 'scheme', 'rows', 'system_sha256', 'system_chars', 'user1_sha256', 'user1_chars'])
for run, tag, f, mk in RUNS:
    c = os.path.join(D, f)
    with open(c, newline='', encoding='utf-8') as fh:
        rows = [r for r in csv.DictReader(fh) if (r.get('text') or '').strip()]
    cfg = mk()
    for s in ('tri', '8item'):
        u = cfg[s]['up'](rows[0])
        w.writerow([run, tag, s, len(rows), h(cfg[s]['system']), len(cfg[s]['system']), h(u), len(u)])
