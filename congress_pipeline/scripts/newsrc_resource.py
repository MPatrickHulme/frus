"""Re-source Quorum press releases to Congress Press, and split the Congress Press candidates into items Quorum already
has (keep Quorum's labels) and new items (to code). Dec 9 2026; Michael: "use sources OTHER THAN QUORUM as much as
possible" and "to the extent we can find eg the same item from anotehr source, lets do so (but i assume its fine to
keep the classiifcations)".

Same item = same unit (crisis id, or war), same ICPSR, dates at most one day apart, and near-identical text: on the
normalized texts (lowercase, URLs dropped, every non-alphanumeric run -> one space), at least 90% of the shorter text's
word 5-grams appear in the longer one, and the shorter is at least 70% as long as the longer (so an excerpt does not
match a whole release). Quorum texts may lack the title line that cpress_build puts first; containment allows that.

  forward  every Congress Press candidate (cpress_build.py output) is compared with the Quorum press releases of its
           unit. Each candidate takes its best Quorum match. When several candidates (the same release at two URLs)
           match one Quorum row, the best is 'primary' and the others 'extra'.
  reverse  Quorum press releases left unmatched (Quorum's crisis selection is not always ours) are compared with the
           WHOLE Congress Press corpus for that member and date (+-1 day), so a Quorum item is re-sourced even when our
           filter did not pick the release.

Fragments (added Dec 9 after the first Mac run: 5,658 crisis / 1,059 war near misses were mostly Quorum rows holding a
truncated piece of the full release): containment >= .9 but length ratio < .7, same unit/ICPSR/+-1 day, shorter text at
least 10 words. Labels never move between texts of different length, so:
  Quorum shorter  the Congress Press release is the item: it is CODED from its full text (a forward candidate stays in
                  new; a release found only by the reverse pass is added to new with the Quorum row's crisis/member
                  fields); the Quorum fragment stays in the full file and becomes its duplicate in the analysis file
                  (reason quorum_fragment_of_open_source).
  CP shorter      the Quorum row stays the item; the Congress Press fragment is not coded (like a copy: it takes the
                  Quorum row's labels, full file only; reason open_source_fragment_of_quorum).
An exact (same-item) match always wins over a fragment match.

A re-sourced row is the Quorum row with its provenance swapped: it keeps the Quorum row's date, crisis fields, member
fields and every label column, and takes Congress Press's uid ({unit}:cpress-{sha1(url)[:12]}, as cpress_build),
corpus 'CongressPress', document_type 'Press release' and text; labels_from_uid = the Quorum uid. So the swap changes no
number computed from labels. The Quorum row stays in the full file; in the analysis file it becomes a duplicate of the
primary Congress Press row (reason same_item_open_source) and extra rows duplicates of the primary (same_item_copy).

Usage (Mac): python3 newsrc_resource.py FULL_DIR CPRESS_BUILD_DIR CPRESS_CORPUS_DIR OUTDIR
  FULL_DIR           final_20261209 (CSUMF_{crises,wars}_full.csv.gz)
  CPRESS_BUILD_DIR   cpress_build.py output (cpress_{crises,wars}_wide.csv.gz + _sidecar.csv.gz)
  CPRESS_CORPUS_DIR  the Congress Press download (YYYY.zip, YYYY-MM.jsonl), for the reverse pass
  env CSUMF_LOOKUPS (CSUMF release folder, for Voteview HSall), CSUMF_CRISES (CSUMF_Crises_v2.csv)
Writes OUTDIR/
  press_resource_map_{set}.csv           quorum_uid, cpress_uid, direction, role, containment, length_ratio, date_diff
  cpress_{set}_resourced_wide.csv.gz     re-sourced rows (CSUMF columns + labels_from_uid), labelled, ready to merge
  cpress_{set}_resourced_sidecar.csv.gz  url, title, domain, ..., cpress_date, labels_from_uid
  cpress_{set}_new_wide.csv.gz (+ _sidecar)  candidates with no Quorum copy: to code
  cpress_{set}_new_copies.csv (+ _wide)  the same release again at another URL (same unit, member, +-1 day, same-item
                                         rule): not coded; takes its primary's labels after coding (copy_uid -> primary_uid)
  press_fragment_map_{set}.csv           quorum_uid, cpress_uid, direction, shorter, action, containment, length_ratio,
                                         date_diff, quorum_words, cpress_words (one row per fragment pair kept)
  cpress_{set}_fragment_copies_wide.csv.gz  Congress Press fragments of a Quorum row, with that row's labels (+ labels_from_uid)
  press_resource_review_{set}.csv        matched pairs with the lowest scores and near misses, for a manual check
                                         (holds Quorum text: keep private)
  press_resource_log.json
"""
import hashlib, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cpress_build as CB
import war_topics as W

