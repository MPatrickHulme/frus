"""Whole-war statement files of the new media (2026-12-08), the counterpart of CSUMF's CR_wars_wide / Quorum_wars_wide.

Seven wars (war_topics.WARS: WWI, WWII, Korea, Vietnam, Gulf, Afghanistan, Iraq), every statement of the material we
already collected (step 1 of Michael's "do all", Dec 8 13:56 UTC) whose date falls in the war's window and that is about
the war under the crisis context rule Michael chose (Dec 8 13:58 UTC card): for hearings and executive sessions the
turn names the war, or is within 3,000 characters before / 1,500 after a mention in the same sitting, or the sitting
title names it, or the sitting mentions it densely (>= 1 per 4,000 characters) -- the same topic_ctx flags as the
crisis files, with war terms (war_topics.CTX). Other sources use their crisis-file rule with war terms. A sidecar flag
names_war = 1 marks statements that themselves match CSUMF's own war keywords (war_topics.STRICT), the CSUMF-style
subset; in_crisis_file = 1 marks statements that are also in a crisis file of the full run (same source unit).

Fields follow CR_wars_wide: uid = <war>:<statement id>; crisis_id blank; crisis_name e.g. "Vietnam War (1954-1975)";
era pre1945 / postwar; period = the statement's year; start/end_date = war window; crisis_status during_crisis;
combat_status pre/post by us_force_init; escalation fields blank. corpus = <source>_war (Hearings_war, CQ_war, FRUS_war,
Presidency_war, Bills_war, Reports_war).

Sources (all already collected; new searches are step 2):
  hearings   war_parse.py output (/home/user/sb/war/war_hfull_*.csv.gz): published hearings + executive sessions
             (hearings_all parts) and the 1969-84 unpublished transcripts, through build_statements_csumf.build_hearings
             (same cleaning, cut, 100-character minimum, unmatched Mr./Mrs. dropped, off-topic and outside-window rows to
             their own files) and dedupe_hearing_sessions (sittings printed twice)
  cq         CQ Almanac articles (cq_all/cq_docs.jsonl.gz) of the war's years whose title or text names the war
  frus       war volumes in the repo (FRUS_WAR): the war's own volumes are core (every document in the window), other
             volumes need a war term in the document
  presidency every document of every crisis harvest (deduplicated) dated in the window that names the war
  bills      every bill record of the crisis searches (bills_all + pilots) introduced in the window whose title or
             summary names the war
  reports    views sections of every linked committee report published in the window whose text names the war

Usage: python3 war_build.py OUTDIR [SOURCES] [WARS]   SOURCES = comma list (hearings,cq,frus,presidency,bills,reports;
       default all); WARS = comma list of war keys (default all). merge: python3 war_build.py merge OUTDIR DIR1 DIR2 ...
"""
import csv, glob, gzip, json, os, re, sys, time
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
for p in (HERE, HERE.parent, HERE.parents[0].parent): sys.path.insert(0, str(p))
csv.field_size_limit(10 ** 9)
import war_topics as W
import csumf_lookups as CL

_cf0 = CL.Lookups.crisis_fields


def _crisis_fields(self, cid, date):
    """War keys get CR_wars_wide fields; a date outside the war window is before_window / post_crisis."""
    if cid not in W.WARS: return _cf0(self, cid, date)
    d = W.war_fields(cid, date)
    a, b = W.WARS[cid][1], W.WARS[cid][2]
    if date < a: d['crisis_status'] = 'before_window'
    elif date > b: d['crisis_status'] = 'post_crisis'
    return d


CL.Lookups.crisis_fields = _crisis_fields
import build_statements_csumf as B
import pilot_build as PB
import all_build as AB
_win0 = PB.window
PB.window = lambda c: (W.WARS[c][1], W.WARS[c][2]) if c in W.WARS else _win0(c)

PROJ = Path('/mnt/project-files/congress_pipeline')
WARDIR = Path(os.environ.get('WARDIR', '/home/user/sb/war'))
CRISIS_MAIN = Path(os.environ.get('CRISIS_MAIN', '/home/user/sb/full24/all_csumf.csv'))
CORPUS = {'Hearings': 'Hearings_war', 'CQ': 'CQ_war', 'FRUS': 'FRUS_war', 'Presidency': 'Presidency_war',
          'Bills': 'Bills_war', 'Reports': 'Reports_war', 'Tapes': 'Tapes_war'}
