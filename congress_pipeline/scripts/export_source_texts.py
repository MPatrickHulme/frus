"""One .txt file per source document, for replication (Dec 8 2026).

Writes OUT/<source>.zip (each holds <source>/<doc_id>.txt) and OUT/source_texts_manifest.csv (one row per document:
source, doc_id, file inside the zip, title, date, body, pages, n_chars, sha256 of the UTF-8 text, origin, locator,
licence). The texts are exactly what the statement builds read (OCR/pdf.js text layers, CQ page text, APP excerpts,
FRUS TEI main text), so every coded statement can be traced to a file here.

Licensed text (ProQuest Congressional, CQ Press Library, NYT) stays in private project files or Dropbox: never commit
the zips to the public repository.

usage: python3 export_source_texts.py [OUT]   (default /home/user/sb/source_texts)
"""
import csv, glob, gzip, hashlib, io, json, os, re, sys, zipfile
from pathlib import Path

csv.field_size_limit(10 ** 9)
PROJ = Path('/mnt/project-files')
CP = PROJ / 'congress_pipeline'
REPO = Path(__file__).resolve().parents[2]
DATA = REPO / 'congress_pipeline' / 'data'
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else '/home/user/sb/source_texts')
OUT.mkdir(parents=True, exist_ok=True)
PQ = 'ProQuest Congressional (UF licence)'
LIC = 'licensed: keep private'
PD = 'public domain'

FIELDS = ['source', 'doc_id', 'zip', 'file', 'title', 'date', 'body', 'pages', 'n_chars', 'sha256', 'origin', 'locator', 'licence']
manifest = []


def safe(s):
    return re.sub(r'[^A-Za-z0-9._-]+', '_', str(s)).strip('_')[:150]


class Zip:
    """Writes <source>.zip, rolling over to <source>_partNN.zip files of at most MAXB compressed bytes (project
    files refuse single files near 700 MB)."""
    MAXB = 300 * 1024 ** 2

    def __init__(self, source):
        self.source, self.k, self.seen, self.z = source, 0, set(), None
        self._open()

    def _open(self):
        if self.z is not None:
            self.z.close()
        self.name = f'{self.source}.zip' if self.k == 0 else f'{self.source}_part{self.k:02d}.zip'
        self.z = zipfile.ZipFile(OUT / self.name, 'w', zipfile.ZIP_DEFLATED, compresslevel=6)

    def add(self, doc_id, text, **meta):
        text = text or ''
        name = f'{self.source}/{safe(doc_id)}.txt'
        if name in self.seen:     # same document listed twice (e.g. two exports): keep the first
            return
        self.seen.add(name)
        b = text.encode('utf-8')
        if b:
            if self.z.fp.tell() > self.MAXB:
                if self.k == 0:   # first part keeps a part number too once a source splits
                    self.z.close(); os.replace(OUT / self.name, OUT / f'{self.source}_part00.zip')
                    self.z = zipfile.ZipFile(OUT / f'{self.source}_part00.zip', 'a', zipfile.ZIP_DEFLATED, compresslevel=6)
                    for r in manifest:
                        if r.get('zip') == self.name: r['zip'] = f'{self.source}_part00.zip'
                    self.name = f'{self.source}_part00.zip'
                self.k += 1; self._open()
            self.z.writestr(name, b)
        manifest.append(dict(source=self.source, doc_id=doc_id, zip=self.name if b else '', file=name if b else '',
                             n_chars=len(text), sha256=hashlib.sha256(b).hexdigest() if b else '', **meta))

    def close(self):
        self.z.close()
        print(self.source, len(self.seen), 'parts', self.k + 1, flush=True)


def jl(path):
    op = gzip.open if str(path).endswith('.gz') else open
    with op(path, 'rt') as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


# 1. Published hearings and executive-session volumes (ProQuest pdf.js text layer)
z = Zip('hearings_published')
for p in sorted(glob.glob(str(CP / 'hearings_all/hearing_text_part0*.jsonl.gz'))):
    for r in jl(p):
        z.add(r['id'], r.get('text'), title=r.get('title', ''), date=r.get('published', ''), body=r.get('committee', ''),
              pages=r.get('pages', ''), origin=PQ, locator=f"ProQuest Congressional hearing id {r['id']}", licence=LIC)