LABEL_PREFIX = ('ensemble_', 'human_', 'grok_', 'luna_', 'gemini_')
LABEL_EXTRA = ['OpenAI_Model', 'OpenAI_run_date', 'xAI_Model', 'xAI_run_date', 'Google_Model', 'Google_run_date']
SWAP = ['uid', 'corpus', 'document_type', 'text']   # what a re-sourced row takes from Congress Press
URL = re.compile(r'https?://\S+')
WAR_BY_NAME = {re.sub(r'\s*\(.*', '', v[0]).strip().lower(): k for k, v in W.WARS.items()}
MIN_C, MIN_LR = 0.9, 0.7
MIN_FRAG_WORDS = 10   # fragment rule: the shorter text must have at least this many words (skips bare contact lines)


def normtext(s):
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', URL.sub(' ', str(s).lower())).split())


def shingles(t, k=5):
    w = t.split()
    return {hash(' '.join(w[i:i + k])) for i in range(max(1, len(w) - k + 1))} if w else set()


def score(a, b, sa, sb):
    """-> (containment, length_ratio) for normalized texts a, b with shingle sets sa, sb."""
    if not a or not b: return 0.0, 0.0
    lr = min(len(a), len(b)) / max(len(a), len(b))
    c = len(sa & sb) / max(1, min(len(sa), len(sb)))
    return round(c, 4), round(lr, 4)


def ok(c, lr):
    return c >= MIN_C and lr >= MIN_LR


def frag(c, lr, na, nb):
    """same release, one text a truncated piece of the other (na, nb: normalized texts)"""
    return c >= MIN_C and lr < MIN_LR and min(len(na.split()), len(nb.split())) >= MIN_FRAG_WORDS


def norm_int(x):
    x = str(x).strip()
    try: return str(int(float(x))) if x else ''
    except ValueError: return x


def unit_of(s, crisis_id, crisis_name):
    """crises: the crisis id; wars: the war_topics key from the war's name ('Afghanistan War (2001-2016)' -> afghanistan)."""
    if s == 'crises': return norm_int(crisis_id)
    base = re.sub(r'\s*\(.*', '', str(crisis_name)).strip().lower()
    return WAR_BY_NAME.get(base, base)


def daynum(dates):
    return ((pd.to_datetime(pd.Series(dates).str[:10], errors='coerce') - pd.Timestamp('1970-01-01')).dt.days
            .fillna(-10 ** 6).astype(int).values)


def load_quorum_press(path, log):
    parts, types = [], Counter()
    for ch in pd.read_csv(path, dtype=str, keep_default_na=False, chunksize=100_000):
        q = ch[ch.corpus.str.startswith('Quorum')]   # crises 'Quorum', wars 'Quorum_war'
        types.update(q.document_type)
        parts.append(q[(q.document_type.str.lower() == 'press release') & (q.icpsr.str.strip() != '')])
    log['quorum_document_types'] = dict(types.most_common())
    return pd.concat(parts, ignore_index=True)


