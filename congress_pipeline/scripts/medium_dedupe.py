#!/usr/bin/env python3
"""One medium label for every source, and no overlap between sources.

Usage:
  medium_dedupe.py OUTDIR SET=PATH [SET=PATH ...]

  SET is a label such as crises or wars. Rows only pair inside the same SET and
  the same crisis (crisis_id, else crisis_name, else war, else the uid prefix) (statement x crisis rows may repeat across crises; that is
  allowed). PATH is any CSV in the CSUMF 102-column layout (masters or new
  statements) or a coding-kit corpus (speech_id/speakerid aliases are accepted).

Environment:
  CROSSWALK  medium_crosswalk.csv (default: replication_statements/ next to this script)
  THR_CROSS  shingle containment that makes a lower-priority row a copy (0.5)
  SHINGLE    words per shingle (5)
  DAYS       date window for cross-source copies (3); per-pool overrides below

Rules:
  * Each (corpus, document_type) maps to a medium (Hearing, Floor speech, Tweet,
    Letter, Committee report views, ...) and an overlap pool with a priority.
    Examples: Record floor speech (1) beats a Quorum floor statement (2); a
    published hearing (1) beats Quorum verified transcripts (4), manual
    transcripts (5) and hearing statements (6); Quorum tweets (1) beat CR-corpus
    tweets (2).
  * Cross-source copy: same SET, crisis, pool and speaker; dated within DAYS;
    and at least THR_CROSS of the row's word 5-grams appear in the kept
    higher-priority rows of that speaker in the window. The higher-priority row
    is kept.
  * Same-source copy: same pool priority, speaker, crisis and date, and the same
    full text or the same opening 200 characters (the longer one is kept).
Outputs: medium_rows.csv.gz (one line per input row: medium labels, keep, reason,
dup_of), medium_overlap_summary.csv, medium_overlap_pairs.csv, medium_log.json.
Inputs are never modified.
"""
import bisect, json, os, re, sys, zlib
from collections import defaultdict
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CROSSWALK = os.environ.get('CROSSWALK', os.path.join(HERE, '..', 'replication_statements', 'medium_crosswalk.csv'))
THR_CROSS = float(os.environ.get('THR_CROSS', '0.5'))
SHINGLE = int(os.environ.get('SHINGLE', '5'))
DAYS = int(os.environ.get('DAYS', '3'))
POOL_DAYS = {'committee_report': 30, 'bill': 0, 'tweet': 1}
ALIASES = {'uid': ['uid', 'speech_id'], 'spk': ['icpsr', 'speakerid', 'speaker_id', 'bioname', 'lawmaker'],
           'scope': ['crisis_id', 'crisis_name', 'war'], 'date': ['date'], 'text': ['text'],
           'document_type': ['document_type'], 'corpus': ['corpus']}


def norm(t):
    return re.sub(r'[^a-z0-9]+', ' ', str(t).lower()).strip()


def shingles(t):
    w = norm(t).split()
    if len(w) < SHINGLE:
        return {zlib.crc32(' '.join(w).encode())}
    return {zlib.crc32(' '.join(w[i:i + SHINGLE]).encode()) for i in range(len(w) - SHINGLE + 1)}


def corpus_norm(c):
    c = str(c).strip()
    lc = c.lower()
    if lc in ('cr', 'congressional record') or lc.startswith('cr_') or lc.startswith('congressional'):
        return 'CR'
    if lc.startswith('quorum'):
        return 'Quorum'
    return c


def load(setname, path):
    head = pd.read_csv(path, nrows=0).columns
    pick = {}
    for k, al in ALIASES.items():
        for a in al:
            if a in head:
                pick[k] = a
                break
    spk_cols = [a for a in ALIASES['spk'] if a in head]
    scope_cols = [a for a in ALIASES['scope'] if a in head]
    use = sorted(set(pick.values()) | set(spk_cols) | set(scope_cols))
    d = pd.read_csv(path, dtype=str, keep_default_na=False, usecols=use, low_memory=False)
    out = pd.DataFrame({'set': setname, 'file': os.path.basename(path)}, index=d.index)
    for k in ('uid', 'date', 'text', 'document_type'):
        if k not in pick:
            sys.exit(f'{path}: no column for {k}')
        out[k] = d[pick[k]]
    # scope = crisis (or war): first non-empty of crisis_id, crisis_name, war, uid prefix
    sc = pd.Series('', index=d.index)
    for a in scope_cols:
        sc = sc.where(sc != '', d[a].str.strip())
    out['scope'] = sc.where(sc != '', d[pick['uid']].str.split(':').str[0])
    out['corpus'] = d[pick['corpus']].map(corpus_norm) if 'corpus' in pick else '*'
    spk = pd.Series('', index=d.index)
    for a in spk_cols:                      # first non-empty speaker id in alias order
        spk = spk.where(spk != '', d[a].str.strip().str.replace(r'\.0$', '', regex=True))
    out['spk'] = spk
    return out


