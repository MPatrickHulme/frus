"""Assemble one text per hearing from the in-browser pdf.js extraction exports.

Input : data/hearing_scan/in/hearing_text_c*.jsonl.gz  (IndexedDB export; one record per hearing:
        id, published, files:[{pdf, bytes, pages, chars, text}], err, fetched)
        data/hearing_scan/hearing_meta.json (+ hearing_meta_pre1945.json if present) for committee/title
Output: data/hearing_scan/hearing_text.jsonl   id, published, committee, title, n_files, pages, chars, text
        data/hearing_scan/hearing_text_files.csv  per hearing: files offered, files used, pages, chars, err
Rule  : ProQuest often serves the whole hearing (..._from_1_to_N.pdf) AND the same pages split into parts
        (..._0001_from_1_to_50.pdf, ...). Files are sorted by page range length (longest first) and a file is
        kept only if its page range does not overlap pages already covered; kept files are ordered by start page.
        Files without a from_X_to_Y range are kept as-is. Pages are separated by form feeds.
"""
import csv, glob, gzip, json, re, sys
from pathlib import Path

D = Path(__file__).resolve().parents[1] / 'data' / 'hearing_scan'
RNG = re.compile(r'_from_(\d+)_to_(\d+)\.pdf$')

def pick(files):
    ranged, other = [], []
    for f in files:
        m = RNG.search(f.get('pdf') or '')
        (ranged if m else other).append((f, (int(m.group(1)), int(m.group(2))) if m else None))
    ranged.sort(key=lambda x: -(x[1][1] - x[1][0]))
    covered, keep = [], []
    for f, (a, b) in ranged:
        if any(not (b < x or a > y) for x, y in covered):
            continue
        covered.append((a, b)); keep.append((a, f))
    keep.sort(key=lambda x: x[0])
    return [f for _, f in keep] + [f for f, _ in other]

def main():
    meta = json.load(open(D / 'hearing_meta.json'))
    p = D / 'hearing_meta_pre1945.json'
    if p.exists():
        meta.update(json.load(open(p)))
    seen = set()
    out = open(D / 'hearing_text.jsonl', 'w')
    log = csv.writer(open(D / 'hearing_text_files.csv', 'w', newline=''))
    log.writerow(['hearing_id', 'published', 'files_offered', 'files_used', 'pages', 'chars', 'err', 'fetched'])
    for fn in sorted(glob.glob(str(D / 'in' / 'hearing_text_c*.jsonl.gz'))):
        for line in gzip.open(fn, 'rt'):
            r = json.loads(line)
            if r['id'] in seen:
                continue
            seen.add(r['id'])
            files = r.get('files') or []
            use = pick(files)
            text = '\n\f\n'.join(f.get('text') or '' for f in use)
            m = meta.get(r['id'], {})
            rec = dict(id=r['id'], published=r.get('published') or m.get('published'), committee=m.get('committee', ''),
                       title=m.get('title', ''), n_files=len(use), pages=sum(f.get('pages') or 0 for f in use),
                       chars=len(text), text=text)
            out.write(json.dumps(rec) + '\n')
            log.writerow([r['id'], rec['published'], len(files), len(use), rec['pages'], rec['chars'], r.get('err') or '', r.get('fetched', '')])
    print('hearings', len(seen))

if __name__ == '__main__':
    main()
