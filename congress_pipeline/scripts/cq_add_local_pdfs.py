"""Add CQ Almanac articles that Michael saved as PDFs himself (printed from CQ Almanac Online) to the CQ tables.
Used for volumes outside UF's licence (2011-2020). Idempotent: rows from earlier runs (source=local_pdf) are replaced.

Usage: python scripts/cq_add_local_pdfs.py <crisno> <pdf> [<pdf> ...]
Text: main column only (pdftotext -bbox-layout blocks with xMin < 435 pt; the right-hand 'related articles'
sidebar, page header and the citation/copyright footer are dropped). Doc id = the cqalYY-... id in the citation URL.
Then rerun scripts/cq_parse_statements.py, scripts/cq_lawmaker_table.py and scripts/master_build.py."""
import csv, json, re, subprocess, sys, html, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp.crises import load_crises
base = Path('data/cq_scan')

def main_text(pdf):
    xml = subprocess.run(['pdftotext', '-bbox-layout', str(pdf), '-'], capture_output=True, text=True).stdout
    paras, cite = [], ''
    for page in re.findall(r'<page.*?</page>', xml, re.S):
        blks = []
        for blk in re.findall(r'<block (xMin="[\d.]+" yMin="[\d.]+" xMax="[\d.]+" yMax="[\d.]+")>(.*?)</block>', page, re.S):
            x0, y0 = [float(v) for v in re.findall(r'[\d.]+', blk[0])[:2]]
            lines = [' '.join(html.unescape(w) for w in re.findall(r'<word[^>]*>(.*?)</word>', ln))
                     for ln in re.findall(r'<line[^>]*>(.*?)</line>', blk[1], re.S)]
            t = re.sub(r'\s+', ' ', ' '.join(lines)).strip()
            t = re.sub(r'(\w)- (\w)', r'\1-\2', t)
            if t: blks.append((x0, y0, t))
        long_x = [x0 for x0, y0, t in blks if len(t) > 150]
        main_x0 = min(long_x) if long_x else min([b[0] for b in blks] or [0])
        for x0, y0, t in blks:
            if 'library.cqpress.com' in t or 'Document ID' in t: cite += ' ' + t
            if x0 > main_x0 + 250: continue                        # right-hand 'related articles' sidebar
            t = re.sub(r'^CQ Almanac Online Edition\s*', '', t)
            if re.fullmatch(r'\d+/\d+/\d+, \d+:\d+ [AP]M|\d+/\d+|', t): continue   # running header / page no.
            if re.search(r'library\.cqpress\.com|SAGE Publishing|Copyright Notice|1-800-818-7243|^Document ID|^Document Citation|^Source:|^Citation:', t): continue
            paras.append(t)
    return '\n\n'.join(paras), cite

if __name__ == '__main__':
    crisno, pdfs = sys.argv[1], sys.argv[2:]
    names = {str(r.crisno): r.crisname for r in load_crises().itertuples()}
    now = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')
    new = []
    for p in pdfs:
        text, cite = main_text(p)
        m = re.search(r'cqal(\d\d)-[\d-]+', cite) or re.search(r'cqal(\d\d)-[\d-]+', subprocess.run(['pdftotext', p, '-'], capture_output=True, text=True).stdout)
        did = m.group(0).rstrip('-'); yr = 1900 + int(m.group(1)) + (100 if int(m.group(1)) < 45 else 0)
        title = text.split('\n\n')[0]
        new.append(dict(id=did, title=title, text=text, fetched=now, source='local_pdf', file=Path(p).name, almanac_year=yr))
        print(did, yr, len(text), title)
    ids = {d['id'] for d in new}
    docs = [json.loads(l) for l in open(base/'cq_docs.jsonl')]
    docs = [d for d in docs if d.get('source') != 'local_pdf' and d['id'] not in ids] + new
    with open(base/'cq_docs.jsonl', 'w') as f:
        for d in docs: f.write(json.dumps(d) + '\n')
    for fn, mk in [('cq_crisis_docs.csv', lambda d: dict(crisno=crisno, crisname=names.get(crisno, ''), doc_id=d['id'], query='North Korea' if crisno == '487' else names.get(crisno, ''),
                                                          rank='', hits='', title=d['title'], event_date=d['almanac_year'], n_chars=len(d['text']), fetch_error='')),
                   ('cq_documents.csv', lambda d: dict(doc_id=d['id'], title=d['title'], almanac_year=d['almanac_year'], n_chars=len(d['text']),
                                                        fetched_utc=d['fetched'], url=f"https://library.cqpress.com/cqalmanac/document.php?id={d['id']}"))]:
        rows = list(csv.DictReader(open(base/fn)))
        cols = list(rows[0].keys())
        rows = [r for r in rows if r['doc_id'] not in ids]
        rows += [{k: v for k, v in mk(d).items() if k in cols} for d in new]
        with open(base/fn, 'w', newline='') as f:
            w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rows)
    print(len(new), 'local PDFs added for crisis', crisno)
