"""Add the five pilot crises (196 Cuban Missiles, 10104 Lebanon 1983, 210 Vietnam 1964, 213 Pleiku, 10121 Vietnam
Escalation 1965) to the ProQuest Congressional bill and report tables. They were left out of the Dec 6 all-crises
runs because they had been piloted separately (FRUS/CR/Opus); searched 2026-12-07 with the same advanced-search form.

Input : data/pq_pilots/in/pq_pilots_bills_reports_search.json  {log: {kind|crisno|query: {c,q,y0,y1,found,got,rs,t}},
                                                              recs: {kind|crisno|query: [records]}}
          kind = bill (Bills and Laws, Bill Profile) or report (House and Senate Documents/Reports, 'hsd').
          Queries: 196 Cuba; 10104 Lebanon; 210/213/10121 Vietnam, southeast Asia, Viet Nam (the last gave 0 bills).
        data/pq_pilots/in/pq_pilots_report_text.json  {list: [report records with gisType/gisDocType],
                                                      text: {uri: {uri, files:[{pages, text}]}}}
          (pdf.js text of the 31 'House and Senate Reports'; when ProQuest offers a whole-volume PDF plus split parts,
          files[0] is the whole volume and the parts are dropped here)
Output: rows appended (pilot crises replaced if present) to
          data/pq_reports/pq_report_crisis_links.csv, pq_report_search_log_rows.csv
          data/pq_reports/in/report_text_c04.jsonl.gz  (read by report_build.py)
          data/pq_bills/in/pq_bills_pilots.json         (read by pq_bills_build.py alongside pq_bills_all.json)
Then run report_build.py and pq_bills_build.py (and pq_cos_build.py once the cosponsor harvest is in).
"""
import gzip, json, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp.crises import load_crises

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / 'data' / 'pq_pilots' / 'in'
R = ROOT / 'data' / 'pq_reports'
B = ROOT / 'data' / 'pq_bills'
PILOTS = ['196', '10104', '210', '213', '10121']
cs = load_crises().set_index('crisno')
S = json.load(open(P / 'pq_pilots_bills_reports_search.json'))
T = json.load(open(P / 'pq_pilots_report_text.json'))
meta = {x['uri']: x for x in T['list']}

# reports: crisis links + search log
rows, log = [], []
for key, lg in S['log'].items():
    kind, c, q = key.split('|', 2)
    if kind != 'report': continue
    cr = cs.loc[c]; kept = 0; seen = set()
    for r in S['recs'].get(key, []):
        if r['uri'] in seen: continue
        seen.add(r['uri'])
        d = pd.to_datetime(r.get('pub'), errors='coerce')
        inw = bool(pd.notna(d) and cr.win_start <= d <= cr.win_end)
        kept += inw
        mt = meta.get(r['uri'], {})
        rows.append(dict(crisno=c, crisname=cr.crisname, query=q, in_window=inw, uri=r['uri'], title=r.get('title'),
                         sub=r.get('sub'), gisType=mt.get('gisType'), gisDocType=mt.get('gisDocType'), pub=r.get('pub'),
                         pdfCount=r.get('pdfCount'), pdfSize='', committee=r.get('committee') or '',
                         summary=r.get('summary') or '', cite=r.get('cite') or '', acc=''))
    log.append(dict(date_utc=(lg.get('t') or '2026-12-07')[:10], family='report_pq',
                    database='ProQuest Congressional (House and Senate Documents/Reports)', crisno=c, query=q,
                    filters=f"Anywhere except full text; year {lg.get('y0')}-{lg.get('y1')}",
                    hits=lg.get('found', 0) or 0, selected=kept,
                    notes='pilot crisis added 2026-12-07; selected = published inside window; text extracted for Reports only'))
links = pd.read_csv(R / 'pq_report_crisis_links.csv', dtype={'crisno': str})
links = pd.concat([links[~links.crisno.isin(PILOTS)], pd.DataFrame(rows)], ignore_index=True)
links.to_csv(R / 'pq_report_crisis_links.csv', index=False)
sl = pd.read_csv(R / 'pq_report_search_log_rows.csv', dtype={'crisno': str})
sl = pd.concat([sl[~sl.crisno.isin(PILOTS)], pd.DataFrame(log)], ignore_index=True)
sl.to_csv(R / 'pq_report_search_log_rows.csv', index=False)

# report text (same record shape as report_text_c00..03)
n = 0
with gzip.open(R / 'in' / 'report_text_c04.jsonl.gz', 'wt') as fo:
    for uri, d in T['text'].items():
        files = d['files'][:1]
        fo.write(json.dumps(dict(uri=uri, files=[dict(pages=f['pages'], text=f['text']) for f in files])) + '\n'); n += 1

# bills: same {log, recs} shape as pq_bills_all.json, keyed crisno|query
bl = {k.split('|', 1)[1]: v for k, v in S['log'].items() if k.startswith('bill|')}
br = {k.split('|', 1)[1]: v for k, v in S['recs'].items() if k.startswith('bill|')}
for k, v in bl.items():
    if not v.get('found'): v.setdefault('err', 'no result set returned (0 hits)')
json.dump(dict(log=bl, recs=br), open(B / 'in' / 'pq_bills_pilots.json', 'w'))
print('report links', len(rows), 'in window', sum(r['in_window'] for r in rows), '| report texts', n,
      '| bill searches', len(bl), 'bill records', sum(len(v) for v in br.values()))