def main():
    outdir, specs = sys.argv[1], sys.argv[2:]
    os.makedirs(outdir, exist_ok=True)
    R = pd.concat([load(*s.split('=', 1)) for s in specs], ignore_index=True)
    X = pd.read_csv(CROSSWALK, dtype=str, keep_default_na=False)
    X['priority'] = X.priority.astype(int)
    labs = ['medium', 'medium_group', 'setting', 'voice', 'pool', 'priority', 'source_label']
    by_pair = {(r['corpus'], r['document_type']): [r[k] for k in labs] for _, r in X.iterrows()}
    uniq = X.groupby('document_type').filter(lambda g: len(g) == 1)
    by_type = {r['document_type']: [r[k] for k in labs] for _, r in uniq.iterrows()}

    def lab(c, t):
        return by_pair.get((c, t)) or by_type.get(t) or \
            ['UNMAPPED', 'UNMAPPED', '', '', 'unmapped:' + t, 1, f'{c}: {t}']
    L = pd.DataFrame([lab(c, t) for c, t in zip(R.corpus, R.document_type)], columns=labs, index=R.index)
    R = pd.concat([R, L], axis=1)
    R['priority'] = R.priority.astype(int)
    R['d'] = pd.to_datetime(R.date.str[:10], errors='coerce')
    R['len'] = R.text.str.len()
    R['keep'], R['reason'], R['dup_of'], R['containment'], R['days_apart'] = 1, '', '', '', ''

    sh = {}

    def S(i):
        u = (R.at[i, 'set'], R.at[i, 'uid'])
        if u not in sh:
            sh[u] = shingles(R.at[i, 'text'])
        return sh[u]

    groups = R[R.spk != ''].groupby(['set', 'pool', 'scope', 'spk'], sort=False).indices
    for (st, pool, scope, spk), idx in groups.items():
        if len(idx) < 2:
            continue
        win = POOL_DAYS.get(pool, DAYS)
        g = R.loc[R.index[idx], ['priority', 'len', 'd', 'text', 'uid']]
        g = g.sort_values(['priority', 'len'], ascending=[True, False], kind='stable')
        kept = defaultdict(list)            # priority -> sorted list of (ordinal day, row index)
        exact = {}
        for i, r in g.iterrows():
            day = r.d.toordinal() if pd.notna(r.d) else None
            ntext = norm(r.text)
            # same-source copy (same priority, same date)
            k_full = (r.priority, day, ntext)
            k_open = (r.priority, day, 'open', ntext[:200])
            if k_full in exact or k_open in exact:
                j = exact.get(k_full, exact.get(k_open))
                R.loc[i, ['keep', 'reason', 'dup_of', 'containment', 'days_apart']] = \
                    [0, 'copy within source', R.at[j, 'uid'], '1.0', '0']
                continue
            # cross-source copy (higher priority = lower number, kept rows only)
            cands = []
            if day is not None:
                for p, lst in kept.items():
                    if p >= r.priority:
                        continue
                    lo = bisect.bisect_left(lst, (day - win, -1))
                    hi = bisect.bisect_right(lst, (day + win, 1 << 62))
                    cands += [j for _, j in lst[lo:hi]]
            if cands:
                mine = S(i)
                union = set().union(*(S(j) for j in cands))
                c = len(mine & union) / max(1, len(mine))
                if c >= THR_CROSS:
                    best = max(cands, key=lambda j: len(mine & S(j)))
                    R.loc[i, ['keep', 'reason', 'dup_of', 'containment', 'days_apart']] = \
                        [0, 'copy of higher-priority source', R.at[best, 'uid'], f'{c:.3f}',
                         str(abs(day - R.at[best, 'd'].toordinal()))]
                    continue
            exact[k_full] = i
            exact[k_open] = i
            if day is not None:
                bisect.insort(kept[r.priority], (day, i))

    dup_type = R.set_index(['set', 'uid']).source_label
    dup_type = dup_type[~dup_type.index.duplicated()]
    R['dup_of_source'] = [dup_type.get((s, u), '') if u else '' for s, u in zip(R.set, R.dup_of)]
    cols = ['set', 'file', 'uid', 'scope', 'date', 'spk', 'corpus', 'document_type', 'source_label', 'medium',
            'medium_group', 'setting', 'voice', 'pool', 'priority', 'keep', 'reason', 'dup_of', 'dup_of_source',
            'containment', 'days_apart']
    R[cols].to_csv(f'{outdir}/medium_rows.csv.gz', index=False)
    summ = (R.groupby(['set', 'medium', 'source_label']).agg(rows=('uid', 'size'), kept=('keep', 'sum'))
            .assign(dropped=lambda t: t.rows - t.kept).reset_index())
    summ.to_csv(f'{outdir}/medium_overlap_summary.csv', index=False)
    pairs = (R[R.keep == 0].groupby(['set', 'medium', 'source_label', 'dup_of_source', 'reason'])
             .size().rename('n').reset_index().sort_values('n', ascending=False))
    pairs.to_csv(f'{outdir}/medium_overlap_pairs.csv', index=False)
    log = dict(inputs=specs, crosswalk=CROSSWALK, thr_cross=THR_CROSS, shingle=SHINGLE, days=DAYS,
               pool_days=POOL_DAYS, rows=len(R), kept=int(R.keep.sum()),
               no_speaker=int((R.spk == '').sum()),
               unmapped=R[R.medium == 'UNMAPPED'].source_label.value_counts().to_dict())
    json.dump(log, open(f'{outdir}/medium_log.json', 'w'), indent=1)
    print(json.dumps(log, indent=1))
    print(summ.to_string())
    print(pairs.head(30).to_string())


if __name__ == '__main__':
    main()