VN = ['frus1952-54v13p1', 'frus1952-54v13p2', 'frus1955-57v01', 'frus1955-57v21', 'frus1955-57v22', 'frus1958-60v01',
      'frus1958-60v15', 'frus1958-60v16', 'frus1961-63v01', 'frus1961-63v02', 'frus1961-63v03', 'frus1961-63v04',
      'frus1961-63v23', 'frus1961-63v24', 'frus1964-68v01', 'frus1964-68v02', 'frus1964-68v03', 'frus1964-68v04',
      'frus1964-68v05', 'frus1964-68v06', 'frus1964-68v07', 'frus1964-68v27', 'frus1964-68v28', 'frus1969-76v06',
      'frus1969-76v07', 'frus1969-76v08', 'frus1969-76v09', 'frus1969-76v10', 'frus1969-76v20', 'frus1969-76v42']
KOREA = ['frus1950v07', 'frus1951v07p1', 'frus1951v07p2', 'frus1952-54v15p1', 'frus1952-54v15p2']


def frus_war_vols():
    """{war: (volumes, core volumes)}; only volumes present in the repo's volumes/ folder."""
    have = {p.stem for p in PB.FRUS_VOLS.glob('*.xml')}
    yr = lambda v, a, b: (m := re.match(r'frus(\d{4})(?:-(\d{2,4}))?', v)) and int(m.group(1)) <= b and \
        (int(m.group(1)) if not m.group(2) else int(m.group(1)[:2] + m.group(2)[-2:]) if len(m.group(2)) == 2 else int(m.group(2))) >= a
    wwi = sorted(v for v in have if yr(v, 1914, 1918) and not re.search(r'PubDipv0[678]', v))
    wwii = sorted(v for v in have if yr(v, 1935, 1945) and not re.search(r'PubDip|1945-50Intel|1914-20', v))
    out = {'wwi': (wwi, {v for v in wwi if re.search(r'Supp|1917-72PubDip$', v)}),
           'wwii': (wwii, {v for v in wwii if re.search(r'1941-43|frus1943$|CairoTehran|Quebec|Malta|Berlin', v)}),
           'korea': ([v for v in KOREA if v in have], {v for v in KOREA if v in have}),
           'vietnam': ([v for v in VN if v in have], {v for v in VN if v in have})}
    return out


# ------------------------------------------------------------------ hearings
def hearing_meta():
    meta = {}
    for f in ('hearing_meta.json', 'hearing_meta_pilots.json', 'hearing_meta_pre1945.json'):
        p = PROJ / 'hearings_all' / f
        if p.exists(): meta.update(json.load(open(p)))
    if os.environ.get('HEARING_META_EXTRA'):   # step-2 war-year hearings (war_step2_text.py hearing_meta_step2.json)
        meta.update(json.load(open(os.environ['HEARING_META_EXTRA'])))
    um = pd.read_csv(PROJ / 'hearings_all/unpublished/unpub_hearings.csv', dtype=str, keep_default_na=False)
    unpub = {r.hearing_id: dict(title=r.title, subtype='Hearings Unpublished') for r in um.itertuples()}
    return meta, unpub


