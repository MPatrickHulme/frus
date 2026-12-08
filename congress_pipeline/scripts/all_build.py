"""All-crises statement dataset for the full three-model run (2026-12-08): every source of the pilots, every crisis.

Reuses pilot_build.py source by source. The five pilot crisis groups keep their hand-checked configurations
(PILOTS: cmc, vn, gulf, dbp, leb); every other crisis gets one generated per crisis:
  president   by the crisis start date (PRES_TERMS)
  terms       FRUS mapping topic_regex (frus_all/replication/mapping/<cid>.json), else the CQ query term(s)
              (cq_all/queries.json), else the hearing_relevance topic
  FRUS        the mapping's core volumes that are in the repo's volumes/ folder (core = all of them: the mapping already
              picked the crisis chapters' volumes)
  CQ          the articles cq_all linked to the crisis (any almanac year the all-crises search used)
  bills       bills_all exports; reports = pq_reports crisis links
Hearings are read once for all crises from the rebuilt hearing file (HFILE / HSIDE).
Writes OUT/all_csumf.csv (102 columns, in-window), all_csumf_outside_window.csv, all_sidecar.csv,
all_corpus_<family>.csv (one row per coded unit), all_bills_not_coded.csv, all_build_log.json.

Usage: python3 all_build.py OUTDIR [SOURCES]     SOURCES = comma list of hearings,cq,frus,presidency,bills,reports,
       pilots (default all). env CIDS=comma list to restrict crises (testing).
"""
import csv, json, os, re, sys, time
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pilot_build as PB

PROJ = Path('/mnt/project-files')
MAPDIR = PROJ / 'frus_all/replication/mapping'
CQQ = PROJ / 'congress_pipeline/cq_all/queries.json'
PRES_TERMS = [('1869-03-04', 'Grant'), ('1877-03-04', 'Hayes'), ('1881-03-04', 'Garfield'), ('1881-09-19', 'Arthur'),
              ('1885-03-04', 'Cleveland'), ('1889-03-04', 'Harrison'), ('1893-03-04', 'Cleveland'), ('1897-03-04', 'McKinley'),
              ('1901-09-14', 'Roosevelt'), ('1909-03-04', 'Taft'), ('1913-03-04', 'Wilson'), ('1921-03-04', 'Harding'),
              ('1923-08-02', 'Coolidge'), ('1929-03-04', 'Hoover'), ('1933-03-04', 'Roosevelt'), ('1945-04-12', 'Truman'),
              ('1953-01-20', 'Eisenhower'), ('1961-01-20', 'Kennedy'), ('1963-11-22', 'Johnson'), ('1969-01-20', 'Nixon'),
              ('1974-08-09', 'Ford'), ('1977-01-20', 'Carter'), ('1981-01-20', 'Reagan'), ('1989-01-20', 'Bush'),
              ('1993-01-20', 'Clinton'), ('2001-01-20', 'Bush'), ('2009-01-20', 'Obama'), ('2017-01-20', 'Trump'),
              ('2021-01-20', 'Biden'), ('2025-01-20', 'Trump')]
PB.PRES_PARTY.update({'Grant': 'R', 'Hayes': 'R', 'Garfield': 'R', 'Arthur': 'R', 'Harrison': 'R'})


def president_at(date):
    p = ''
    for d, n in PRES_TERMS:
        if d <= date: p = n
    return p


def crisis_cfg(cid, cq_terms, topics):
    c = PB.L.crisis(cid)
    mp = MAPDIR / f'{cid}.json'
    m = json.load(open(mp)) if mp.exists() else {}
    terms = m.get('topic_regex') or cq_terms.get(cid) or topics.get(cid) or ''
    if not terms: return None
    vols = sorted({x['vol'] for x in m.get('core', []) if (PB.FRUS_VOLS / f"{x['vol']}.xml").exists()})
    return dict(cids=[cid], president=president_at(c['start_date']), tapes=False, local=[], cq_prefix=None, cq_terms=terms,
                frus_vols=vols, frus_core=set(vols), frus_terms=terms, pres_terms=terms, bills_all=True)


def run(fn, cfg):
    PB.CFG = cfg
    return fn()


