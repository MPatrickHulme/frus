"""Re-source Quorum tweets to Tweets of Congress (2017-06-21 to 2023-07-11), and split the Tweets of Congress candidates
into tweets the dataset already has (keep their labels) and new ones (to code). Dec 9 2026; Michael: "Can tweets beore
2024 be repalce with tweets of congress" and "Replace Quorum with other sources a much as possible". Same design as
newsrc_resource.py (press releases); Quorum rows outside the archive's span stay as they are.

Same tweet = same unit (crisis id, or war), same ICPSR, dates at most one day apart (the archive dates tweets in US
Eastern time; Quorum has no time of day), and one of these rules on normalized texts (HTML entities unescaped, links
and ellipses dropped, lowercase, every non-alphanumeric run -> one space):
  id            CR-corpus (UCSD) tweets only: the uid's tail is the status id of the archive tweet
  exact         the texts are equal (the archive text, or the archive tweet's own comment when it quotes a tweet)
  quote_prefix  the archive tweet quotes another one and the Quorum text starts with the comment (at least 3 words)
                and names the quoted account later on (Quorum inlines quotes as 'comment Name (@user): quoted text')
  prefix        one text starts with the other (shorter at least 8 words) and the shorter is at least 70% as long
                (Quorum cut pre-2018 tweets at about 115 characters plus a link)
  near          difflib ratio at least .9, both at least 4 words
Truncated copies shorter than 70% of the full tweet (prefix rule, shorter at least 10 words) are fragments, handled as
for press releases: Quorum shorter -> the full tweet is CODED (new item) and the Quorum row becomes its duplicate in the
analysis file (reason quorum_fragment_of_open_source); archive shorter -> the Quorum row stays the item and the archive
copy is not coded (full file only, Quorum labels).

Clusters per unit and member: a candidate that matches a CR-corpus tweet is a copy of that already non-Quorum item
(full file only, with its labels; ctweet_cr_copies); Quorum rows it also matches are listed against the CR uid
(tweet_quorum_cr_map: the rebuild drops them from the analysis file as copies of the CR row). Otherwise a candidate
that matches Quorum rows re-sources them: the re-sourced row is the Quorum row with uid ({unit}:ctweet-{status id}),
corpus 'TweetsOfCongress', document_type 'Tweet' and text taken from the archive, labels_from_uid = the Quorum uid; it
keeps the Quorum row's date, crisis fields, member fields and every label column. Quorum rows still unmatched are
searched in the WHOLE archive for that member and date (+-1 day), retweets and tweets outside our term filter included,
since Quorum kept retweets ('RT @user: ...').

Usage (Mac): python3 ctweets_resource.py FULL_DIR CTWEETS_BUILD_DIR CTWEETS_DIR OUTDIR
  FULL_DIR            final_20261209 (CSUMF_{crises,wars}_full.csv.gz)
  CTWEETS_BUILD_DIR   ctweets_build.py output (ctweets_{crises,wars}_wide.csv.gz + _sidecar.csv.gz)
  CTWEETS_DIR         the archive (daily YYYY-MM-DD.json + historical-users-filtered.json), for the reverse pass
  env CSUMF_LOOKUPS, CSUMF_CRISES (as cpress_build.py)
Writes OUTDIR/
  tweet_resource_map_{set}.csv            quorum_uid, ctweet_uid, direction, role, rule, ratio, length_ratio, date_diff
  ctweets_{set}_resourced_wide.csv.gz     re-sourced rows (CSUMF columns + labels_from_uid), labelled, ready to merge
  ctweets_{set}_resourced_sidecar.csv.gz  tweet_id, screen_name, account_type, link, time, kind, ctweet_date, rule, ...
  tweet_cr_map_{set}.csv                  ctweet_uid, cr_uid, rule, ratio, date_diff
  tweet_quorum_cr_map_{set}.csv           quorum_uid, cr_uid, via_ctweet_uid (Quorum copies of CR-corpus tweets)
  ctweets_{set}_cr_copies_wide.csv.gz     archive copies of CR-corpus tweets, with the CR labels (+ labels_from_uid)
  ctweets_{set}_new_wide.csv.gz (+ _sidecar)  candidates no labelled row has: to code
  ctweets_{set}_new_copies.csv (+ _wide)  the same tweet again from another account of the member: not coded; takes its
                                          primary's labels after coding (copy_uid -> primary_uid)
  tweet_fragment_map_{set}.csv            quorum_uid, ctweet_uid, direction, shorter, action, length_ratio, date_diff, words
  ctweets_{set}_fragment_copies_wide.csv.gz  archive fragments of a Quorum tweet, with that row's labels
  tweet_resource_review_{set}.csv         weakest accepted pairs, fragments and near misses with texts (keep private)
  tweet_resource_log.json
"""
import difflib, html, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cpress_build as CB
import ctweets_build as TB
import newsrc_resource as NR

