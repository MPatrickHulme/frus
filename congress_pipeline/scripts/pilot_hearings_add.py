"""Add the pilot crises (196, 10104, 210, 213, 10121) to the hearing collection.

The all-crises hearing search skipped these five (scripts_cq_queries.py excludes them). On 2026-12-06 the same
search was run for them in ProQuest Congressional (hearings only, all fields except full text, year range = crisis
window years) and the PDFs of hearings not yet collected were text-extracted in the browser with the code in
scripts/hearing_browser_extract.js (HPARTS 13-16). Export: pilot_hearings_text.jsonl.gz (first line = search
metadata {rs, hits}; then one record per hearing as in the other IndexedDB exports).

Writes (idempotent):
  data/hearing_scan/hearing_meta_pilots.json        hit metadata for the 152 distinct hearings
  data/hearing_scan/hearing_crisis_links.csv        rows for the five crises replaced
  data/hearing_scan/hearing_text_part04.jsonl.gz    one text per new hearing (same rule as hearing_build_text.py)
  data/hearing_scan/hearing_text_files.csv          rows for the new hearings appended (replaced on rerun)
  data/hearing_scan/hearing_search_log_rows.csv     one row per crisis query (replaced on rerun)
Then run: hearing_v2_run.py data/hearing_scan/hearing_text_part04.jsonl.gz ; hearing_v2_swap.py
Usage: python3 scripts/pilot_hearings_add.py EXPORT.jsonl.gz
"""
import csv, gzip, json, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hearing_build_text import pick

D = Path(__file__).resolve().parents[1] / 'data' / 'hearing_scan'
PILOTS = ['196', '10104', '210', '213', '10121']
NAMES = {'196': 'Cuban Missiles', '10104': 'Lebanon', '210': 'Vietnam', '213': 'Pleiku', '10121': 'Vietnam Escalation'}

def main(src):
    f = gzip.open(src, 'rt')
    head = json.loads(f.readline()); assert head.get('_meta')
    recs = [json.loads(l) for l in f]
    hits = head['hits']; rs = head['rs']
    meta = {}
    links = []
    for c in PILOTS:
        for i, x in enumerate(hits[c]):
            meta[x['id']] = x
            links.append(dict(crisno=c, crisname=NAMES[c], hearing_id=x['id'], query=rs[c]['q'], rank=i + 1,
                              title=x.get('title'), published=x.get('published'), committee=x.get('committee'),
                              subtype=x.get('subtype'), pdf_bytes=x.get('pdfSize'), collation=x.get('collation')))
    json.dump(meta, open(D / 'hearing_meta_pilots.json', 'w'), indent=0)
    L = pd.read_csv(D / 'hearing_crisis_links.csv', dtype=str)
    L = L[~L.crisno.isin(PILOTS)]
    L = pd.concat([L, pd.DataFrame(links).astype(str)], ignore_index=True)
    L.to_csv(D / 'hearing_crisis_links.csv', index=False)
    # texts
    out = gzip.open(D / 'hearing_text_part04.jsonl.gz', 'wt')
    frows = []
    for r in recs:
        m = meta.get(r['id'], {})
        files = [x for x in r.get('files', []) if x.get('text') is not None]
        keep = pick(files)
        text = '\n\f\n'.join(x['text'] for x in keep)
        err = r.get('err') or ';'.join(x.get('err', '') for x in r.get('files', []) if x.get('err'))
        o = dict(id=r['id'], published=r.get('published') or m.get('published'), committee=m.get('committee'),
                 title=m.get('title'), n_files=len(keep), pages=sum(int(x.get('pages') or 0) for x in keep),
                 chars=len(text), text=text)
        out.write(json.dumps(o) + '\n')
        frows.append(dict(hearing_id=r['id'], published=o['published'], files_offered=len(r.get('files', [])),
                          files_used=len(keep), pages=o['pages'], chars=o['chars'], err=err, fetched=r.get('fetched')))
    out.close()
    F = pd.read_csv(D / 'hearing_text_files.csv', dtype=str)
    F = F[~F.hearing_id.isin([x['hearing_id'] for x in frows])]
    pd.concat([F, pd.DataFrame(frows).astype(str)], ignore_index=True).to_csv(D / 'hearing_text_files.csv', index=False)
    S = pd.read_csv(D / 'hearing_search_log_rows.csv', dtype=str)
    S = S[~(S.crisno.isin(PILOTS) & S.notes.fillna('').str.contains('pilot run'))]
    new = [dict(date_utc=rs[c]['t'][:10], family='hearing', database='ProQuest Congressional', crisno=c, query=rs[c]['q'],
                filters=f"Hearings; year {rs[c]['a']}-{rs[c]['b']}; anywhere except full text", hits=rs[c]['hits'],
                selected=len(hits[c]), notes=f"pilot run (crisis was skipped by the all-crises search); rsId {rs[c]['rs']}; all result pages")
           for c in PILOTS]
    pd.concat([S, pd.DataFrame(new).astype(str)], ignore_index=True).to_csv(D / 'hearing_search_log_rows.csv', index=False)
    print('links', len(links), 'distinct', len(meta), 'new texts', len(recs),
          'chars', sum(int(x['chars']) for x in frows), 'errors', sum(1 for x in frows if x['err']))

if __name__ == '__main__':
    main(sys.argv[1])
