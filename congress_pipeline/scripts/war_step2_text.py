"""Step 2 of the whole-war files (Dec 8 2026): assemble one text per NEW war-year hearing from the Chrome/IndexedDB
export (war_hearings_browser.js WEXPORT: war_hearing_text_pKK.jsonl.gz + war_hearing_meta.json), in the same format as
hearings_all/hearing_text_part*.jsonl.gz (id, published, committee, title, n_files, pages, chars, text), with the same
file-picking rule (hearing_build_text.pick: non-overlapping page ranges, longest first, pages joined by form feeds).
Also writes hearing_meta_step2.json (dict by id, the hearings_all meta layout) and exec_ids_step2.csv (published
volumes whose title says "Executive Session(s)", the rule behind hearings_all/exec_sessions/exec_session_volumes.csv).
usage: python3 war_step2_text.py IN_DIR OUT_DIR [NPARTS=6]
"""
import csv, glob, gzip, json, re, sys
from pathlib import Path
from hearing_build_text import pick

IN, OUT = Path(sys.argv[1]), Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
NP = int(sys.argv[3]) if len(sys.argv) > 3 else 6
meta = {m['id']: m for m in json.load(open(IN / 'war_hearing_meta.json'))}
json.dump(meta, open(OUT / 'hearing_meta_step2.json', 'w'))
recs = []
log = csv.writer(open(OUT / 'hearing_text_files_step2.csv', 'w', newline=''))
log.writerow(['hearing_id', 'published', 'subtype', 'wars', 'files_offered', 'files_used', 'pages', 'chars', 'err', 'fetched'])
for fn in sorted(glob.glob(str(IN / 'war_hearing_text_p*.jsonl.gz'))):
    for line in gzip.open(fn, 'rt'):
        r = json.loads(line); m = meta.get(r['id'], {})
        files = r.get('files') or []; use = pick(files)
        text = '\n\f\n'.join(f.get('text') or '' for f in use)
        rec = dict(id=r['id'], published=r.get('published') or m.get('published'), committee=m.get('committee', ''),
                   title=m.get('title', ''), n_files=len(use), pages=sum(f.get('pages') or 0 for f in use),
                   chars=len(text), text=text)
        recs.append(rec)
        log.writerow([r['id'], rec['published'], m.get('subtype', ''), ';'.join(m.get('wars') or []), len(files), len(use),
                      rec['pages'], rec['chars'], r.get('err') or '', r.get('fetched', '')])
recs.sort(key=lambda r: r['id'])
tot = sum(r['chars'] for r in recs); lim = tot / NP; k, cum = 0, 0
fhs = [gzip.open(OUT / f'step2_part{i:02d}.jsonl.gz', 'wt') for i in range(NP)]
for r in recs:
    if cum > lim and k < NP - 1: k += 1; cum = 0
    fhs[k].write(json.dumps(r) + '\n'); cum += r['chars']
for f in fhs: f.close()
EX = re.compile(r'executive session', re.I)
with open(OUT / 'exec_ids_step2.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['hearing_id', 'title', 'published', 'committee'])
    for r in recs:
        m = meta.get(r['id'], {})
        if m.get('subtype') == 'Hearings Published' and EX.search(m.get('title') or ''):
            w.writerow([r['id'], m.get('title'), m.get('published'), m.get('committee')])
print('hearings', len(recs), 'chars', tot, 'parts', NP)