def main(full_dir, build_dir, corpus_dir, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    log = {}
    data = {}
    # 1. forward pass, per set
    for s in ('crises', 'wars'):
        lg = log.setdefault(s, {})
        Q = load_quorum_press(Path(full_dir) / f'CSUMF_{s}_full.csv.gz', lg)
        C = pd.read_csv(Path(build_dir) / f'cpress_{s}_wide.csv.gz', dtype=str, keep_default_na=False)
        S = pd.read_csv(Path(build_dir) / f'cpress_{s}_sidecar.csv.gz', dtype=str, keep_default_na=False)
        ccols = list(C.columns)
        labcols = [c for c in ccols if c.startswith(LABEL_PREFIX) or c in LABEL_EXTRA]
        for D in (Q, C):
            D['unit'] = [unit_of(s, c, n) for c, n in zip(D.crisis_id, D.crisis_name)]
            D['ic'] = D.icpsr.map(norm_int)
            D['dn'] = daynum(D.date)
        Q['nt'] = Q.text.map(normtext)
        qidx = defaultdict(list)
        for i, (u, ic) in enumerate(zip(Q.unit, Q.ic)): qidx[(u, ic)].append(i)
        qsh = {}
        pairs, near, frags = [], [], []
        for j, (u, ic, dn, text, cuid) in enumerate(zip(C.unit, C.ic, C.dn, C.text, C.uid)):
            cands = [i for i in qidx.get((u, ic), []) if abs(Q.dn.iat[i] - dn) <= 1]
            if not cands: continue
            nt = normtext(text); sh = shingles(nt)
            best, miss = None, None
            for i in cands:
                if i not in qsh: qsh[i] = shingles(Q.nt.iat[i])
                c, lr = score(nt, Q.nt.iat[i], sh, qsh[i])
                if ok(c, lr):
                    if best is None or (c, lr) > best[1:]: best = (i, c, lr)
                else:
                    if miss is None or c > miss[1]: miss = (i, c, lr)
                    if frag(c, lr, nt, Q.nt.iat[i]):
                        frags.append(dict(quorum_uid=Q.uid.iat[i], cpress_uid=cuid, direction='forward',
                                          shorter='quorum' if len(Q.nt.iat[i]) < len(nt) else 'cpress', containment=c,
                                          length_ratio=lr, date_diff=int(Q.dn.iat[i] - dn),
                                          quorum_words=len(Q.nt.iat[i].split()), cpress_words=len(nt.split())))
            if best:
                i, c, lr = best
                pairs.append(dict(quorum_uid=Q.uid.iat[i], cpress_uid=cuid, direction='forward', containment=c,
                                  length_ratio=lr, date_diff=int(Q.dn.iat[i] - dn)))
            elif miss and miss[1] >= 0.5:
                i, c, lr = miss
                near.append(dict(quorum_uid=Q.uid.iat[i], cpress_uid=cuid, containment=c, length_ratio=lr,
                                 date_diff=int(Q.dn.iat[i] - dn)))
        lg.update(quorum_press_rows=len(Q), cpress_candidates=len(C), forward_pairs=len(pairs),
                  forward_near_misses=len(near), forward_fragments=len(frags))
        data[s] = dict(Q=Q, C=C, S=S, ccols=ccols, labcols=labcols, pairs=pairs, near=near, frags=frags)
        print(s, 'forward', json.dumps(lg)[:800], flush=True)
        del qsh
    # 2. reverse pass: Quorum rows still unmatched -> Congress Press corpus, restricted to the member-days needed
    need = set()
    for s, d in data.items():
        used = {p['quorum_uid'] for p in d['pairs']}
        Q = d['Q']
        d['unmatched'] = [i for i, u in enumerate(Q.uid) if u not in used]
        for i in d['unmatched']:
            for k in (-1, 0, 1): need.add((Q.ic.iat[i], int(Q.dn.iat[i]) + k))
    L = CB.Lookups(); bio = CB.bioguide_map(L)
    CB.CPRESS = Path(corpus_dir)
    corpus, seen = defaultdict(list), set()
    n_rec = 0
    for rec in CB.records():
        n_rec += 1
        dd = (rec.get('date') or '')[:10]
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', dd): continue
        key, hid = CB.release_key(rec, dd)
        if key in seen: continue
        seen.add(key)
        ic = CB.icpsr_of(bio, CB.member_of(rec).get('bioguide_id') or '', dd)
        if not ic: continue
        dn = int((pd.Timestamp(dd) - pd.Timestamp('1970-01-01')).days)
        if (str(ic), dn) not in need: continue
        title, text = CB.release_text(rec)
        corpus[(str(ic), dn)].append(dict(hid=hid, url=rec.get('url') or '', title=title, text=text, nt=normtext(text),
                                          domain=rec.get('domain', ''), scraper=rec.get('scraper', ''),
                                          date_source=rec.get('date_source', ''), cpress_date=dd,
                                          bioguide_id=CB.member_of(rec).get('bioguide_id') or ''))
    log['corpus_records'] = n_rec
    log['corpus_member_days_needed'] = len(need)
    log['corpus_member_days_found'] = len(corpus)
    # 3. per set: reverse matches, then write
    for s, d in data.items():
        lg = log[s]
        Q, C, S, ccols, labcols, pairs, near = d['Q'], d['C'], d['S'], d['ccols'], d['labcols'], d['pairs'], d['near']
        frags = d['frags']
        rev, revfrag = {}, {}
        for i in d['unmatched']:
            ic, dn = Q.ic.iat[i], int(Q.dn.iat[i])
            sq = shingles(Q.nt.iat[i])
            best, miss, fbest = None, None, None
            for k in (-1, 0, 1):
                for rec in corpus.get((ic, dn + k), []):
                    c, lr = score(rec['nt'], Q.nt.iat[i], shingles(rec['nt']), sq)
                    if ok(c, lr):
                        if best is None or (c, lr) > best[1:3]: best = (rec, c, lr, k)
                    else:
                        if miss is None or c > miss[1]: miss = (rec, c, lr, k)
                        if (frag(c, lr, rec['nt'], Q.nt.iat[i]) and len(Q.nt.iat[i]) < len(rec['nt'])
                                and (fbest is None or (c, lr) > fbest[1:3])):
                            fbest = (rec, c, lr, k)
            if fbest and not best:
                rec, c, lr, k = fbest
                cuid = f"{Q.unit.iat[i]}:cpress-{rec['hid']}"
                revfrag.setdefault(cuid, (rec, i))
                frags.append(dict(quorum_uid=Q.uid.iat[i], cpress_uid=cuid, direction='reverse', shorter='quorum',
                                  containment=c, length_ratio=lr, date_diff=-k, quorum_words=len(Q.nt.iat[i].split()),
                                  cpress_words=len(rec['nt'].split())))
            if best:
                rec, c, lr, k = best
                cuid = f"{Q.unit.iat[i]}:cpress-{rec['hid']}"
                rev[cuid] = rev.get(cuid, rec)
                pairs.append(dict(quorum_uid=Q.uid.iat[i], cpress_uid=cuid, direction='reverse', containment=c,
                                  length_ratio=lr, date_diff=-k))
            elif miss and miss[1] >= 0.5:
                rec, c, lr, k = miss
                near.append(dict(quorum_uid=Q.uid.iat[i], cpress_uid=f"{Q.unit.iat[i]}:cpress-{rec['hid']}",
                                 containment=c, length_ratio=lr, date_diff=-k))
        P = pd.DataFrame(pairs, columns=['quorum_uid', 'cpress_uid', 'direction', 'containment', 'length_ratio', 'date_diff'])
        P = P.astype({'containment': float, 'length_ratio': float, 'date_diff': int})
        # one Congress Press row per Quorum row: several Quorum rows may share a release (Quorum duplicates: all of
        # them point to it); one release may match several Quorum rows -> it takes the labels of its best pair.
        # Forward candidates sharing a Quorum row: the best is primary, the others extra copies.
        P = P.sort_values(['quorum_uid', 'containment', 'length_ratio', 'cpress_uid'], ascending=[True, False, False, True])
        P['role'] = 'primary'
        P.loc[P.duplicated('quorum_uid', keep='first'), 'role'] = 'extra'
        P = P[['quorum_uid', 'cpress_uid', 'direction', 'role', 'containment', 'length_ratio', 'date_diff']]
        P.to_csv(out / f'press_resource_map_{s}.csv', index=False)
        lab_src = (P.sort_values(['cpress_uid', 'role', 'containment'], ascending=[True, False, False])
                   .drop_duplicates('cpress_uid').set_index('cpress_uid').quorum_uid)   # 'primary' > 'extra'
        Qi = Q.set_index('uid')
        Ci = C.set_index('uid')
        Si = S.set_index('uid')
        rows, side = [], []
        for cuid, quid in lab_src.items():
            q = Qi.loc[quid]
            row = {c: q[c] if c in Qi.columns else '' for c in ccols}
            if cuid in Ci.index:
                cr, sr = Ci.loc[cuid], Si.loc[cuid]
                row.update({k: cr[k] for k in SWAP if k != 'uid'}, uid=cuid)
                sd = dict(url=sr.url, title=sr.title, domain=sr.domain, scraper=sr.scraper, date_source=sr.date_source,
                          bioguide_id=sr.bioguide_id, match_rule=sr.match_rule, terms=sr.terms, cpress_date=cr.date)
            else:
                rec = rev[cuid]
                row.update(uid=cuid, corpus='CongressPress', document_type='Press release', text=rec['text'])
                sd = dict(url=rec['url'], title=rec['title'], domain=rec['domain'], scraper=rec['scraper'],
                          date_source=rec['date_source'], bioguide_id=rec['bioguide_id'],
                          match_rule='reverse_from_quorum', terms='', cpress_date=rec['cpress_date'])
            row['labels_from_uid'] = quid
            rows.append(row); side.append(dict(uid=cuid, labels_from_uid=quid, **sd))
        R = pd.DataFrame(rows, columns=ccols + ['labels_from_uid'])
        R.to_csv(out / f'cpress_{s}_resourced_wide.csv.gz', index=False, lineterminator='\n')
        pd.DataFrame(side).to_csv(out / f'cpress_{s}_resourced_sidecar.csv.gz', index=False)
        # fragments: an exact pair wins; one pair per Quorum row (best containment, then closest length); a Congress
        # Press uid that is the longer side of any kept pair is a release to code, never a fragment
        F = pd.DataFrame(frags, columns=['quorum_uid', 'cpress_uid', 'direction', 'shorter', 'containment',
                                         'length_ratio', 'date_diff', 'quorum_words', 'cpress_words'])
        F = F.astype({'containment': float, 'length_ratio': float, 'date_diff': int})
        F = F[~F.quorum_uid.isin(set(P.quorum_uid))]
        F = (F.sort_values(['quorum_uid', 'containment', 'length_ratio', 'direction'], ascending=[True, False, False, True])
             .drop_duplicates('quorum_uid'))
        longer = set(F.cpress_uid[F.shorter == 'quorum'])
        F = F[~((F.shorter == 'cpress') & (F.cpress_uid.isin(longer) | F.cpress_uid.isin(set(R.uid))))]
        F = (F.sort_values(['cpress_uid', 'shorter', 'containment'], ascending=[True, False, False])
             .pipe(lambda x: x[~((x.shorter == 'cpress') & x.duplicated('cpress_uid'))]))
        F['action'] = F.shorter.map({'quorum': 'code_cpress_drop_quorum', 'cpress': 'keep_quorum_drop_cpress'})
        F = F[['quorum_uid', 'cpress_uid', 'direction', 'shorter', 'action', 'containment', 'length_ratio', 'date_diff',
               'quorum_words', 'cpress_words']]
        F.to_csv(out / f'press_fragment_map_{s}.csv', index=False)
        # Congress Press fragments of a Quorum row: not coded; full file only, with the Quorum row's labels
        fc = F[F.shorter == 'cpress']
        FC = C[C.uid.isin(set(fc.cpress_uid))][ccols].copy()
        fq = dict(zip(fc.cpress_uid, fc.quorum_uid))
        for c in labcols:
            if c in Qi.columns: FC[c] = [Qi.at[fq[u], c] for u in FC.uid]
        FC['labels_from_uid'] = FC.uid.map(fq)
        FC.to_csv(out / f'cpress_{s}_fragment_copies_wide.csv.gz', index=False, lineterminator='\n')
        # releases found only by the reverse pass whose Quorum copy is a fragment: new items to code, with the Quorum
        # row's crisis/member fields (labels blank)
        add, add_side = [], []
        for cuid in sorted(set(F.cpress_uid[(F.shorter == 'quorum')]) - set(C.uid) - set(R.uid)):
            rec, i = revfrag[cuid]
            q = Qi.loc[Q.uid.iat[i]]
            row = {c: ('' if (c.startswith(LABEL_PREFIX) or c in LABEL_EXTRA) else q[c] if c in Qi.columns else '')
                   for c in ccols}
            row.update(uid=cuid, corpus='CongressPress', document_type='Press release', text=rec['text'])
            row.update(unit=Q.unit.iat[i], ic=Q.ic.iat[i], dn=int(Q.dn.iat[i]))
            add.append(row)
            add_side.append(dict(uid=cuid, url=rec['url'], title=rec['title'], domain=rec['domain'], scraper=rec['scraper'],
                                 date_source=rec['date_source'], bioguide_id=rec['bioguide_id'],
                                 match_rule='reverse_fragment_of_quorum', terms='', cpress_date=rec['cpress_date']))
        N = C[~C.uid.isin(set(R.uid) | set(fc.cpress_uid))]
        if add:
            N = pd.concat([N, pd.DataFrame(add)], ignore_index=True)
            S = pd.concat([S, pd.DataFrame(add_side)], ignore_index=True)
        # the same release at two URLs (http/https, old and new site paths, web.archive copies): code it once
        cp = []
        for _, g in N.groupby(['unit', 'ic'], sort=False):
            if len(g) < 2: continue
            g = g.sort_values(['dn', 'uid'])
            kept = []
            for u, dn, t in zip(g.uid, g.dn, g.text):
                nt = normtext(t); sh = shingles(nt)
                hit = None
                for ku, kdn, knt, ksh in kept:
                    if abs(dn - kdn) > 1: continue
                    c, lr = score(nt, knt, sh, ksh)
                    if ok(c, lr): hit = (ku, c, lr, int(dn - kdn)); break
                if hit: cp.append(dict(copy_uid=u, primary_uid=hit[0], containment=hit[1], length_ratio=hit[2], date_diff=hit[3]))
                else: kept.append((u, dn, nt, sh))
        CP = pd.DataFrame(cp, columns=['copy_uid', 'primary_uid', 'containment', 'length_ratio', 'date_diff'])
        CP.to_csv(out / f'cpress_{s}_new_copies.csv', index=False)
        N[N.uid.isin(set(CP.copy_uid))][ccols].to_csv(out / f'cpress_{s}_new_copies_wide.csv.gz', index=False,
                                                       lineterminator='\n')
        N = N[~N.uid.isin(set(CP.copy_uid))][ccols]
        N.to_csv(out / f'cpress_{s}_new_wide.csv.gz', index=False, lineterminator='\n')
        S[S.uid.isin(set(N.uid))].to_csv(out / f'cpress_{s}_new_sidecar.csv.gz', index=False)
        # review sample: lowest-scoring accepted pairs and best near misses, with text heads
        Ct = dict(zip(C.uid, C.text)); Ct.update({k: v['text'] for k, v in rev.items()})
        for k, v in rev.items(): Ct.setdefault(k, v['text'])
        Qt = dict(zip(Q.uid, Q.text))
        Ct.update({k: v[0]['text'] for k, v in revfrag.items()})
        NM = pd.DataFrame(near, columns=['quorum_uid', 'cpress_uid', 'containment', 'length_ratio', 'date_diff'])
        NM = NM.astype({'containment': float, 'length_ratio': float})
        NM = NM[~NM.quorum_uid.isin(set(F.quorum_uid))]
        rv = pd.concat([P.nsmallest(40, 'containment').assign(kind='accepted_lowest'),
                        F.nsmallest(30, 'containment').assign(kind='fragment_lowest'),
                        F.nsmallest(30, 'quorum_words').assign(kind='fragment_shortest'),
                        NM.nlargest(40, 'containment').assign(kind='near_miss')], ignore_index=True)
        rv['quorum_head'] = rv.quorum_uid.map(lambda u: str(Qt.get(u, ''))[:600])
        rv['cpress_head'] = rv.cpress_uid.map(lambda u: str(Ct.get(u, ''))[:600])
        rv.to_csv(out / f'press_resource_review_{s}.csv', index=False)
        resourced_q = set(P.quorum_uid)
        cbin = pd.cut(P.containment, [0.89, 0.95, 0.99, 1.0001], labels=['0.90-0.95', '0.95-0.99', '0.99-1']).value_counts()
        lg.update(reverse_pairs=int((P.direction == 'reverse').sum()), extra_copies=int((P.role == 'extra').sum()),
                  quorum_resourced=len(resourced_q), quorum_resourced_share=round(len(resourced_q) / max(1, len(Q)), 4),
                  resourced_rows=len(R), cpress_new_to_code=len(N), cpress_new_copies=len(CP), near_misses=len(near),
                  fragments=dict(Counter(F.action)), fragments_by_direction=dict(Counter(F.direction + ':' + F.shorter)),
                  fragment_rows_added_to_new=len(add), quorum_fragment_words_median=float(F.quorum_words[F.shorter == 'quorum'].median()) if len(F) else None,
                  near_misses_not_fragments=len(NM),
                  containment_bins={str(k): int(v) for k, v in cbin.items()},
                  date_diff=dict(Counter(P.date_diff.astype(int)).most_common()),
                  quorum_by_year=dict(sorted(Counter(Q.date.str[:4]).items())),
                  quorum_resourced_by_year=dict(sorted(Counter(Q.date[Q.uid.isin(resourced_q)].str[:4]).items())),
                  new_by_year=dict(sorted(Counter(N.date.str[:4]).items())))
        print(s, json.dumps(lg)[:2500], flush=True)
    json.dump(log, open(out / 'press_resource_log.json', 'w'), indent=1)


if __name__ == '__main__':
    main(*sys.argv[1:5])