LINK = re.compile(r'https?://\S+|pic\.twitter\.com/\S+|www\.\S+')
QT_HANDLE = re.compile(r'QT @(\w+)')
MIN_LR, MIN_PREFIX_WORDS, MIN_FRAG_WORDS, MIN_NEAR = 0.7, 8, 10, 0.9
RANK = {'id': 6, 'exact': 5, 'quote_prefix': 4, 'prefix': 3, 'near': 2}
SWAP_CORPUS = 'TweetsOfCongress'
SIDE_KEEP = ['tweet_id', 'screen_name', 'user_id', 'account_type', 'time', 'link', 'source', 'kind', 'bioguide_id']


def tnorm(s):
    s = LINK.sub(' ', html.unescape(str(s or '')).lower()).replace('…', ' ')
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', s).split())


class Tw:
    """an archive tweet in comparable form"""
    __slots__ = ('uid', 'tid', 'text', 'kind', 'full', 'own', 'handle', 'quoted', 'dn', 'meta')

    def __init__(self, uid, tid, text, dn, meta=None):
        self.uid, self.tid, self.text, self.dn, self.meta = uid, str(tid), text, dn, meta or {}
        self.kind, own, quoted = TB.split_tweet(text)
        self.full, self.own = tnorm(text), tnorm(own)
        m = QT_HANDLE.search(quoted or '')
        # normalised like the reference text (an underscore in a handle becomes a space)
        self.handle = tnorm(m.group(1)) if m else ''
        self.quoted = tnorm(quoted[m.end():]) if m else ''


def compare(q, t):
    """q: normalized reference (Quorum or CR) text; t: Tw. -> (rule, ratio, length_ratio) | ('frag', shorter, lr) | None"""
    if not q: return None
    if q == t.full or (t.own and q == t.own): return ('exact', 1.0, 1.0)
    if t.kind == 'quote' and t.handle:
        # Quorum writes a quote tweet as 'comment Name (@handle): quoted text…'; the archive as
        # 'comment [link] QT @handle quoted text'. Same comment, then the handle within a display name's length, then
        # (when Quorum shows it) the start of the quoted text, possibly cut mid-word.
        lr = round(min(len(q), len(t.full)) / max(len(q), len(t.full)), 4)
        if len(t.own.split()) >= 3 and q.startswith(t.own + ' ') and t.handle in q[len(t.own):]:
            return ('quote_prefix', 1.0, lr)
        qq, ow = ' ' + q + ' ', (' ' + t.own + ' ') if t.own else ' '
        if qq.startswith(ow):
            h = qq.find(' ' + t.handle + ' ', len(ow) - 1)
            if h >= 0 and len(qq[len(ow):h].split()) <= 6:
                rest = qq[h + len(t.handle) + 2:].strip()
                if len(rest.split()) >= 3 and t.quoted.startswith(rest):
                    return ('quote_prefix', 1.0, lr)
    for x in {t.full, t.own}:
        if not x: continue
        a, b = (q, x) if len(q) <= len(x) else (x, q)
        if b.startswith(a) and len(a.split()) >= MIN_PREFIX_WORDS:
            lr = round(len(a) / len(b), 4)
            if lr >= MIN_LR: return ('prefix', 1.0, lr)
            if len(a.split()) >= MIN_FRAG_WORDS: return ('frag', 'quorum' if a is q else 'ctweet', lr)
    best = None
    for x in {t.full, t.own}:
        if not x or len(q.split()) < 4 or len(x.split()) < 4: continue
        sm = difflib.SequenceMatcher(None, q, x, autojunk=False)
        if sm.real_quick_ratio() < MIN_NEAR or sm.quick_ratio() < MIN_NEAR: continue
        r = sm.ratio()
        if r >= MIN_NEAR and (best is None or r > best[1]):
            best = ('near', round(r, 4), round(min(len(q), len(x)) / max(len(q), len(x)), 4))
    return best


