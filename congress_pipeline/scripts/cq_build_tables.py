"""Turn the in-browser CQ Almanac bundle (cq_bundle.json: R=search results per crisis, SEL=selected ids,
DOCS=article texts) into tables. Usage: python scripts/cq_build_tables.py <bundle.json> [outdir]"""
import csv, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp.crises import load_crises
b = json.load(open(sys.argv[1])); out = Path(sys.argv[2] if len(sys.argv) > 2 else 'data/cq_scan'); out.mkdir(parents=True, exist_ok=True)
names = {str(r.crisno): r.crisname for r in load_crises().itertuples()}
raw = Path('data/raw/cq'); raw.mkdir(parents=True, exist_ok=True)
with open(out/'cq_docs.jsonl', 'w') as f:
    for d in b['DOCS'].values():
        f.write(json.dumps(d) + '\n')
        if d.get('text'): (raw/f"{d['id']}.txt").write_text(d['text'])
res, links, log = [], [], []
for c, x in b['R'].items():
    sel = set(b['SEL'].get(c, []))
    for rank, r in enumerate(x.get('rows', []), 1):
        rid, title, date, hits = r[0], (r[2] if len(r) > 2 else ''), (r[3] if len(r) > 3 else ''), (r[-1] if len(r) > 4 else '')
        res.append(dict(crisno=c, query=x['q'], rank=rank, doc_id=rid, title=title, event_date=date, hits=hits, selected=int(rid in sel)))
        if rid in sel:
            d = b['DOCS'].get(rid, {})
            links.append(dict(crisno=c, crisname=names.get(c, ''), doc_id=rid, query=x['q'], rank=rank, hits=hits, title=title,
                              event_date=date, n_chars=len(d.get('text') or ''), fetch_error=d.get('err', '')))
    note = f"years {x['y0']}-{x['y1']} (volumes 1945-2010 only); {len(x.get('rows', []))} results on page 1 (cap 30), sort hitrank; selected non-PDF with hits>=2 (all non-PDF if <3)"
    if x.get('first_q'): note += f"; first query '{x['first_q']}' returned 0"
    log.append(dict(date_utc=(x.get('ts') or '')[:10], family='cq', database='CQ Almanac Online', crisno=c, query=x['q'],
                    filters=f"sources=CQ Almanac {max(x['y0'],1945)}..{min(x['y1'],2010)}", hits=len(x.get('rows', [])),
                    selected=len(sel), notes=note))
for fn, rows in [('cq_search_results.csv', res), ('cq_crisis_docs.csv', links), ('cq_search_log_rows.csv', log)]:
    with open(out/fn, 'w', newline='') as f:
        w = csv.DictWriter(f, list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print(len(b['DOCS']), 'docs', len(links), 'crisis-doc links', len(res), 'result rows', len(log), 'queries')
