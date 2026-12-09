"""SFRC Executive Sessions (Historical Series) vol. III part 2 (1951) and vol. IV (1952), missed by the crisis searches;
ProQuest Congressional hrg-1951-for-0002 and hrg-1952-for-0001, PDF text via ProQuest pdf.js, 2026-12-06. Adapted from
exec_sessions_6768.py (docstring below kept for the method); parser = hearing_parse_turns_v2.
Original: vols XIX (1967, S.Prt.110-20) and XX (1968, S.Prt.111-23),
GPO HTML from govinfo (CPRT-110SPRT31436, CPRT-111SPRT34737), fetched in Chrome 2026-12-06 (container blocks govinfo).
Splits each volume into dated sessions, parses speaker turns with hearing_parse_turns.parse, then links turns to
every crisis whose window overlaps 1967/1968 and whose FRUS topic_regex the turn matches (same rule as
exec_sessions_relink.py). in_window flags sessions dated inside the crisis window.
Input data/exec5152/sfrc_exec_1951_52.json; output project files hearings_all/exec_sessions/exec5152_*"""
import json, re, glob, os, sys, pandas as pd
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hearing_parse_turns_v2 import parse
OUT = '/mnt/project-files/congress_pipeline/hearings_all/exec_sessions'
M = '/mnt/project-files/frus_all/replication/mapping'
_o = json.load(open('data/exec5152/sfrc_exec_1951_52.json'))['OUT']
d = {k: '\n\f\n'.join(f.get('text', '') for f in o['files']) for k, o in _o.items()}
SRC = {'hrg-1951-for-0002': ('hrg-1951-for-0002', 'Historical Series vol. III, part 2 (1951)'), 'hrg-1952-for-0001': ('hrg-1952-for-0001', 'Historical Series vol. IV (1952)')}
DH = re.compile(r'^\s*(?:MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY),\s+([A-Z]+\s+\d{1,2},\s+19\d\d)\s*$', re.M | re.I)
sessions, turns = [], []
for k, txt in d.items():
    pkg, cite = SRC[k]
    ms = list(DH.finditer(txt))
    for i, m in enumerate(ms):
        body = txt[m.start(): ms[i + 1].start() if i + 1 < len(ms) else len(txt)]
        date = pd.to_datetime(m.group(1).title(), errors='coerce')
        if pd.isna(date): continue
        sid = f'{pkg}-s{i + 1:03d}'
        sessions.append(dict(session_id=sid, volume=cite, source_url=f'ProQuest Congressional /app-gis/hearing/{pkg}', date=date.date().isoformat(), n_chars=len(body), first_line=re.sub(r'\s+', ' ', body[m.end() - m.start():m.end() - m.start() + 400]).strip()[:300]))
        turns += parse(dict(id=sid, published=date.date().isoformat(), committee='Committee on Foreign Relations. Senate', text=body))
S = pd.DataFrame(sessions); T = pd.DataFrame(turns)
print(len(S), 'sessions', len(T), 'turns', T.icpsr.astype(str).ne('').sum(), 'matched')
cr = pd.read_csv('/mnt/project-files/csumf/CSUMF_Crises_v2.csv', dtype=str).drop_duplicates('crisno')
cr['s'] = pd.to_datetime(cr.start_date, errors='coerce'); cr['e'] = pd.to_datetime(cr.end_date, errors='coerce')
cr = cr[(cr.s <= '1952-12-31') & (cr.e >= '1951-01-01')]
rx = {}
for f in glob.glob(M + '/*.json'):
    j = json.load(open(f))
    if j.get('topic_regex'): rx[str(j['crisno'])] = re.compile(j['topic_regex'])
T['date'] = pd.to_datetime(T.published)
out = []
for _, c in cr.iterrows():
    r = rx.get(c.crisno)
    if r is None: print('no regex', c.crisno, c.crisname); continue
    h = T[T.statement.fillna('').str.contains(r)].copy()
    if not len(h): continue
    h.insert(0, 'crisname', c.crisname); h.insert(0, 'crisno', c.crisno)
    h['in_window'] = (h.date >= c.s) & (h.date <= c.e)
    out.append(h)
O = pd.concat(out).drop(columns='date')
O = O[O.icpsr.astype(str) != '']
lm = O.groupby(['crisno', 'crisname', 'icpsr']).agg(lawmaker=('lawmaker_matched', 'first'), party=('party', 'first'), state=('state', 'first'), chamber=('chamber', 'first'), n_turns=('statement', 'size'), n_turns_in_window=('in_window', 'sum'), n_chars=('n_chars', 'sum'), first_date=('published', 'min'), last_date=('published', 'max'), sessions=('hearing_id', lambda x: ';'.join(sorted(set(x))))).reset_index()
S.to_csv(OUT + '/exec5152_sessions.csv', index=False)
T.drop(columns='date').to_csv(OUT + '/exec5152_turns_all.csv.gz', index=False)
O.to_csv(OUT + '/exec5152_turns_crisis.csv.gz', index=False)
lm['stance'] = ''
lm.to_csv(OUT + '/exec5152_lawmaker_crisis.csv', index=False)
print('crisis turn rows', len(O), 'crises', O.crisno.nunique(), 'lawmaker-crisis', len(lm))
print(lm.groupby(['crisno', 'crisname']).size().to_string())
