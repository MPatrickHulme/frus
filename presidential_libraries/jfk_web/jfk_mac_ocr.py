#!/usr/bin/env python3
"""Mac-side loop for the JFK Library web harvest (Dec 13 resume).
- moves new jfkweb_b_*.bin bundles from Downloads root into Downloads/jfkweb_images/ (move only, never delete)
- records every page_id held in any bundle -> jfkweb_meta/bundled_ids.txt
- OCRs (native arm64 tesseract, psm 3, 1 thread per worker) only pages listed in notext_ids.txt
  (pages with no library-site text) -> jfkweb_ocr/<bundle>.jsonl.gz (one row per OCR'd page)
Usage: nice -n 15 python3 jfk_mac_ocr.py NOTEXT_IDS [--loop]   (env OCR_WORKERS, default 3; touch jfkweb_meta/STOP to end)"""
import sys, os, json, gzip, glob, subprocess, tempfile, time, shutil
from concurrent.futures import ThreadPoolExecutor
DL = os.path.expanduser('~/Dropbox/My Mac (MacBook-Air.attlocal.net)/Downloads')
IMG, OUT, META = (os.path.join(DL, d) for d in ('jfkweb_images', 'jfkweb_ocr', 'jfkweb_meta'))
for d in (IMG, OUT, META): os.makedirs(d, exist_ok=True)
TESS = '/opt/homebrew/bin/tesseract'
WORKERS = int(os.environ.get('OCR_WORKERS', '3'))
NOTEXT = set(open(sys.argv[1]).read().split())
IDX = os.path.join(META, 'bundle_ids.jsonl')  # bundle -> page ids cache
cache = {}
if os.path.exists(IDX):
    for l in open(IDX):
        r = json.loads(l); cache[r['b']] = r['ids']

def header(path):
    with open(path, 'rb') as f:
        n = int(f.read(8)); return json.loads(f.read(n)), 8 + n

PDFTOTEXT, PDFTOPPM = '/opt/homebrew/bin/pdftotext', '/opt/homebrew/bin/pdftoppm'

def ocr_pdf(b):
    # raw PDF page (tape transcripts): use its text layer if any, else render at 200 dpi and OCR
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'x.pdf'); open(p, 'wb').write(b)
        t = subprocess.run([PDFTOTEXT, '-layout', p, '-'], capture_output=True, timeout=120).stdout.decode('utf-8', 'replace')
        if len(t.strip()) >= 50: return t, 'pdf text layer'
        subprocess.run([PDFTOPPM, '-r', '200', '-gray', '-png', p, os.path.join(d, 'pg')], capture_output=True, timeout=300)
        out = []
        for png in sorted(glob.glob(os.path.join(d, 'pg*.png'))):
            out.append(subprocess.run([TESS, png, 'stdout', '--psm', '3'], capture_output=True, timeout=300,
                                      env={**os.environ, 'OMP_THREAD_LIMIT': '1'}).stdout.decode('utf-8', 'replace'))
        return '\f'.join(out), 'tesseract 5.5.5 arm64 eng psm3 (Mac, pdf 200dpi)'

def ocr(img):
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as f:
        f.write(img); p = f.name
    try:
        r = subprocess.run([TESS, p, 'stdout', '--psm', '3'], capture_output=True, timeout=300,
                           env={**os.environ, 'OMP_THREAD_LIMIT': '1'})
        return r.stdout.decode('utf-8', 'replace')
    finally: os.unlink(p)

def scan():
    for f in glob.glob(os.path.join(DL, 'jfkweb_b_*.bin')):
        dst = os.path.join(IMG, os.path.basename(f))
        if not os.path.exists(dst) and time.time() - os.path.getmtime(f) > 30: shutil.move(f, dst)
    files = sorted(glob.glob(os.path.join(IMG, 'jfkweb_b_*.bin')))
    with open(IDX, 'a') as g:
        for f in files:
            b = os.path.basename(f)[:-4]
            if b in cache or os.path.getsize(f) < 16: continue
            hdr, _ = header(f); cache[b] = [h['page_id'] for h in hdr]
            g.write(json.dumps({'b': b, 'ids': cache[b]}) + '\n')
    allids = set(i for v in cache.values() for i in v)
    tmp = os.path.join(META, 'bundled_ids.txt.tmp'); open(tmp, 'w').write('\n'.join(sorted(allids)) + '\n')
    os.replace(tmp, os.path.join(META, 'bundled_ids.txt'))
    return files

def do_bundle(f):
    b = os.path.basename(f)[:-4]; out = os.path.join(OUT, b + '.jsonl.gz')
    want = [i for i in cache.get(b, []) if i in NOTEXT]
    if not want: return out, 0
    hdr, off0 = header(f); data = open(f, 'rb').read()[off0:]
    hs = [h for h in hdr if h['page_id'] in NOTEXT and h.get('len')]
    def one(h):
        b = data[h['off']:h['off'] + h['len']]
        if h.get('kind') == 'pdf' or b[:5] == b'%PDF-': t, how = ocr_pdf(b)
        else: t, how = ocr(b), 'tesseract 5.5.5 arm64 eng psm3 (Mac)'
        r = {k: v for k, v in h.items() if k not in ('off', 'len')}
        r.update(text=t, n_chars=len(t.strip()), ocr=how); return r
    with ThreadPoolExecutor(WORKERS) as ex: rows = list(ex.map(one, hs))
    with gzip.open(out + '.tmp', 'wt') as g:
        for r in rows: g.write(json.dumps(r, ensure_ascii=False) + '\n')
    os.replace(out + '.tmp', out); return out, len(rows)

done_ok = set(os.path.basename(p)[:-9] for p in glob.glob(os.path.join(OUT, '*.jsonl.gz')))
skipped = set()
while True:
    files = scan(); n_ocr = 0
    for f in files:
        b = os.path.basename(f)[:-4]
        if b in done_ok or b in skipped: continue
        t = time.time(); out, k = do_bundle(f)
        if k: done_ok.add(b); n_ocr += k; print(f'{b} ocr {k} pages {time.time()-t:.0f}s', flush=True)
        else: skipped.add(b)
    got = set()
    for p in glob.glob(os.path.join(OUT, '*.jsonl.gz')):
        for l in gzip.open(p, 'rt'): got.add(json.loads(l)['page_id'])
    allb = set(i for v in cache.values() for i in v)
    json.dump({'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'bundles': len(cache), 'pages_bundled': len(allb),
               'notext_total': len(NOTEXT), 'notext_ocrd': len(got & NOTEXT), 'notext_not_bundled': len(NOTEXT - allb)},
              open(os.path.join(META, 'ocr_progress.json'), 'w'))
    open(os.path.join(META, 'notext_not_bundled.txt'), 'w').write('\n'.join(sorted(NOTEXT - allb)) + '\n')
    if '--loop' not in sys.argv or os.path.exists(os.path.join(META, 'STOP')): break
    time.sleep(60)
