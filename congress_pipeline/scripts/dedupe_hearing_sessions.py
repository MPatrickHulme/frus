"""Drop sittings printed twice in the hearing statement file (2026-12-07).

The same committee sitting can appear in two volumes of the hearing collection: e.g. the joint SFRC-SASC mark-up of
19 Sep 1962 is both in the SFRC Executive Sessions Historical Series volume for 1962 (hrg-1962-for-0001, edited and
printed) and in the original typed transcript (hrg-1962-sas-0063, "Hearings Unpublished"). Both copies were coded, so
the lawmakers counted twice and the two media looked like independent sources.

Rule: for each crisis x sitting date with turns from two or more hearing volumes, a volume's turns are a copy of
another's when at least 30% of them (and at least 3) have a near-identical turn by the same lawmaker in the other
volume (letters only, first 300 characters, difflib ratio >= 0.80). The copy's turns for that date are moved to the
duplicates file. Kept: the published volume over an unpublished one, then the volume with more turns that day.

Usage: python3 dedupe_hearing_sessions.py MAIN.csv SIDECAR.csv.gz
       writes MAIN.csv (rewritten without the copies), MAIN_duplicates.csv, dedupe_log.json next to MAIN.csv
"""
import csv, difflib, json, re, sys
from pathlib import Path
import pandas as pd
csv.field_size_limit(10 ** 9)

MIN_SHARE, MIN_PAIRS, RATIO = 0.30, 3, 0.80


def key(t):
    return re.sub(r'[^a-z]', '', str(t).lower())[:300]


def similar(a, b):
    if not a or not b: return False
    if a[:120] in b or b[:120] in a: return True
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= RATIO


def main(main_path, side_path):
    main_path = Path(main_path)
    m = pd.read_csv(main_path, dtype=str, keep_default_na=False)
    cols = list(m.columns)
    side = pd.read_csv(side_path, dtype=str, keep_default_na=False, usecols=['uid', 'hearing_id', 'subtype'])
    m = m.merge(side, on='uid', how='left')
    m['k'] = [key(t) for t in m.text]
    drop, log = set(), []
    for (cid, date), g in m.groupby(['crisis_id', 'date']):
        vols = g.hearing_id.unique()
        if len(vols) < 2: continue
        by = {v: g[g.hearing_id == v] for v in vols}
        for a in vols:
            for b in vols:
                if a >= b: continue
                A, B = by[a], by[b]
                pairs = 0
                for r in B.itertuples():
                    cand = A[A.speaker_id == r.speaker_id]
                    if any(similar(r.k, x) for x in cand.k): pairs += 1
                share_b = pairs / max(1, len(B)); share_a = pairs / max(1, len(A))
                if pairs < MIN_PAIRS or max(share_a, share_b) < MIN_SHARE: continue
                pub = lambda v: 0 if 'Unpublished' in (by[v].subtype.iloc[0] or '') else 1
                keep, lose = sorted([a, b], key=lambda v: (pub(v), len(by[v])), reverse=True)
                drop |= set(by[lose].uid)
                log.append(dict(crisis_id=cid, date=date, kept=keep, dropped=lose, n_kept=len(by[keep]), n_dropped=len(by[lose]),
                                matched_pairs=pairs))
    d = m[m.uid.isin(drop)]
    k = m[~m.uid.isin(drop)]
    kw = dict(index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
    d[cols].to_csv(main_path.with_name(main_path.stem + '_duplicates.csv'), **kw)
    k[cols].to_csv(main_path, **kw)
    json.dump(dict(rows_in=len(m), rows_dropped=len(d), sittings=log), open(main_path.with_name('dedupe_log.json'), 'w'), indent=1)
    print('rows', len(m), 'dropped', len(d), 'sittings', len(log))
    for x in log[:40]: print(x)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
