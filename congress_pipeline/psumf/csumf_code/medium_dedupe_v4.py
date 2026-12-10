#!/usr/bin/env python3
"""[v4, final_20261209d: AFGHAN_SCOPE_FIX (default 1) and DROP_UIDS, see load()]
One medium label for every source, and no overlap between sources.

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
    transcripts (5) and hearing statements (6); Record-corpus tweets (1) beat
    Quorum tweets (2); FRUS letters by lawmakers (1) beat Quorum letters (2) and
    Dear Colleague letters (3). [v2, Dec 9 2026: owner's rule "use sources OTHER
    THAN QUORUM as much as possible" -- non-Quorum sources first in every pool;
    it supersedes the earlier card that put the Quorum tweet first. Code unchanged;
    the priorities live in medium_crosswalk_v2.csv.]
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
CROSSWALK = os.environ.get('CROSSWALK', os.path.join(HERE, 'medium_crosswalk_v2.csv'))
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
    # v4 (final_20261209d): CR_wars_wide names the war "Afghanistan War (2001-2016)", Quorum "(2001-2021)"; the
    # rename happens later in final_build (FX.fmt), so Record and Quorum Afghanistan rows never shared a scope.
    if os.environ.get('AFGHAN_SCOPE_FIX', '1') == '1':
        out['scope'] = out.scope.str.replace(r'^Afghanistan War \(2001-20\d\d\)$', 'Afghanistan War (2001-2021)', regex=True)
    # v4: Michael's own live collection (uids *_cc_*, listed by hooks_v4.py) is an open source, not Quorum
    # v4: rows dropped by service_v4.py (new-source rows dated outside the lawmaker's service) never enter the dedupe
    if os.environ.get('DROP_UIDS') and os.path.exists(os.environ['DROP_UIDS']):
        _drop = set(pd.read_csv(os.environ['DROP_UIDS'], dtype=str, keep_default_na=False).uid)
        out = out[~d[pick['uid']].isin(_drop).values]
    out['corpus'] = d[pick['corpus']].map(corpus_norm) if 'corpus' in pick else '*'
    # v4: Michael's own live collection (uids *_cc_*, listed by hooks_v4.py) is an open source, not Quorum (after the
    # corpus column is set, so it is not overwritten)
    if os.environ.get('LIVE_UIDS') and os.path.exists(os.environ['LIVE_UIDS']):
        _live = set(pd.read_csv(os.environ['LIVE_UIDS'], dtype=str, keep_default_na=False).uid)
        out.loc[out.uid.isin(_live), 'corpus'] = 'LiveCollection'
    spk = pd.Series('', index=d.index)
    for a in spk_cols:                      # first non-empty speaker id in alias order
        spk = spk.where(spk != '', d[a].str.strip().str.replace(r'\.0$', '', regex=True))
    out['spk'] = spk
    # v4: same-surname speaker fixes (final_build_v4 S2) known before the dedupe, so copies pair on the corrected member
    if os.environ.get('SPK_REMAP') and os.path.exists(os.environ['SPK_REMAP']):
        _rm = pd.read_csv(os.environ['SPK_REMAP'], dtype=str, keep_default_na=False).drop_duplicates('uid').set_index('uid').icpsr
        _hit = out.uid.isin(_rm.index)
        out.loc[_hit, 'spk'] = out.uid[_hit].map(_rm).values
    return out


OPEN200_FIX = os.environ.get('OPEN200_FIX', '1') == '1'
QCONTAIN_FLAG = os.environ.get('QCONTAIN_FLAG', '1') == '1'
OPEN200_REJECTED = []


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
        # v4 fix: war corpora (Hearings_war, Bills_war, ...) fall back to their base corpus before the type-only match
        # (adding CHRG made 'Committee hearing remarks (transcript)' non-unique, which left Hearings_war UNMAPPED)
        return by_pair.get((c, t)) or by_pair.get((re.sub(r'_war$', '', c), t)) or by_type.get(t) or \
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

    # v3 fix (final_20261209c): .indices are positions in the FILTERED frame R[R.spk != '']; v2 looked them up in the
    # unfiltered R, so every row after the first blank-speaker row was grouped with the wrong rows. In b the only
    # blank-speaker rows were in the last input (unid turns), so only its 194 resolved rows were affected; in c the new
    # inputs follow it. Positions are now taken in the filtered frame's own index.
    Rs = R[R.spk != '']
    groups = Rs.groupby(['set', 'pool', 'scope', 'spk'], sort=False).indices
    for (st, pool, scope, spk), idx in groups.items():
        if len(idx) < 2:
            continue
        win = POOL_DAYS.get(pool, DAYS)
        g = R.loc[Rs.index[idx], ['priority', 'len', 'd', 'text', 'uid']]
        g = g.sort_values(['priority', 'len'], ascending=[True, False], kind='stable')
        kept = defaultdict(list)            # priority -> sorted list of (ordinal day, row index)
        exact = {}
        for i, r in g.iterrows():
            day = r.d.toordinal() if pd.notna(r.d) else None
            ntext = norm(r.text)
            # same-source copy (same priority, same date)
            k_full = (r.priority, day, ntext)
            k_open = (r.priority, day, 'open', ntext[:200])
            jj = exact.get(k_full)
            if jj is None and k_open in exact and OPEN200_FIX:
                # v4 (audit 2026-12-10): an opening-200-character match alone made different statements copies; the
                # shorter text must lie >= 90% inside the longer one (5-gram containment), not just share the opening
                j0 = exact[k_open]; a, b = S(i), S(j0)
                inter = len(a & b)
                if inter / max(1, min(len(a), len(b))) >= 0.7: jj = j0   # shorter text >= 70% inside the longer: truncated and OCR/typography variants stay copies; different statements (< .5) do not
                else: OPEN200_REJECTED.append((R.at[i, 'uid'], R.at[j0, 'uid']))
            elif jj is None and k_open in exact:
                jj = exact[k_open]
            if jj is not None:
                j = jj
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

    # v4b (audit 2026-12-10 wave 2): Record/Quorum floor twins the speaker key missed (Quorum row without a speaker, an
    # old icpsr after a party switch, or a different member named): kept lower-priority congressional_record rows whose
    # 5-gram shingles lie >= 90% inside ONE kept higher-priority Record row of the same set and scope dated within +-1 day
    # -> 'copy of higher-priority source (speaker-free match)'. Pairs naming different speakers are logged. [FLOOR_NOSPK=1]
    NOSPK = []
    if os.environ.get('FLOOR_NOSPK', '1') == '1':
        cr = R[(R.keep == 1) & (R.pool == 'congressional_record')]
        hi = cr[cr.priority == 1]; lo = cr[cr.priority > 1]
        hidx = hi.groupby(['set', 'scope', 'd']).indices
        for qi, q in lo.iterrows():
            if pd.isna(q.d): continue
            qs = S(qi)
            nwords = len(str(R.at[qi, 'text']).split())
            if nwords < 40: continue          # short procedural lines recur across members
            if len(qs) < 10: continue
            best, bc = None, 0.0
            for dd in (q.d - pd.Timedelta(days=1), q.d, q.d + pd.Timedelta(days=1)):
                for k in hidx.get((q.set, q.scope, dd), []):
                    ri = hi.index[k]; c = len(qs & S(ri)) / len(qs)
                    if c > bc: best, bc = ri, c
            if best is not None and bc >= 0.9:
                sa, sb = str(q.spk), str(R.at[best, 'spk'])
                case = 'blank' if (sa == '' or sb == '') else ('same' if sa == sb else ('same_surname' if sa.split(':')[-1].split()[0:1] == sb.split(':')[-1].split()[0:1] else 'different'))
                if case == 'different' and nwords < 100:
                    NOSPK.append((R.at[qi, 'uid'], R.at[best, 'uid'], sa, sb, f'{bc:.3f}', case, 'kept_lt100w')); continue
                # guard (hand-check 2026-12-10: 4/20 different-member drops were distinct remarks inside a longer
                # multi-speaker Record block): different speakers and the Record row > 1.5x longer -> keep both
                if case == 'different' and len(str(R.at[best, 'text']).split()) > 1.5 * nwords:
                    NOSPK.append((R.at[qi, 'uid'], R.at[best, 'uid'], sa, sb, f'{bc:.3f}', case, 'kept_longer_block')); continue
                R.loc[qi, ['keep', 'reason', 'dup_of', 'containment', 'days_apart']] = [0, 'copy of higher-priority source (speaker-free match)', R.at[best, 'uid'], f'{bc:.3f}', str(abs((q.d - R.at[best, 'd']).days))]
                NOSPK.append((R.at[qi, 'uid'], R.at[best, 'uid'], sa, sb, f'{bc:.3f}', case, 'dropped'))
        pd.DataFrame(NOSPK, columns=['dropped_uid', 'kept_uid', 'dropped_spk', 'kept_spk', 'containment', 'speaker_case', 'action']).to_csv(f'{outdir}/floor_nospk_matches.csv', index=False)
    # v4 (audit 2026-12-10): a kept lower-priority congressional_record row (Quorum floor statement, often a whole day's
    # floor time) that contains kept Record rows of the same member and day (each >= 80% inside it): flag the pair
    # (record_inside = uids); drop the Quorum row only when the Record rows cover >= 80% of it (already >= THR_CROSS,
    # so the cross-source rule normally did it). No drop for partial coverage.
    R['record_inside'] = ''
    if QCONTAIN_FLAG:
        rec = R[(R.keep == 1) & (R.pool == 'congressional_record') & (R.priority == 1) & (R.spk != '')]
        qr = R[(R.keep == 1) & (R.pool == 'congressional_record') & (R.priority > 1) & (R.spk != '')]
        rix = rec.groupby(['set', 'scope', 'spk', 'd']).indices
        for qi, q in qr.iterrows():
            ids = rix.get((q.set, q.scope, q.spk, q.d))
            if ids is None: continue
            qs = S(qi); inside = []
            for k in ids:
                ri = rec.index[k]; rs = S(ri)
                if rs and len(rs & qs) / len(rs) >= 0.8: inside.append(R.at[ri, 'uid'])
            if inside: R.at[qi, 'record_inside'] = ';'.join(inside)
    dup_type = R.set_index(['set', 'uid']).source_label
    dup_type = dup_type[~dup_type.index.duplicated()]
    R['dup_of_source'] = [dup_type.get((s, u), '') if u else '' for s, u in zip(R.set, R.dup_of)]
    cols = ['set', 'file', 'uid', 'scope', 'date', 'spk', 'corpus', 'document_type', 'source_label', 'medium',
            'medium_group', 'setting', 'voice', 'pool', 'priority', 'keep', 'reason', 'dup_of', 'dup_of_source',
            'containment', 'days_apart', 'record_inside']
    R[cols].to_csv(f'{outdir}/medium_rows.csv.gz', index=False)
    pd.DataFrame(OPEN200_REJECTED, columns=['uid', 'open200_partner_not_copy']).to_csv(f'{outdir}/open200_rejected.csv', index=False)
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