def hearings(out, wars):
    pub = sorted(WARDIR.glob('war_hfull_part0*.csv.gz'))
    meta, unpub = hearing_meta()
    pub_ids, links = set(), set()
    for p in pub:
        for ch in pd.read_csv(p, dtype=str, keep_default_na=False, usecols=['hearing_id', 'topic_ctx'], chunksize=200000):
            pub_ids |= set(ch.hearing_id)
            for h, t in zip(ch.hearing_id, ch.topic_ctx):
                for x in t.split(';'):
                    if ':' in x and x.split(':', 1)[0] in wars: links.add((h, x.split(':', 1)[0]))
    # unpublished transcripts that are not also in the published parts
    U = pd.read_csv(WARDIR / 'war_hfull_unpub.csv.gz', dtype=str, keep_default_na=False)
    n_unpub_dup = int(U.hearing_id.isin(pub_ids).sum())
    U = U[~U.hearing_id.isin(pub_ids)]
    uf = out / 'war_hfull_unpub_only.csv.gz'; U.to_csv(uf, index=False)
    for h, t in zip(U.hearing_id, U.topic_ctx):
        for x in t.split(';'):
            if ':' in x and x.split(':', 1)[0] in wars: links.add((h, x.split(':', 1)[0]))
    unpub_ids = set(U.hearing_id)
    rel = []
    for h, w in sorted(links):
        m = unpub.get(h) if h in unpub_ids else meta.get(h, {})
        rel.append(dict(hearing_id=h, crisno=w, relevance='war', subtype=(m or {}).get('subtype', 'Hearings Published'),
                        title=(m or {}).get('title', '')))
    rel = pd.DataFrame(rel)
    rel.to_csv(out / 'war_hearing_links.csv', index=False)
    B.build_hearings(out, [*pub, uf], rel=rel, prefix='war_hearings', source='hearings_all')
    import dedupe_hearing_sessions as D
    D.main(out / 'war_hearings_csumf.csv', out / 'war_hearings_sidecar.csv.gz')
    side = {}
    with gzip.open(out / 'war_hearings_sidecar.csv.gz', 'rt') as f:
        for r in csv.DictReader(f): side[r['uid']] = r
    rows = []
    for ch in pd.read_csv(out / 'war_hearings_csumf.csv', dtype=str, keep_default_na=False, chunksize=50000):
        for r in ch.to_dict('records'):
            s = side.get(r['uid'], {})
            rows.append((r, dict(source='hearings_unpublished' if s.get('hearing_id') in unpub_ids else 'hearings', family='first',
                                 doc_id=s.get('hearing_id', ''), doc_title=PB.htitle(s), prev_context=s.get('prev_text', ''),
                                 prev_label=s.get('prev_label', ''), target='', url='', match=s.get('match_method', ''),
                                 topic_context=s.get('topic_context', ''))))
    return rows, dict(hearing_links=len(rel), unpub_also_published_turns=n_unpub_dup)


# ------------------------------------------------------------------ CQ
def cq(wars):
    docs = [json.loads(l) for l in gzip.open(PB.CQ / 'cq_docs.jsonl.gz', 'rt')]
    rows = []
    for w in wars:
        a, b = int(W.WARS[w][1][:4]), int(W.WARS[w][2][:4])
        pick = [d['id'] for d in docs if d['id'].startswith('cqal') and a <= PB.cq_year(d['id']) <= b
                and (W.CTX[w].search(d['title']) or W.CTX[w].search(d['text']))]
        if not pick: continue
        PB.CFG = dict(cids=[w], cq_links=pd.DataFrame(dict(crisno=w, doc_id=pick)), cq_terms=W.CTX_SRC[w])
        r = PB.cq(); rows += r; print('cq', w, len(pick), 'articles', len(r), 'rows', flush=True)
    return rows


# ------------------------------------------------------------------ FRUS
def frus(wars):
    V = frus_war_vols(); rows = []
    for w in wars:
        if w not in V or not V[w][0]: continue
        vols, core = V[w]
        PB.CFG = dict(cids=[w], frus_vols=vols, frus_core=core, frus_terms=W.CTX_SRC[w], president='')
        t0 = time.time(); r = PB.frus(); rows += r
        print('frus', w, len(vols), 'volumes', len(r), 'rows', f'{time.time() - t0:.0f}s', flush=True)
    return rows


# ------------------------------------------------------------------ presidency
def presidency(wars):
    pool = {}
    for d in PB.APP_DIRS:
        for f in sorted(d.glob('*.json')):
            try: docs = json.load(open(f))['docs']
            except Exception: continue
            for x in docs:
                if x.get('node') and not x.get('error') and x.get('iso_date'): pool.setdefault(x['node'], x)
    rows = []
    for w in wars:
        a, b = W.WARS[w][1], W.WARS[w][2]
        docs = [x for x in pool.values() if a <= x['iso_date'][:10] <= b]
        PB.CFG = dict(cids=[w], pres_docs=docs, pres_terms=W.CTX_SRC[w], president='')
        r = PB.presidency()
        for row, s in r:   # the war spans presidents: the one in office on the statement's date
            p = AB.president_at(row['date']); row['speaker_id'] = f'president:{p}'
            row['party'] = PB.pres_party(row['lawmaker'], p)
        rows += r; print('presidency', w, len(docs), 'docs in window', len(r), 'rows', flush=True)
    return rows