for f, label in [('exec5152/sfrc_exec_1951_52.json', 'SFRC Executive Sessions 1951-52'),
                 ('exec6768/sfrc_exec_1967_68.json', 'SFRC Executive Sessions 1967-68')]:
    p = DATA / f
    if not p.exists():
        continue
    d = json.load(open(p))
    if 'OUT' not in d:     # 1967-68: GPO text of S. Prt. 110-20 (vols XIX-XX), keyed v19 / v20
        for k, text in d.items():
            z.add(f'sfrc-exec-{k}', text, title=f'{label}, vol. {k[1:]} (GPO S. Prt. 110-20)', date='', pages='',
                  body='Committee on Foreign Relations. Senate', origin='GovInfo (GPO)', locator='S. Prt. 110-20', licence=PD)
        continue
    for hid, h in d['OUT'].items():
        text = '\n\n'.join(x.get('text', '') for x in h.get('files', []))
        z.add(hid, text, title=label, date=h.get('published', ''), body='Committee on Foreign Relations. Senate',
              pages=sum(int(x.get('pages') or 0) for x in h.get('files', [])), origin=PQ,
              locator=f'ProQuest Congressional hearing id {hid}', licence=LIC)
z.close()

# 2. Unpublished hearings 1969-84
z = Zip('hearings_unpublished')
for r in jl(CP / 'hearings_all/unpublished/unpub_text.jsonl.gz'):
    z.add(r['id'], r.get('text'), title=r.get('title', ''), date=r.get('published', ''), body=r.get('committee', ''),
          pages=r.get('pages', ''), origin=PQ + ', Unpublished Hearings', locator=f"ProQuest Congressional id {r['id']}",
          licence=LIC)
z.close()

# 3. CQ Almanac articles
z = Zip('cq_almanac')
for r in jl(CP / 'cq_all/cq_docs.jsonl.gz'):
    z.add(r['id'], r.get('text'), title=r.get('title', ''), date=r['id'][4:6], body='CQ Almanac', pages='',
          origin='CQ Press Library, CQ Almanac (UF licence)', locator=f"library.cqpress.com/cqalmanac/document.php?id={r['id']}",
          licence=LIC)
z.close()

# 4. Committee reports (with minority/additional views)
z = Zip('committee_reports')
for r in jl(CP / 'reports_all/report_text.jsonl.gz'):
    z.add(r['uri'].rsplit('/', 1)[-1], r.get('text'), title=r.get('title', ''), date=r.get('pub', ''),
          body=f"{r.get('chamber', '')} {r.get('congress', '')}th Congress", pages=r.get('pages', ''), origin=PQ,
          locator=f"ProQuest Congressional {r['uri']}", licence=LIC)
z.close()

# 5. Bill texts: ProQuest pdf.js text (pre-1993) and congress.gov (war files)
import pandas as pd
z = Zip('bills')
t = pd.read_csv(CP / 'bills_all/bill_text/bill_text_pre1993.csv.gz', dtype=str, keep_default_na=False)
for r in t.itertuples():
    z.add(r.version_uri.rsplit('/', 1)[-1], r.text, title=f'{r.bill}: {r.title}', date=r.pub_date, body=r.version,
          pages=r.n_pages, origin=PQ, locator=f'ProQuest Congressional {r.version_uri}', licence=LIC)
w = pd.read_csv(CP / 'bills_all/bill_text/bill_text_war.csv.gz', dtype=str, keep_default_na=False)
for r in w.itertuples():
    z.add(f'{r.k}_{r.version}', r.text, title=f'{r.bill}: {r.title}', date=r.introduced, body=r.version, pages='',
          origin='congress.gov (GPO)', locator=r.source_url, licence=PD)
z.close()