def better(a, b):
    """a, b: (rule, ratio, lr, absdd) -> True if a beats b"""
    return b is None or (RANK[a[0]], a[1], -a[3], a[2]) > (RANK[b[0]], b[1], -b[3], b[2])


def is_tweet(dt):
    return str(dt).strip().lower() in ('tweet', 'tweets', 'twitter')


def load_refs(path, log):
    """Quorum tweets (any date: span checked later) and CR-corpus tweets of one full file."""
    qs, rs = [], []
    for ch in pd.read_csv(path, dtype=str, keep_default_na=False, chunksize=100_000):
        t = ch[ch.document_type.map(is_tweet)]
        qs.append(t[t.corpus.str.startswith('Quorum')]); rs.append(t[t.corpus == 'CR'])
    Q, R = pd.concat(qs, ignore_index=True), pd.concat(rs, ignore_index=True)
    log.update(quorum_tweets=len(Q), quorum_tweets_no_icpsr=int((Q.icpsr.str.strip() == '').sum()), cr_tweets=len(R))
    return Q, R


def main(full_dir, build_dir, archive, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    lo = (pd.Timestamp(TB.FIRST_DAY) - pd.Timestamp('1970-01-01')).days - 1
    hi = (pd.Timestamp(TB.LAST_DAY) - pd.Timestamp('1970-01-01')).days + 1
    log, data = {}, {}
    for s in ('crises', 'wars'):
        lg = log.setdefault(s, {})
        Q, R = load_refs(Path(full_dir) / f'CSUMF_{s}_full.csv.gz', lg)
        C = pd.read_csv(Path(build_dir) / f'ctweets_{s}_wide.csv.gz', dtype=str, keep_default_na=False)
        S = pd.read_csv(Path(build_dir) / f'ctweets_{s}_sidecar.csv.gz', dtype=str, keep_default_na=False)
        ccols = list(C.columns)
        labcols = [c for c in ccols if c.startswith(NR.LABEL_PREFIX) or c in NR.LABEL_EXTRA]
        for D in (Q, R, C):
            D['unit'] = [NR.unit_of(s, c, n) for c, n in zip(D.crisis_id, D.crisis_name)]
            D['ic'] = D.icpsr.map(NR.norm_int)
            D['dn'] = NR.daynum(D.date)
        Q['nt'] = Q.text.map(tnorm); R['nt'] = R.text.map(tnorm)
        R['tid'] = R.uid.str.split(':').str[-1].where(R.uid.str.split(':').str[-1].str.fullmatch(r'\d{15,20}'), '')
        Q['in_span'] = (Q.dn >= lo) & (Q.dn <= hi) & (Q.ic != '')
        lg.update(quorum_tweets_in_span=int(Q.in_span.sum()), cr_tweets_with_status_id=int((R.tid != '').sum()),
                  ctweet_candidates=len(C))
        sid = dict(zip(S.uid, S.tweet_id))
        tws = [Tw(u, sid.get(u, ''), t, d) for u, t, d in zip(C.uid, C.text, C.dn)]
        qidx, ridx = defaultdict(list), defaultdict(list)
        for i in range(len(Q)):
            if Q.in_span.iat[i]: qidx[(Q.unit.iat[i], Q.ic.iat[i])].append(i)
        for i in range(len(R)): ridx[(R.unit.iat[i], R.ic.iat[i])].append(i)
        pairs, crp, frags, near = [], [], [], []
        for j, (u, ic) in enumerate(zip(C.unit, C.ic)):
            t = tws[j]
            for refs, idx, kind in ((R, ridx, 'cr'), (Q, qidx, 'quorum')):
                for i in idx.get((u, ic), []):
                    dd = int(refs.dn.iat[i] - t.dn)
                    if abs(dd) > 1: continue
                    if kind == 'cr' and refs.tid.iat[i] and refs.tid.iat[i] == t.tid: r = ('id', 1.0, 1.0)
                    else: r = compare(refs.nt.iat[i], t)
                    if r is None: continue
                    if r[0] == 'frag':
                        if kind == 'quorum':
                            frags.append(dict(quorum_uid=refs.uid.iat[i], ctweet_uid=t.uid, direction='forward',
                                              shorter=r[1], length_ratio=r[2], date_diff=dd,
                                              quorum_words=len(refs.nt.iat[i].split()), ctweet_words=len(t.full.split())))
                        continue
                    rec = dict(ctweet_uid=t.uid, rule=r[0], ratio=r[1], length_ratio=r[2], date_diff=dd)
                    if kind == 'cr': crp.append(dict(rec, cr_uid=refs.uid.iat[i]))
                    else: pairs.append(dict(rec, quorum_uid=refs.uid.iat[i], direction='forward'))
        data[s] = dict(Q=Q, R=R, C=C, S=S, ccols=ccols, labcols=labcols, tws=tws, pairs=pairs, crp=crp, frags=frags,
                       near=near)
        lg.update(forward_quorum_pairs=len(pairs), forward_cr_pairs=len(crp), forward_fragments=len(frags))
        print(s, 'forward', json.dumps(lg), flush=True)
    # reverse pass: in-span Quorum tweets with no forward pair, against every archive tweet of the member-day (+-1)
    need = set()
    for s, d in data.items():
        Q = d['Q']; used = {p['quorum_uid'] for p in d['pairs']} | {f['quorum_uid'] for f in d['frags']}
        d['unmatched'] = [i for i in range(len(Q)) if Q.in_span.iat[i] and Q.uid.iat[i] not in used]
        for i in d['unmatched']:
            for k in (-1, 0, 1): need.add((Q.ic.iat[i], int(Q.dn.iat[i]) + k))
    acct, _ = TB.accounts(archive)
    L = CB.Lookups(); bio = CB.bioguide_map(L)
    corpus = defaultdict(list); n_tw = 0; ic_cache = {}
    for d0, f in TB.day_files(archive).items():
        try: tweets = json.load(open(f))
        except ValueError: continue
        for t in tweets:
            a = acct.get(str(t.get('user_id')))
            if not a: continue
            n_tw += 1
            td = (t.get('time') or '')[:10] or d0
            key = (a['bioguide'], td)
            if key not in ic_cache: ic_cache[key] = CB.icpsr_of(bio, a['bioguide'], td)
            ic = ic_cache[key]
            if not ic: continue
            dn = int((pd.Timestamp(td) - pd.Timestamp('1970-01-01')).days)
            if (str(ic), dn) not in need: continue
            text = html.unescape(t.get('text') or '').strip()
            corpus[(str(ic), dn)].append(Tw('', t.get('id', ''), text, dn, meta=dict(
                tweet_id=str(t.get('id', '')), screen_name=t.get('screen_name', ''), user_id=str(t.get('user_id', '')),
                account_type=a['account_type'], time=t.get('time', ''), link=t.get('link', ''),
                source=t.get('source', ''), bioguide_id=a['bioguide'], ctweet_date=td)))
    log.update(archive_member_tweets=n_tw, member_days_needed=len(need), member_days_found=len(corpus))
    for s, d in data.items():
        lg = log[s]
        Q, R, C, S, ccols, labcols = d['Q'], d['R'], d['C'], d['S'], d['ccols'], d['labcols']
        pairs, crp, frags = d['pairs'], d['crp'], d['frags']
        rev, revfrag, near = {}, {}, []
        for i in d['unmatched']:
            ic, dn, q = Q.ic.iat[i], int(Q.dn.iat[i]), Q.nt.iat[i]
            best, fb, miss = None, None, None
            for k in (-1, 0, 1):
                for t in corpus.get((ic, dn + k), []):
                    r = compare(q, t)
                    if r is None:
                        if len(q.split()) >= 4 and t.full:
                            rr = difflib.SequenceMatcher(None, q, t.full, autojunk=False).quick_ratio()
                            if rr >= 0.75 and (miss is None or rr > miss[1]): miss = (t, rr, k)
                        continue
                    if r[0] == 'frag':
                        if r[1] == 'quorum' and (fb is None or r[2] > fb[1]): fb = (t, r[2], k)
                        continue
                    cand = (r[0], r[1], r[2], abs(k))
                    if best is None or better(cand, best[0]): best = (cand, t, k)
            if best:
                (rule, ratio, lr, _), t, k = best
                cu = f"{Q.unit.iat[i]}:ctweet-{t.tid}"
                rev.setdefault(cu, t)
                pairs.append(dict(quorum_uid=Q.uid.iat[i], ctweet_uid=cu, direction='reverse', rule=rule, ratio=ratio,
                                  length_ratio=lr, date_diff=-k))
            elif fb:
                t, lr, k = fb
                cu = f"{Q.unit.iat[i]}:ctweet-{t.tid}"
                revfrag.setdefault(cu, (t, i))
                frags.append(dict(quorum_uid=Q.uid.iat[i], ctweet_uid=cu, direction='reverse', shorter='quorum',
                                  length_ratio=lr, date_diff=-k, quorum_words=len(q.split()), ctweet_words=len(t.full.split())))
            elif miss:
                t, rr, k = miss
                near.append(dict(quorum_uid=Q.uid.iat[i], ctweet_uid=f"{Q.unit.iat[i]}:ctweet-{t.tid}", ratio=round(rr, 4),
                                 date_diff=-k, quorum_head=Q.text.iat[i][:300], ctweet_head=t.text[:300]))
        # --- CR copies: a candidate matching a CR-corpus tweet is that tweet again
        CRP = pd.DataFrame(crp, columns=['ctweet_uid', 'cr_uid', 'rule', 'ratio', 'length_ratio', 'date_diff'])
        CRP['rk'] = CRP.rule.map(RANK)
        CRP = CRP.sort_values(['ctweet_uid', 'rk', 'ratio'], ascending=[True, False, False]).drop_duplicates('ctweet_uid')
        CRP.drop(columns='rk').to_csv(out / f'tweet_cr_map_{s}.csv', index=False)
        cr_of = dict(zip(CRP.ctweet_uid, CRP.cr_uid))
        # --- Quorum pairs: best archive tweet per Quorum row; a candidate that is a CR copy hands its Quorum rows to CR
        P = pd.DataFrame(pairs, columns=['quorum_uid', 'ctweet_uid', 'direction', 'rule', 'ratio', 'length_ratio',
                                         'date_diff'])
        P = P.astype({'ratio': float, 'length_ratio': float, 'date_diff': int})
        P['rk'] = P.rule.map(RANK); P['add'] = P.date_diff.abs()
        P = P.sort_values(['quorum_uid', 'rk', 'ratio', 'add', 'ctweet_uid'], ascending=[True, False, False, True, True])
        P['role'] = 'primary'
        P.loc[P.duplicated('quorum_uid', keep='first'), 'role'] = 'extra'
        QCR = P[P.ctweet_uid.isin(cr_of) & (P.role == 'primary')]
        QCR = pd.DataFrame(dict(quorum_uid=QCR.quorum_uid, cr_uid=QCR.ctweet_uid.map(cr_of), via_ctweet_uid=QCR.ctweet_uid))
        QCR.to_csv(out / f'tweet_quorum_cr_map_{s}.csv', index=False)
        P = P[~P.quorum_uid.isin(set(QCR.quorum_uid)) & ~P.ctweet_uid.isin(cr_of)]
        P = P[['quorum_uid', 'ctweet_uid', 'direction', 'role', 'rule', 'ratio', 'length_ratio', 'date_diff']]
        P.to_csv(out / f'tweet_resource_map_{s}.csv', index=False)
        lab_src = (P.assign(rk=P.rule.map(RANK)).sort_values(['ctweet_uid', 'role', 'rk', 'ratio'],
                                                               ascending=[True, False, False, False])
                   .drop_duplicates('ctweet_uid').set_index('ctweet_uid').quorum_uid)
        Qi, Ci, Si, Ri = Q.set_index('uid'), C.set_index('uid'), S.set_index('uid'), R.set_index('uid')
        Qi = Qi[~Qi.index.duplicated()]
        rows, side = [], []
        for cu, qu in lab_src.items():
            q = Qi.loc[qu]
            row = {c: q[c] if c in Qi.columns else '' for c in ccols}
            if cu in Ci.index:
                cr, sr = Ci.loc[cu], Si.loc[cu]
                row.update(uid=cu, corpus=SWAP_CORPUS, document_type='Tweet', text=cr.text)
                sd = {k: sr[k] for k in SIDE_KEEP}; sd.update(ctweet_date=cr.date, match_rule=sr.match_rule)
            else:
                t = rev[cu]
                row.update(uid=cu, corpus=SWAP_CORPUS, document_type='Tweet', text=t.text)
                sd = dict(t.meta, kind=t.kind, match_rule='reverse_from_quorum')
            row['labels_from_uid'] = qu
            rows.append(row); side.append(dict(uid=cu, labels_from_uid=qu, **sd))
        RS = pd.DataFrame(rows, columns=ccols + ['labels_from_uid'])
        RS.to_csv(out / f'ctweets_{s}_resourced_wide.csv.gz', index=False, lineterminator='\n')
        pd.DataFrame(side).to_csv(out / f'ctweets_{s}_resourced_sidecar.csv.gz', index=False)
        # CR copies (full file only, with the CR row's labels)
        CC = C[C.uid.isin(cr_of)][ccols].copy()
        for c in labcols:
            if c in Ri.columns: CC[c] = [Ri.at[cr_of[u], c] for u in CC.uid]
        CC['labels_from_uid'] = CC.uid.map(cr_of)
        CC.to_csv(out / f'ctweets_{s}_cr_copies_wide.csv.gz', index=False, lineterminator='\n')
        # fragments: an exact pair wins; one per Quorum row; a longer archive tweet of a kept pair is coded, never a copy
        F = pd.DataFrame(frags, columns=['quorum_uid', 'ctweet_uid', 'direction', 'shorter', 'length_ratio', 'date_diff',
                                         'quorum_words', 'ctweet_words'])
        F = F.astype({'length_ratio': float, 'date_diff': int, 'quorum_words': int, 'ctweet_words': int})
        F = F[~F.quorum_uid.isin(set(P.quorum_uid) | set(QCR.quorum_uid)) & ~F.ctweet_uid.isin(cr_of)]
        F = F.sort_values(['quorum_uid', 'length_ratio', 'direction'], ascending=[True, False, True]).drop_duplicates('quorum_uid')
        longer = set(F.ctweet_uid[F.shorter == 'quorum'])
        F = F[~((F.shorter == 'ctweet') & (F.ctweet_uid.isin(longer) | F.ctweet_uid.isin(set(RS.uid))))]
        F = F[~((F.shorter == 'ctweet') & F.duplicated('ctweet_uid'))]
        F['action'] = F.shorter.map({'quorum': 'code_ctweet_drop_quorum', 'ctweet': 'keep_quorum_drop_ctweet'})
        F = F[['quorum_uid', 'ctweet_uid', 'direction', 'shorter', 'action', 'length_ratio', 'date_diff',
               'quorum_words', 'ctweet_words']]
        F.to_csv(out / f'tweet_fragment_map_{s}.csv', index=False)
        fc = F[F.shorter == 'ctweet']
        FC = C[C.uid.isin(set(fc.ctweet_uid))][ccols].copy()
        fq = dict(zip(fc.ctweet_uid, fc.quorum_uid))
        for c in labcols:
            if c in Qi.columns: FC[c] = [Qi.at[fq[u], c] for u in FC.uid]
        FC['labels_from_uid'] = FC.uid.map(fq)
        FC.to_csv(out / f'ctweets_{s}_fragment_copies_wide.csv.gz', index=False, lineterminator='\n')
        # new items: candidates no labelled row has, plus full tweets found in reverse whose Quorum copy is a fragment
        add, add_side = [], []
        for cu in sorted(longer - set(C.uid) - set(RS.uid)):
            t, i = revfrag[cu]
            q = Qi.loc[Q.uid.iat[i]]
            row = {c: ('' if (c.startswith(NR.LABEL_PREFIX) or c in NR.LABEL_EXTRA) else q[c] if c in Qi.columns else '')
                   for c in ccols}
            row.update(uid=cu, corpus=SWAP_CORPUS, document_type='Tweet', text=t.text, unit=Q.unit.iat[i], ic=Q.ic.iat[i],
                       dn=int(Q.dn.iat[i]))
            add.append(row); add_side.append(dict(uid=cu, kind=t.kind, match_rule='reverse_fragment_of_quorum', **t.meta))
        N = C[~C.uid.isin(set(RS.uid) | set(fc.ctweet_uid) | set(cr_of))]
        Sx = S
        if add:
            N = pd.concat([N, pd.DataFrame(add)], ignore_index=True)
            Sx = pd.concat([S, pd.DataFrame(add_side)], ignore_index=True)
        # the same tweet from another account of the member (office and campaign), +-1 day: code once
        cp = []
        nmap = {u: Tw(u, '', t, d) for u, t, d in zip(N.uid, N.text, N.dn)}
        for _, g in N.groupby(['unit', 'ic'], sort=False):
            if len(g) < 2: continue
            kept = []
            for u, dn in sorted(zip(g.uid, g.dn), key=lambda x: (x[1], x[0])):
                hit = None
                for ku, kdn in kept:
                    if abs(dn - kdn) > 1: continue
                    r = compare(nmap[ku].full, nmap[u])
                    if r and r[0] in ('exact', 'prefix', 'near'): hit = (ku, r, int(dn - kdn)); break
                if hit: cp.append(dict(copy_uid=u, primary_uid=hit[0], rule=hit[1][0], ratio=hit[1][1], date_diff=hit[2]))
                else: kept.append((u, dn))
        CP = pd.DataFrame(cp, columns=['copy_uid', 'primary_uid', 'rule', 'ratio', 'date_diff'])
        CP.to_csv(out / f'ctweets_{s}_new_copies.csv', index=False)
        N[N.uid.isin(set(CP.copy_uid))][ccols].to_csv(out / f'ctweets_{s}_new_copies_wide.csv.gz', index=False,
                                                       lineterminator='\n')
        N = N[~N.uid.isin(set(CP.copy_uid))][ccols]
        N.to_csv(out / f'ctweets_{s}_new_wide.csv.gz', index=False, lineterminator='\n')
        Sx[Sx.uid.isin(set(N.uid))].to_csv(out / f'ctweets_{s}_new_sidecar.csv.gz', index=False)
        # review sample (holds Quorum text: keep private)
        Ct = dict(zip(C.uid, C.text)); Ct.update({k: v.text for k, v in rev.items()})
        Ct.update({k: v[0].text for k, v in revfrag.items()})
        Qt = dict(zip(Q.uid, Q.text))
        rvp = P.assign(kind='accepted_' + P.rule)
        rv = pd.concat([rvp[rvp.rule == 'near'].nsmallest(30, 'ratio'),
                        rvp[rvp.rule == 'prefix'].nsmallest(20, 'length_ratio'),
                        rvp[rvp.rule == 'quote_prefix'].head(15),
                        F.nsmallest(20, 'length_ratio').assign(kind='fragment'),
                        pd.DataFrame(near).astype({'ratio': float}).nlargest(30, 'ratio').assign(kind='near_miss') if near else None],
                       ignore_index=True)
        rv['quorum_head'] = rv.quorum_uid.map(lambda u: str(Qt.get(u, ''))[:400])
        rv['ctweet_head'] = rv.ctweet_uid.map(lambda u: str(Ct.get(u, ''))[:400])
        rv.to_csv(out / f'tweet_resource_review_{s}.csv', index=False)
        inspan = Q[Q.in_span]
        res_q = set(P.quorum_uid)
        lg.update(reverse_pairs=int((P.direction == 'reverse').sum()), extra_copies=int((P.role == 'extra').sum()),
                  rules=dict(Counter(P.rule[P.role == 'primary'])),
                  quorum_resourced=len(res_q), quorum_resourced_share_in_span=round(len(res_q) / max(1, len(inspan)), 4),
                  quorum_copies_of_cr=len(QCR), resourced_rows=len(RS), cr_copies=len(CC),
                  ctweets_new_to_code=len(N), ctweets_new_copies=len(CP), fragments=dict(Counter(F.action)),
                  fragment_rows_added_to_new=len(add), near_misses=len(near),
                  quorum_retweets_in_span=int(inspan.text.str.match(r'RT @').sum()),
                  quorum_retweets_resourced=int(Q[Q.uid.isin(res_q)].text.str.match(r'RT @').sum()),
                  quorum_unmatched_in_span=len(inspan) - len(res_q) - len(set(QCR.quorum_uid)) - int((F.shorter == 'quorum').sum()),
                  quorum_in_span_by_year=dict(sorted(Counter(inspan.date.str[:4]).items())),
                  quorum_resourced_by_year=dict(sorted(Counter(Q.date[Q.uid.isin(res_q)].str[:4]).items())),
                  new_by_year=dict(sorted(Counter(N.date.str[:4]).items())))
        print(s, json.dumps(lg)[:3000], flush=True)
    json.dump(log, open(out / 'tweet_resource_log.json', 'w'), indent=1)


if __name__ == '__main__':
    main(*sys.argv[1:5])