# ------------------------------------------------------------------ bills
def bills(wars):
    Bd = PROJ / 'bills_all'
    recs = {}
    for k, v in json.load(gzip.open(Bd / 'pq_bills_all.json.gz'))['recs'].items():
        for r in v: recs.setdefault(r['uri'], r)
    P = json.load(open(PB.PQP / 'pq_pilots_bills_reports_search.json'))['recs']
    for k, v in P.items():
        if k.startswith('bill|'):
            for r in v: recs.setdefault(r['uri'], r)
    cos = pd.read_csv(Bd / 'pq_bill_cosponsors.csv', dtype=str, keep_default_na=False).drop_duplicates(['pq_uri', 'cosponsor_bioguide'])
    H = {u: {'c': [[b, n] for b, n in zip(g.cosponsor_bioguide, g.cosponsor)]} for u, g in cos.groupby('pq_uri')}
    for u, h in json.load(open(PB.PQP / 'pq_pilots_cosponsors.json'))['b'].items(): H.setdefault(u, h)
    TT = {}
    t = pd.read_csv(Bd / 'bill_text/bill_text_pre1993.csv.gz', dtype=str, keep_default_na=False)
    for r in t[t.err == ''].itertuples():
        TT.setdefault(r.pq_uri, {'versions': []})['versions'].append(dict(text=r.text, pubDate=r.pub_date, title=r.version))
    for u, x in json.load(open(PB.PQP / 'pq_pilots_billtext.json'))['t'].items(): TT.setdefault(u, x)
    rows = []
    for w in wars:
        a, b = W.WARS[w][1], W.WARS[w][2]
        pick = [r for r in recs.values() if a <= (r.get('pub') or '')[:10] <= b
                and W.CTX[w].search(f"{r.get('title') or ''} {r.get('summary') or ''}")]
        PB.CFG = dict(cids=[w], bills_inputs=({'recs': {f'bill|{w}|pooled': pick}}, H, TT))
        r = PB.bills(); rows += r; print('bills', w, len(pick), 'bills', len(r), 'rows', flush=True)
    return rows


# ------------------------------------------------------------------ report views
def reports(wars):
    R = PB.DATA / 'pq_reports'
    lk = pd.read_csv(R / 'pq_report_crisis_links.csv', dtype=str, keep_default_na=False).drop_duplicates('uri')
    vw = pd.read_csv(R / 'report_views.csv', dtype=str, keep_default_na=False)
    rows = []
    for w in wars:
        a, b = W.WARS[w][1], W.WARS[w][2]
        ok = set(vw[(vw.pub >= a) & (vw.pub <= b + 'z') & vw.text.str.contains(W.CTX[w])].uri)
        L = lk[lk.uri.isin(ok)].assign(crisno=w)
        PB.CFG = dict(cids=[w], report_links=L)
        r = PB.reports(); rows += r; print('reports', w, len(L), 'reports', len(r), 'rows', flush=True)
    return rows


# ------------------------------------------------------------------ write
EXTRA = ['war', 'names_war', 'in_crisis_file', 'topic_context']


def crisis_units():
    if not CRISIS_MAIN.exists(): return set()
    u = pd.read_csv(CRISIS_MAIN, dtype=str, keep_default_na=False, usecols=['uid']).uid
    return set(u.str.split(':', n=1).str[1])


