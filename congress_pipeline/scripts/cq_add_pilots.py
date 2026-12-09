"""Add the standard CQ Almanac search for the five pilot crises (196, 10104, 210, 213, 10121) to the CQ tables.
The all-crises run (scripts_cq_queries.py) skipped them because they had hand-coded pilot rows; on 2026-12-06 the
same search was run for them in Michael's signed-in Chrome (library.cqpress.com, UF):
  POST search.php action=newsearch, fulltext=<q>, source=some, sources[]="CQ Almanac YYYY" per window year,
  sort=hitrank,d, pagesize=30; page 1 only (top 30 by hits). Same selection rule as cq_all: drop roll-call PDF items,
  keep results with >=2 hits (all non-PDF results if fewer than 3 qualify). Text = #doc_content2 blocks joined by blank
  lines, "Document Citation" block dropped.
Queries: 196 Cuba (1962-63), 10104 Lebanon (1983-84), 210 Viet Nam (1964), 213 Viet Nam (1964-65), 10121 Viet Nam
(1965). "Viet Nam" is CQ's 1960s spelling ("Vietnam" finds 6 hits in 1964 vs 20, 1 in 1965 vs 58).

Usage: python scripts/cq_add_pilots.py <cq_pilots_bundle.json> [base=data/cq_scan]
Idempotent: rows for the five crises are replaced; article ids already in cq_docs.jsonl keep their earlier text.
Then rerun scripts/cq_parse_statements.py, scripts/cq_lawmaker_table.py and scripts/master_build.py."""
import csv, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp.crises import load_crises

PILOTS = ['196', '10104', '210', '213', '10121']
b = json.load(open(sys.argv[1])); base = Path(sys.argv[2] if len(sys.argv) > 2 else 'data/cq_scan')
names = {str(r.crisno): r.crisname for r in load_crises().itertuples()}
year = lambda did: (1900 + int(did[4:6]) + (100 if int(did[4:6]) < 45 else 0)) if did.startswith('cqal') else ''

docs = [json.loads(l) for l in open(base/'cq_docs.jsonl')]
have = {d['id'] for d in docs}
new_docs = [dict(id=d['id'], title=d.get('title', ''), text=d.get('text', ''), fetched=d.get('fetched', ''), source='pilot_search')
            for d in b['DOCS'].values() if d['id'] not in have]
with open(base/'cq_docs.jsonl', 'w') as f:
    for d in docs + new_docs: f.write(json.dumps(d) + '\n')

res, links, log = [], [], []
for c in PILOTS:
    x = b['R'][c]; sel = set(b['SEL'][c])
    for rank, r in enumerate(x['rows'], 1):
        rid, title, date, hits = r[0], r[2], r[3], r[4]
        res.append(dict(crisno=c, query=x['q'], rank=rank, doc_id=rid, title=title, event_date=date, hits=hits, selected=int(rid in sel)))
        if rid in sel:
            d = b['DOCS'].get(rid, {})
            links.append(dict(crisno=c, crisname=names.get(c, ''), doc_id=rid, query=x['q'], rank=rank, hits=hits, title=title,
                              event_date=date, n_chars=len(d.get('text') or ''), fetch_error=d.get('err', '')))
    log.append(dict(date_utc=x['ts'][:10], family='cq', database='CQ Almanac Online', crisno=c, query=x['q'],
                    filters=f"sources=CQ Almanac {x['y0']}..{x['y1']}", hits=len(x['rows']), selected=len(sel),
                    notes=f"pilot run (crisis was skipped by the all-crises search); {x.get('total')} results in all, page 1 "
                          f"(cap 30), sort hitrank; selected non-PDF with hits>=2 (all non-PDF if <3)"))

def replace(fn, new, key='crisno'):
    rows = list(csv.DictReader(open(base/fn))); cols = list(rows[0].keys())
    rows = [r for r in rows if r[key] not in PILOTS] + [{k: v for k, v in n.items() if k in cols} for n in new]
    with open(base/fn, 'w', newline='') as f:
        w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rows)
    return len(new)

print('search rows', replace('cq_search_results.csv', res), 'links', replace('cq_crisis_docs.csv', links),
      'log', replace('cq_search_log_rows.csv', log))
rows = list(csv.DictReader(open(base/'cq_documents.csv'))); cols = list(rows[0].keys()); ids = {r['doc_id'] for r in rows}
rows += [dict(doc_id=d['id'], title=d['title'], almanac_year=year(d['id']), n_chars=len(d['text']), fetched_utc=d['fetched'],
              url=f"https://library.cqpress.com/cqalmanac/document.php?id={d['id']}") for d in new_docs if d['id'] not in ids]
with open(base/'cq_documents.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rows)
print(len(new_docs), 'new articles;', len(b['DOCS']) - len(new_docs), 'already in cq_docs')
