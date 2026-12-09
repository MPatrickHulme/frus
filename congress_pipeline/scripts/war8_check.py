"""Fingerprint the 8-item WAR prompts so the Mac can confirm it sends exactly what was built here (Dec 8 2026).

For each war x family run, prints run, tag, sha256 and length of the 8-item system prompt, and sha256 and length of
the 8-item user message for the corpus's first row (csv.DictReader, as render_prompts.py does).
usage: CSUMF_CODE=<06_code or ~/css-relabel> python3 war8_check.py CORPUS_DIR > war8_prompts_sha256.csv
       PREFIX=warh for the step-2 hearing runs (warh_corpus_<war>_first.csv, tags y<W>f)
"""
import csv, hashlib, os, sys
csv.field_size_limit(10 ** 9)
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.environ.get('CSUMF_CODE', '')):
    if p and p not in sys.path: sys.path.insert(0, p)
import statements_war_prompts as WP
D = sys.argv[1]
PRE = os.environ.get('PREFIX', 'war'); TL = 'y' if PRE == 'warh' else 'x'
WL = {'wwi': '1', 'wwii': '2', 'korea': 'k', 'vietnam': 'v', 'gulf': 'g', 'afghanistan': 'a', 'iraq': 'i'}
FL = {'first': 'f', 'third': 't', 'pres': 'p', 'bill': 'b', 'report': 'r', 'letter': 'l'}
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
w = csv.writer(sys.stdout); w.writerow(['run', 'tag', 'system_sha256', 'system_chars', 'user1_sha256', 'user1_chars'])
for war, wl in WL.items():
    for fam, fl in FL.items():
        c = os.path.join(D, f'{PRE}_corpus_{war}_{fam}.csv')
        if not os.path.exists(c):
            continue
        cfg = WP.config(war, fam, f'{TL}{wl}{fl}', c)['8item']
        with open(c, newline='') as fh:
            r = next(row for row in csv.DictReader(fh) if (row.get('text') or '').strip())
        u = cfg['up'](r)
        w.writerow([f'{PRE}_{war}_{fam}', f'{TL}{wl}{fl}', h(cfg['system']), len(cfg['system']), h(u), len(u)])