def write(out, allrows, log, prefix='war'):
    COLS, KW = PB.COLS, PB.KW
    inc = crisis_units()
    fm = open(out / f'{prefix}_csumf.csv', 'w', newline='', encoding='utf-8')
    fo = open(out / f'{prefix}_csumf_outside_window.csv', 'w', newline='', encoding='utf-8')
    wm, wo = csv.writer(fm, **KW), csv.writer(fo, **KW)
    wm.writerow(COLS); wo.writerow(COLS)
    side = open(out / f'{prefix}_sidecar.csv', 'w', newline='', encoding='utf-8')
    ws = csv.DictWriter(side, PB.SIDECOLS + EXTRA, extrasaction='ignore', **KW); ws.writeheader()
    corp, units, seen = {}, set(), set()
    n = dict(main=0, outside=0, unresolved_not_coded=0, duplicate_uid=0)
    for row, s in allrows:
        if row['uid'] in seen: n['duplicate_uid'] += 1; continue
        seen.add(row['uid'])
        war = row['uid'].split(':', 1)[0]; sid = row['uid'].split(':', 1)[1]
        row['crisis_id'] = ''; row['corpus'] = CORPUS.get(row['corpus'], row['corpus'])
        inw = row['crisis_status'] == 'during_crisis'
        (wm if inw else wo).writerow([row[k] for k in COLS]); n['main' if inw else 'outside'] += 1
        s = dict(s, uid=row['uid'], in_window=int(inw), war=war, names_war=int(bool(W.STRICT[war].search(row['text']))),
                 in_crisis_file=int(sid in inc))
        ws.writerow(s)
        if not inw: continue
        if str(row.get('speaker_id', '')).startswith('hearing_label:'):
            n['unresolved_not_coded'] += 1; continue
        if s.get('unit'):
            if s['unit'] in units: continue
            units.add(s['unit'])
        bn = (row.get('bioname') or '').split(',')
        tgt = s.get('target', '')
        if s['family'] == 'third':
            tgt = f"{'Sen.' if row['chamber'] == 'S' else 'Rep.'} {PB.name_of_row(row)}"
        corp.setdefault((war, s['family']), []).append(dict(
            speech_id=s.get('unit') or row['uid'], date=row['date'], chamber=row['chamber'], lastname=bn[0],
            firstname=bn[1].strip() if len(bn) > 1 else '', party=row['party'], state=row['state'], speakerid=row['icpsr'],
            crisis_id=war, crisis_name=row['crisis_name'], start_date=row['start_date'], end_date=row['end_date'],
            document_type=row['document_type'], text=row['text'], prev_context=s.get('prev_context', ''), target=tgt,
            doc_title=s.get('doc_title', ''), lawmaker=row['lawmaker'], source=s['source'], names_war=s['names_war'],
            in_crisis_file=s['in_crisis_file']))
    for f in (fm, fo, side): f.close()
    cnt = {}
    for (war, fam), rs in corp.items():
        pd.DataFrame(rs).to_csv(out / f'{prefix}_corpus_{war}_{fam}.csv', index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
        d = pd.DataFrame(rs)
        cnt[f'{war}_{fam}'] = dict(units=len(rs), names_war=int(d.names_war.sum()), in_crisis_file=int(d.in_crisis_file.sum()),
                                   chars=int(d.text.str.len().sum()))
    n['corpus'] = cnt
    log['rows'] = n
    print(json.dumps(n, indent=1), flush=True)


def main(outdir, sources, wars):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    t0 = time.time(); log = dict(sources=sources, wars=wars); rows = []
    if 'hearings' in sources:
        r, lg = hearings(out, wars); rows += r; log.update(lg); log['hearings'] = len(r); print('hearings', len(r), flush=True)
    for name, fn in (('cq', cq), ('frus', frus), ('presidency', presidency), ('bills', bills), ('reports', reports)):
        if name not in sources: continue
        try: r = fn(wars)
        except Exception as e:
            import traceback; traceback.print_exc(); log.setdefault('errors', []).append(f'{name}: {e!r}'[:300]); continue
        rows += r; log[name] = len(r)
    if PB.SKIPPED: pd.DataFrame(PB.SKIPPED).drop_duplicates().to_csv(out / 'war_bills_not_coded.csv', index=False)
    with open(out / 'war_rows.jsonl', 'w') as f:   # for merge
        for row, s in rows: f.write(json.dumps([row, s]) + '\n')
    write(out, rows, log)
    log['seconds'] = round(time.time() - t0)
    json.dump(log, open(out / 'war_build_log.json', 'w'), indent=1, default=str)


def merge(outdir, dirs):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    rows, log = [], dict(parts=[str(d) for d in dirs])
    for d in dirs:
        with open(Path(d) / 'war_rows.jsonl') as f:
            for l in f: rows.append(tuple(json.loads(l)))
        lg = json.load(open(Path(d) / 'war_build_log.json'))
        log[Path(d).name] = {k: v for k, v in lg.items() if k != 'rows'}
    write(out, rows, log)
    json.dump(log, open(out / 'war_build_log.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    if sys.argv[1] == 'merge':
        merge(sys.argv[2], sys.argv[3:])
    else:
        src = sys.argv[2].split(',') if len(sys.argv) > 2 and sys.argv[2] else ['hearings', 'cq', 'frus', 'presidency', 'bills', 'reports']
        wars = sys.argv[3].split(',') if len(sys.argv) > 3 else list(W.WARS)
        main(sys.argv[1], src, wars)
