#!/usr/bin/env python3
"""Build the Chrome download queue of JFK document page images not yet held.
usage: python3 build_queue.py BUNDLED_IDS OUT   (run in this folder)
Order: pages without library-site text first, then folders by priority (1,2,3...), page order.
Skips pages already in bundles (Mac bundled_ids.txt + ids of bundles 00004-00202) and the
'Gifts, photographs, autographs' folders. Line: page_id,folder_id,page_no,n_pages,prio,image_url"""
import sys, gzip
held = set(open(sys.argv[1]).read().split()) | set(gzip.open('local_ids_b0004_0202.txt.gz', 'rt').read().split())
notext = set(open('notext_ids.txt').read().split())
P = {}; skipf = set()
for l in open('folders_prio.csv'):
    f, p, g = l.strip().split(','); P[f] = int(p or 9)
    if g == '1': skipf.add(f)
rows = []
for i, l in enumerate(gzip.open('jfk_web_pages_index.csv.gz', 'rt')):
    if i == 0: continue
    pid, fid, pno, n, url = l.rstrip('\n').split(',', 4)
    if pid in held or fid in skipf: continue
    rows.append((0 if pid in notext else 1, P.get(fid, 9), fid, int(pno), f'{pid},{fid},{pno},{n},{P.get(fid, 9)},{url}'))
rows.sort()
open(sys.argv[2], 'w').write('\n'.join(r[-1] for r in rows) + '\n')
print('queue', len(rows), 'notext', sum(r[0] == 0 for r in rows), 'held', len(held), 'skipped gift folders', len(skipf))
