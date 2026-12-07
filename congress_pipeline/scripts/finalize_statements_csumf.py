"""Merge per-part builds of build_statements_csumf.py and draw the three-model pilot (2026-12-07).

Usage: python3 finalize_statements_csumf.py OUTDIR PARTDIR [PARTDIR ...]   (no PARTDIR: redraw the pilot only)

Writes to OUTDIR:
  hearings_core_related_csumf.csv                 in-window rows (CSUMF 102 columns)
  hearings_core_related_csumf_outside_window.csv  same layout, crisis_status before_window / post_crisis
  hearings_core_related_sidecar.csv.gz            extras keyed by uid (both files)
  hearings_build_log.json                         summed drop counts
  pilot/hearings_pilot_csumf.csv                  the pilot rows in the 102-column layout
  pilot/hearings_pilot_corpus.csv                 the same rows as a war_batch.py corpus (statements_batch.py)

Pilot (1,000 in-window rows, seed 20261207):
  A. 500 from the five crises already coded with Opus (196 Cuban Missiles, 10104 Lebanon 1983, 210 Vietnam 1964,
     213 Pleiku, 10121 Vietnam Escalation 1965): 100 per crisis, 60 that name the crisis topic, 40 that don't.
  B. 500 from all other crises, spread over decades: 300 that name the crisis topic, 200 that don't.
  "Names the topic" = the crisis's search topic from hearing_relevance.csv (e.g. Cuba, Lebanon) appears in the turn.
"""
import csv, gzip, json, re, sys
from pathlib import Path
import pandas as pd
csv.field_size_limit(10 ** 9)
PROJ = Path('/mnt/project-files/congress_pipeline')
PILOT = ['196', '10104', '210', '213', '10121']
SEED = 20261207

out = Path(sys.argv[1]); parts = [Path(p) for p in sys.argv[2:]]
out.mkdir(parents=True, exist_ok=True); (out / 'pilot').mkdir(exist_ok=True)
MERGE = bool(parts)
for name in (('hearings_core_related_csumf.csv', 'hearings_core_related_csumf_outside_window.csv', 'hearings_core_related_csumf_offtopic.csv') if MERGE else ()):
    with open(out / name, 'w', encoding='utf-8', newline='') as fo:
        for i, p in enumerate(parts):
            if not (p / name).exists(): continue
            with open(p / name, encoding='utf-8', newline='') as fi:
                head = fi.readline()
                if i == 0: fo.write(head)
                for chunk in iter(lambda: fi.read(1 << 24), ''): fo.write(chunk)
with (gzip.open(out / 'hearings_core_related_sidecar.csv.gz', 'wt', encoding='utf-8', newline='') if MERGE else open('/dev/null', 'w')) as fo:
    for i, p in enumerate(parts):
        with gzip.open(p / 'hearings_core_related_sidecar.csv.gz', 'rt', encoding='utf-8', newline='') as fi:
            head = fi.readline()
            if i == 0: fo.write(head)
            for chunk in iter(lambda: fi.read(1 << 24), ''): fo.write(chunk)
logs = [json.load(open(p / 'hearings_build_log.json')) for p in parts]
if MERGE:
  tot = {k: logs[0][k] for k in ('links', 'hearings', 'crises')}
  for k, v in logs[0].items():
    if isinstance(v, int) and k not in tot: tot[k] = sum(l[k] for l in logs)
  tot['reprint_hearings_dropped'] = sorted({h for l in logs for h in l['reprint_hearings_dropped']})
  json.dump(tot, open(out / 'hearings_build_log.json', 'w'), indent=1)
  print(json.dumps(tot, indent=1))

# ---- pilot (NO_PILOT=1: merge only; the hearings pilot drawn on Dec 7 was already coded)
import os
if os.environ.get('NO_PILOT'): sys.exit(0)
m = pd.read_csv(out / 'hearings_core_related_csumf.csv', dtype=str, keep_default_na=False)
side = pd.read_csv(out / 'hearings_core_related_sidecar.csv.gz', dtype=str, keep_default_na=False,
                   usecols=['uid', 'hearing_id', 'relevance', 'prev_label', 'prev_text', 'text_cut'])
rel = pd.read_csv(PROJ / 'hearings_all/hearing_relevance.csv', dtype=str, keep_default_na=False)
STOP = {'war', 'powers', 'aid', 'soviet', 'russia', 'russian', 'china', 'chinese', 'communist', 'attack', 'attacks',
        'strike', 'strikes', 'crisis', 'military', 'force', 'forces', 'resolution', 'neutrality', 'united', 'states'}
topic = {}
for r in rel.drop_duplicates('crisno').itertuples():
    terms = {w for w in re.split(r'[|,;/ ]+', r.topic) if len(w) >= 3}
    terms |= {w for w in re.split(r'[^A-Za-z]+', r.query) if len(w) >= 4 and w.lower() not in STOP}
    topic[r.crisno] = '|'.join(sorted(terms))
m = m.merge(side, on='uid', how='left')
def names_topic(r):
    t = topic.get(r.crisis_id, '')
    terms = [x for x in t.split('|') if x]
    return any(re.search(r'\b' + re.escape(x.strip()[:max(4, len(x.strip()) - 1)]), r.text, re.I) for x in terms)
m['topic_in_turn'] = [names_topic(r) for r in m.itertuples()]
m['decade'] = m.date.str[:3] + '0s'
picks = []
for cid in PILOT:
    g = m[m.crisis_id == cid]
    for flag, n in ((True, 60), (False, 40)):
        h = g[g.topic_in_turn == flag]
        picks.append(h.sample(min(n, len(h)), random_state=SEED).assign(pilot_part='A_opus_crises'))
rest = m[~m.crisis_id.isin(PILOT)]
for flag, n in ((True, 300), (False, 200)):
    h = rest[rest.topic_in_turn == flag]
    dec = h.decade.value_counts()
    per = max(1, n // len(dec))
    s = pd.concat([h[h.decade == d].sample(min(per, int(c)), random_state=SEED) for d, c in dec.items()])
    if len(s) < n:
        s = pd.concat([s, h.drop(s.index).sample(n - len(s), random_state=SEED)])
    picks.append(s.head(n).assign(pilot_part='B_other_crises'))
p = pd.concat(picks)
H = list(pd.read_csv(out / 'hearings_core_related_csumf.csv', nrows=0).columns)
p[H].to_csv(out / 'pilot/hearings_pilot_csumf.csv', index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
bn = p.bioname.str.split(',', n=1)
corp = pd.DataFrame(dict(
    speech_id=p.uid, date=p.date, chamber=p.chamber, lastname=bn.str[0].fillna(''), firstname=bn.str[1].fillna('').str.strip(),
    party=p.party, state=p.state, speakerid=p.icpsr, crisis_id=p.crisis_id, crisis_name=p.crisis_name,
    start_date=p.start_date, end_date=p.end_date, document_type=p.document_type, text=p.text,
    prev_context=(p.prev_label + ' ' + p.prev_text).str.strip(), lawmaker=p.lawmaker, hearing_id=p.hearing_id,
    relevance=p.relevance, topic_in_turn=p.topic_in_turn.astype(int), pilot_part=p.pilot_part))
corp.to_csv(out / 'pilot/hearings_pilot_corpus.csv', index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
print('pilot rows', len(p)); print(p.groupby(['pilot_part', 'topic_in_turn']).size())
print(p[p.pilot_part == 'A_opus_crises'].crisis_name.value_counts())
print(p[p.pilot_part == 'B_other_crises'].decade.value_counts().sort_index())
print('main rows with topic in turn:', int(m.topic_in_turn.sum()), 'of', len(m))