def main(outdir, sources):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    t0 = time.time(); log = {}
    pilot_cids = {c for p in PB.PILOTS.values() for c in p['cids']}
    # crises: everything any source links, that the CSUMF crisis table knows
    known = set(PB.L.v2.crisno) if 'crisno' in PB.L.v2 else set()
    cq_links = pd.read_csv(PB.CQ / 'cq_crisis_docs.csv', dtype=str, keep_default_na=False)
    cq_q = {}
    for q in json.load(open(CQQ)):
        cq_q.setdefault(q['c'], []).append(re.escape(q['q']))
    cq_terms = {c: '|'.join(v) for c, v in cq_q.items()}
    import statements_hearings_parse as HP
    topics = {}
    rel = pd.read_csv(PROJ / 'congress_pipeline/hearings_all/hearing_relevance.csv', dtype=str, keep_default_na=False)
    for r in rel[rel.relevance.isin(['core', 'related'])].drop_duplicates('crisno').itertuples():
        rx = HP.topic_regex(r.topic, r.crisno)
        if rx is not None: topics[r.crisno] = rx.pattern
    cands = (set(cq_links.crisno) | {p.stem for p in MAPDIR.glob('*.json')} | set(cq_terms) | set(topics)
             | {p.stem for d in PB.APP_DIRS if d.exists() for p in d.glob('*.json')})
    cids = sorted(c for c in cands if (not known or c in known) and c not in pilot_cids)
    if os.environ.get('CIDS'): cids = [c for c in cids if c in os.environ['CIDS'].split(',')]
    ok = []
    for c in cids:
        try: PB.L.crisis(c); ok.append(c)
        except Exception: pass
    cids = ok
    cfgs = {c: crisis_cfg(c, cq_terms, topics) for c in cids}
    log['crises_nonpilot'] = len(cids); log['crises_no_terms'] = sorted(c for c, v in cfgs.items() if v is None)
    rows = []
    allc = dict(cids=cids, president='', tapes=False, local=[], bills_all=True)
    if 'hearings' in sources:
        r = run(PB.hearings, allc); log['hearings'] = len(r); rows += r; print('hearings', len(r), flush=True)
    if 'bills' in sources:
        r = run(PB.bills, allc); log['bills'] = len(r); rows += r; print('bills', len(r), flush=True)
    if 'reports' in sources:
        r = run(PB.reports, allc); log['reports'] = len(r); rows += r; print('reports', len(r), flush=True)
    for src, fn in (('cq', PB.cq), ('presidency', PB.presidency), ('frus', PB.frus)):
        if src not in sources: continue
        n = 0
        for c in cids:
            cfg = cfgs.get(c)
            if cfg is None: continue
            if src == 'cq':
                cfg = dict(cfg, cq_prefix=tuple(set(cq_links[cq_links.crisno == c].doc_id.str[:6])))
                if not cfg['cq_prefix']: continue
            if src == 'frus' and not cfg['frus_vols']: continue
            try:
                r = run(fn, cfg)
            except Exception as e:
                print('ERROR', src, c, repr(e)[:200], flush=True); log.setdefault('errors', []).append(f'{src}:{c}:{e!r}'[:300]); continue
            n += len(r); rows += r
        log[src] = n; print(src, n, f'{time.time() - t0:.0f}s', flush=True)
    if 'pilots' in sources:   # the five pilot groups with their own configurations (all sources)
        for name, cfg in PB.PILOTS.items():
            if os.environ.get('CIDS') and not set(cfg['cids']) & set(os.environ['CIDS'].split(',')): continue
            for nm, fn in [('hearings', PB.hearings), ('local_hearings', PB.local_hearings), ('tapes', PB.tapes), ('cq', PB.cq),
                           ('frus', PB.frus), ('presidency', PB.presidency), ('bills', PB.bills), ('reports', PB.reports)]:
                if nm not in sources and not (nm in ('local_hearings', 'tapes') and 'hearings' in sources): continue
                r = run(fn, cfg); rows += r; log[f'pilot_{name}_{nm}'] = len(r)
            print('pilot', name, f'{time.time() - t0:.0f}s', flush=True)
    write(out, rows, log)
    log['seconds'] = round(time.time() - t0)
    json.dump(log, open(out / 'all_build_log.json', 'w'), indent=1)
    print(json.dumps(log, indent=1)[:3000])


def write(out, allrows, log):
    COLS, KW = PB.COLS, PB.KW
    fm = open(out / 'all_csumf.csv', 'w', newline='', encoding='utf-8')
    fo = open(out / 'all_csumf_outside_window.csv', 'w', newline='', encoding='utf-8')
    wm, wo = csv.writer(fm, **KW), csv.writer(fo, **KW)
    wm.writerow(COLS); wo.writerow(COLS)
    side = open(out / 'all_sidecar.csv', 'w', newline='', encoding='utf-8')
    ws = csv.DictWriter(side, PB.SIDECOLS, extrasaction='ignore', **KW); ws.writeheader()
    corp, units, seen = {}, set(), set()
    n = dict(main=0, outside=0, unresolved_not_coded=0, duplicate_uid=0)
    for row, s in allrows:
        if row['uid'] in seen: n['duplicate_uid'] += 1; continue
        seen.add(row['uid'])
        inw = row['crisis_status'] in ('pre_crisis', 'during_crisis')
        (wm if inw else wo).writerow([row[k] for k in COLS]); n['main' if inw else 'outside'] += 1
        s = dict(s, uid=row['uid'], in_window=int(inw)); ws.writerow(s)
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
        corp.setdefault(s['family'], []).append(dict(
            speech_id=s.get('unit') or row['uid'], date=row['date'], chamber=row['chamber'], lastname=bn[0],
            firstname=bn[1].strip() if len(bn) > 1 else '', party=row['party'], state=row['state'], speakerid=row['icpsr'],
            crisis_id=row['crisis_id'], crisis_name=row['crisis_name'], start_date=row['start_date'], end_date=row['end_date'],
            document_type=row['document_type'], text=row['text'], prev_context=s.get('prev_context', ''), target=tgt,
            doc_title=s.get('doc_title', ''), lawmaker=row['lawmaker'], source=s['source']))
    for f in (fm, fo, side): f.close()
    if PB.SKIPPED: pd.DataFrame(PB.SKIPPED).drop_duplicates().to_csv(out / 'all_bills_not_coded.csv', index=False)
    for fam, rs in corp.items():
        pd.DataFrame(rs).to_csv(out / f'all_corpus_{fam}.csv', index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
        n[f'corpus_{fam}'] = len(rs)
    log['rows'] = n
    print(n, flush=True)


if __name__ == '__main__':
    src = sys.argv[2].split(',') if len(sys.argv) > 2 else ['hearings', 'cq', 'frus', 'presidency', 'bills', 'reports', 'pilots']
    main(sys.argv[1], src)