# 6. Presidential documents (American Presidency Project; excerpts as harvested, full text at the URL)
z = Zip('presidency_project')
seen = set()
for d in ['presidency_project/replication/raw_harvest', 'presidency_project/replication/full_run/raw_harvest']:
    for p in sorted(glob.glob(str(PROJ / d / '*.json'))):
        for x in json.load(open(p)).get('docs', []):
            nid = x.get('node') or safe((x.get('href') or x.get('url') or '').rsplit('/', 1)[-1])
            if nid in seen:
                continue
            seen.add(nid)
            z.add(f"app-{nid}", x.get('excerpt', ''), title=x.get('title', ''), date=x.get('iso_date', '')[:10],
                  body=x.get('person', ''), pages='', origin='American Presidency Project (UCSB)' +
                  ('' if str(x.get('excerpt_is_full')) == 'True' else '; excerpt of matching paragraphs'),
                  locator=x.get('url', ''), licence='public domain text (APP site terms apply to the compilation)')
z.close()

# 7. FRUS documents cited by the statement files (main text of each TEI <div type="document">)
from lxml import etree
TEI = '{http://www.tei-c.org/ns/1.0}'
want = {}
for sc in [CP / 'statements_csumf/full_run/data/all_sidecar.csv.gz', CP / 'statements_csumf/war_run/data/war_sidecar.csv.gz']:
    s = pd.read_csv(sc, dtype=str, keep_default_na=False, usecols=lambda c: c in ('source', 'doc_id'))
    for d in s[s.source.str.startswith('frus')].doc_id.unique():
        v, _, doc = d.partition('/')
        if doc:
            want.setdefault(v, set()).add(doc)
z = Zip('frus')
for v, docs in sorted(want.items()):
    f = REPO / 'volumes' / f'{v}.xml'
    if not f.exists():
        for doc in sorted(docs):
            z.add(f'{v}/{doc}', '', title='(volume file not found)', date='', body=v, pages='', origin='FRUS (Office of the Historian)',
                  locator=f'https://history.state.gov/historicaldocuments/{v}/{doc}', licence=PD)
        continue
    tree = etree.parse(str(f), etree.XMLParser(huge_tree=True, recover=True))
    for el in tree.iter(TEI + 'div'):
        did = el.get('{http://www.w3.org/XML/1998/namespace}id')
        if did not in docs:
            continue
        head = el.find(TEI + 'head')
        title = ' '.join(''.join(head.itertext()).split()) if head is not None else ''
        date = el.get('{http://history.state.gov/frus/ns/1.0}doc-dateTime-min', '')[:10]
        text = re.sub(r'\n\s*\n+', '\n\n', re.sub(r'[ \t\r]+', ' ', ''.join(el.itertext()))).strip()   # whole document incl. source notes
        z.add(f'{v}/{did}', text, title=title, date=date, body=v, pages='', origin='FRUS (Office of the Historian, TEI)',
              locator=f'https://history.state.gov/historicaldocuments/{v}/{did}', licence=PD)
z.close()

# 8. Local texts: Kennedy tapes transcripts, OCR of Michael's hearing PDFs, CMC-pilot newspaper OCR, pilot raw texts
z = Zip('local_and_pilot')
for p in sorted(glob.glob('/home/user/cmc_full/txt/*.txt')):
    stem = Path(p).stem
    kind = 'NYT OCR (ProQuest Historical Newspapers)' if ('New_York_Times' in stem or stem.startswith('NYT')) else \
        'hearing PDF OCR (Michael, Transcript Evi)' if stem.upper().startswith('HRG') or 'Hearing' in stem else 'Kennedy tapes / CMC pilot text'
    z.add(f'cmc_full/{stem}', open(p, errors='replace').read(), title=stem, date='', body='CMC pilot', pages='',
          origin=kind, locator=f'cmc_full/txt/{stem}.txt', licence=LIC)
for p in sorted(glob.glob(str(DATA / 'raw/*/*.txt'))):
    fam = Path(p).parent.name
    z.add(f'raw/{fam}/{Path(p).stem}', open(p, errors='replace').read(), title=Path(p).stem, date='', body=f'pilot {fam}',
          pages='', origin={'newspaper': 'ProQuest Historical Newspapers OCR', 'cq': 'CQ Almanac', 'hearing': PQ}.get(fam, fam),
          locator=f'data/raw/{fam}/{Path(p).name}', licence=LIC)
z.close()

with open(OUT / 'source_texts_manifest.csv', 'w', newline='') as fh:
    wr = csv.DictWriter(fh, FIELDS, extrasaction='ignore')
    wr.writeheader()
    wr.writerows(manifest)
print('manifest rows', len(manifest))
