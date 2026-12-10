"""PSUMF UCSB gap units (Dec 10 2026): presidential public statements in the American Presidency Project harvest that
the Dec 8 all-crises build left out.

Why they were missing: all_build.py kept a harvested document only if its excerpt matched the crisis's FRUS topic regex
or, failing that, the CQ query phrase (e.g. 'Panama\\ invasion'); crises with neither were skipped. So most post-1980s
crises lost almost every document. The harvest itself was searched with the CSUMF Terms of each crisis
(presidency_project/replication/scripts/make_terms.py: CSUMF_Crises_v2 'Terms' stems as trailing wildcards; hand lists
only for the 72 crises with no CSUMF Terms). This script keeps the harvest's own terms (Michael, Dec 10: use the
CSUMF search terms).

Rules (same as pilot_build.presidency() unless noted):
  * every document of presidency_project/replication{,/full_run}/raw_harvest/<crisno>.json (first dir wins, as
    APP_DIRS), skipping failed fetches and undated documents;
  * crisis regex = the harvest terms: Word* -> \\bWord\\w*, "a phrase" / exact -> \\bterm\\b, case-insensitive (the APP
    search is case-insensitive); the excerpt must match it;
  * text = pilot_build.focus(excerpt, regex) (crisis paragraphs + one either side, "[...]" between, <= 6,000 chars);
    rows under 100 characters dropped;
  * window = the masters' rule (pre_crisis = 90 days before start, during = start..end; crisis fields as
    csumf_lookups.crisis_fields from crisis_lut.csv + CSUMF_Crises_v2.csv); the harvest only searched from 60 days
    before start, so in practice start-60d..end, as the existing UCSB rows;
  * only the sitting president (psumf_build.py P1 rule: surname of the APP 'person' = president in office that day);
    other speakers are listed in gap_excluded_not_sitting.csv;
  * uid <crisno>:app-<node>; rows whose uid is already in Presidents_public_crises_wide are skipped (no relabelling).

Usage: python3 psumf_ucsb_gap_build.py OUTDIR
Env:   CRISIS_LUT (default /mnt/user-data/uploads/CSUMF_WARS_RELEASE/_claude_exports/statements_build/crisis_lut.csv)
       CRISES_V2  (default /mnt/project-files/csumf/CSUMF_Crises_v2.csv)
       PRES_PUBLIC (default .../statements_csumf/masters/Presidents_public_crises_wide.csv.gz)
       ONLY_MISSING=1 to build only crises with no existing UCSB row (default 0: every crisis)
Outputs: gap_csumf.csv.gz (102 cols, labels empty), gap_corpus_pres.csv (Mac kit corpus), gap_sidecar.csv.gz,
         gap_excluded_not_sitting.csv, gap_outside_window_count in gap_build_log.json."""
import csv, datetime as dt, gzip, html, io, json, os, re, sys
from pathlib import Path
import pandas as pd
csv.field_size_limit(10 ** 9)

HERE = Path(__file__).resolve().parent
PROJ = Path('/mnt/project-files')
APP_DIRS = [PROJ / 'presidency_project/replication/raw_harvest', PROJ / 'presidency_project/replication/full_run/raw_harvest']
LUT = Path(os.environ.get('CRISIS_LUT', '/mnt/user-data/uploads/CSUMF_WARS_RELEASE/_claude_exports/statements_build/crisis_lut.csv'))
V2 = Path(os.environ.get('CRISES_V2', str(PROJ / 'csumf/CSUMF_Crises_v2.csv')))
PUB = Path(os.environ.get('PRES_PUBLIC', str(PROJ / 'congress_pipeline/statements_csumf/masters/Presidents_public_crises_wide.csv.gz')))
ONLY_MISSING = os.environ.get('ONLY_MISSING', '0') == '1'
KW = dict(quoting=csv.QUOTE_ALL, doublequote=True, lineterminator='\n')
DOC = 'Presidential public statement'
CRISIS_COLS = ['crisis_name', 'era', 'period', 'start_date', 'end_date', 'us_force_init', 'us_escalation',
               'escalation_label', 'us_deaths', 'continuing_war']
# all_build.py PRES_TERMS / pilot_build.PRES_PARTY (speaker_id 'president:<name at crisis start>', party of the speaker)
PRES_TERMS = [('1869-03-04', 'Grant'), ('1877-03-04', 'Hayes'), ('1881-03-04', 'Garfield'), ('1881-09-19', 'Arthur'),
              ('1885-03-04', 'Cleveland'), ('1889-03-04', 'Harrison'), ('1893-03-04', 'Cleveland'), ('1897-03-04', 'McKinley'),
              ('1901-09-14', 'Roosevelt'), ('1909-03-04', 'Taft'), ('1913-03-04', 'Wilson'), ('1921-03-04', 'Harding'),
              ('1923-08-02', 'Coolidge'), ('1929-03-04', 'Hoover'), ('1933-03-04', 'Roosevelt'), ('1945-04-12', 'Truman'),
              ('1953-01-20', 'Eisenhower'), ('1961-01-20', 'Kennedy'), ('1963-11-22', 'Johnson'), ('1969-01-20', 'Nixon'),
              ('1974-08-09', 'Ford'), ('1977-01-20', 'Carter'), ('1981-01-20', 'Reagan'), ('1989-01-20', 'Bush'),
              ('1993-01-20', 'Clinton'), ('2001-01-20', 'Bush'), ('2009-01-20', 'Obama'), ('2017-01-20', 'Trump'),
              ('2021-01-20', 'Biden'), ('2025-01-20', 'Trump')]
PRES_PARTY = {'Roosevelt': 'D', 'Truman': 'D', 'Eisenhower': 'R', 'Kennedy': 'D', 'Johnson': 'D', 'Nixon': 'R', 'Ford': 'R',
              'Carter': 'D', 'Reagan': 'R', 'Bush': 'R', 'Clinton': 'D', 'Obama': 'D', 'Trump': 'R', 'Biden': 'D',
              'Hoover': 'R', 'Coolidge': 'R', 'Harding': 'R', 'Wilson': 'D', 'Taft': 'R', 'McKinley': 'R', 'Cleveland': 'D',
              'Grant': 'R', 'Hayes': 'R', 'Garfield': 'R', 'Arthur': 'R', 'Harrison': 'R'}
PRES_MAX = 6000


def norm(t):
    return re.sub(r'\s+', ' ', html.unescape(str(t))).strip()


def focus(excerpt, rx, maxc=PRES_MAX):   # verbatim pilot_build.focus
    if len(norm(excerpt)) <= maxc: return norm(excerpt)
    paras = [p for p in str(excerpt).split('\n') if p.strip() and p.strip() != '[...]']
    hit = [i for i, p in enumerate(paras) if rx.search(p)]
    for win in ((-1, 0, 1), (0, 1), (0,)):
        keep = sorted({i + d for i in hit for d in win if 0 <= i + d < len(paras)})
        out, last = [], -2
        for j in keep:
            if j != last + 1 and out: out.append('[...]')
            out.append(norm(paras[j])); last = j
        txt = ' '.join(out)
        if len(txt) <= maxc: break
    return txt


def pres_party(person, fallback=''):
    for k, v in PRES_PARTY.items():
        if re.search(r"\b" + k + r"\b", person or ''): return v
    return PRES_PARTY.get(fallback, '')


def president_at(date):
    p = ''
    for d, n in PRES_TERMS:
        if d <= date: p = n
    return p


def term_regex(terms):
    parts = []
    for t in terms:
        t = t.strip().strip('"').strip()
        if not t: continue
        if t.endswith('*'): parts.append(r'\b' + re.escape(t[:-1]) + r'\w*')
        else: parts.append(r'\b' + re.escape(t) + r'\b')
    return re.compile('|'.join(parts), re.I) if parts else None


class Crises:   # csumf_lookups.Lookups.crisis / crisis_fields, without the member tables
    def __init__(self):
        self.lut = pd.read_csv(LUT, dtype=str, keep_default_na=False)
        self.v2 = pd.read_csv(V2, dtype=str, keep_default_na=False)
        self.cache = {}

    def crisis(self, cid):
        cid = str(cid)
        if cid in self.cache: return self.cache[cid]
        rows = self.lut[self.lut.crisis_id == cid]
        if len(rows):
            r0 = rows.iloc[0].to_dict()
            d = {k: r0[k] for k in CRISIS_COLS}
            cr = rows[rows.corpus == 'CR']; q = rows[rows.corpus == 'Quorum']
            d['era'] = cr.era.iloc[0] if len(cr) else ''
            d['_periods'] = tuple(sorted(set(q.period))) if len(q) else ()
        else:
            v = self.v2[self.v2.crisno == cid]
            if not len(v): self.cache[cid] = None; return None
            v0 = v.iloc[0]
            d = dict(crisis_name=v0.crisname, era=v0.era if v0.corpus == 'CR' else '', period='', start_date=v0.start_date,
                     end_date=v0.end_date, us_force_init=v0.US_force_init, us_escalation=v0.US_high_act,
                     escalation_label=v0.escalation_label, us_deaths='', continuing_war=v0.continuing_war,
                     _periods=tuple(sorted(set(v[v.corpus == 'Quorum'].period))))
        self.cache[cid] = d
        return d

    def fields(self, cid, date):
        c = self.crisis(cid)
        if c is None: return None
        d = {k: c[k] for k in CRISIS_COLS}
        ps = c['_periods']
        if ps:
            if len(ps) == 1: d['period'] = ps[0]
            else: d['period'] = 'pre_2000' if date < '2000-01-01' else ('post_2022' if date >= '2022-04-01' else '2000_2022')
        else: d['period'] = ''
        s = dt.date.fromisoformat(c['start_date']); e = dt.date.fromisoformat(c['end_date']); x = dt.date.fromisoformat(date)
        if s - dt.timedelta(days=90) <= x < s: d['crisis_status'] = 'pre_crisis'
        elif s <= x <= e: d['crisis_status'] = 'during_crisis'
        elif x < s: d['crisis_status'] = 'before_window'
        else: d['crisis_status'] = 'post_crisis'
        fi = c['us_force_init']
        d['combat_status'] = 'post_combat' if fi and date >= fi else 'pre_combat'
        return d


def main(outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    pub = pd.read_csv(PUB, dtype=str, keep_default_na=False)
    COLS = list(pub.columns)
    assert len(COLS) == 102, len(COLS)
    have = set(pub.uid); have_c = set(pub.crisis_id)
    C = Crises()
    # self-check: the crisis fields reproduce the existing UCSB rows
    chk = pub.sample(min(2000, len(pub)), random_state=1)
    bad = 0
    for r in chk.itertuples():
        f = C.fields(r.crisis_id, r.date)
        if f is None or any(str(getattr(r, k)) != str(f[k]) for k in CRISIS_COLS + ['crisis_status', 'combat_status']): bad += 1
    print('crisis-field self-check mismatches', bad, 'of', len(chk))
    P = pd.read_csv(HERE / 'psumf_presidents.csv', dtype=str)
    P['s'] = P.term_start; P['e'] = P.term_end
    P['sur'] = P.bioname.str.split(',').str[0].str.lower()

    def sitting(person, date):
        s = re.sub(r'\(.*?\)|, Jr\.|^President ', '', person or '').strip().split()
        s = s[-1].lower() if s else ''
        c = P[(P.s <= date) & (P.e >= date)]
        return bool(len(c[c.sur == s])), (c.display_name.iloc[0] if len(c) else '')

    files = {}
    for d in reversed(APP_DIRS):
        for f in d.glob('*.json'): files[f.stem] = f
    log = dict(harvest_files=len(files), crisis_field_selfcheck_mismatch=bad, skipped_existing=0, no_term_match=0, short=0,
               outside_window=0, not_sitting=0, failed_or_undated=0, unknown_crisis=0, kept=0, by_crisis={})
    rows, side, corp, excl = [], [], [], []
    for cid in sorted(files, key=lambda x: int(x)):
        if ONLY_MISSING and cid in have_c: continue
        H = json.load(open(files[cid]))
        rx = term_regex(H.get('terms') or [])
        if rx is None: log.setdefault('no_terms', []).append(cid); continue
        if C.crisis(cid) is None: log['unknown_crisis'] += 1; continue
        pres_name = president_at(C.crisis(cid)['start_date'])
        k = 0
        for x in H['docs']:
            if x.get('error') or not x.get('iso_date'): log['failed_or_undated'] += 1; continue
            uid = f"{cid}:app-{x['node']}"
            if uid in have: log['skipped_existing'] += 1; continue
            date = x['iso_date'][:10]
            if not rx.search(x.get('excerpt') or ''): log['no_term_match'] += 1; continue
            text = focus(x['excerpt'], rx)
            if len(text) < 100: log['short'] += 1; continue
            f = C.fields(cid, date)
            if f['crisis_status'] not in ('pre_crisis', 'during_crisis'): log['outside_window'] += 1; continue
            ok, sp = sitting(x.get('person', ''), date)
            if not ok:
                log['not_sitting'] += 1
                excl.append(dict(uid=uid, date=date, person=x.get('person', ''), sitting_president=sp, title=x.get('title', ''), url=x.get('url', '')))
                continue
            row = {c: '' for c in COLS}; row.update(f)
            row.update(uid=uid, corpus='Presidency', crisis_id=cid, date=date, is_social='False', human_labeled='0',
                       speaker_id=f'president:{pres_name}', lawmaker=x['person'], party=pres_party(x['person'], pres_name),
                       text=text, document_type=DOC)
            rows.append(row)
            side.append(dict(uid=uid, unit='', source='presidency_project', family='pres', doc_id=x['node'], doc_title=x.get('title', ''),
                             url=x.get('url', ''), target='', target_text='', match='', date_source='', page='',
                             excerpt_is_full=x.get('excerpt_is_full', ''), in_window=1, prev_label='', prev_context='',
                             harvest_terms=' ; '.join(H.get('terms') or [])))
            corp.append(dict(speech_id=uid, date=date, chamber='', lastname='', firstname='', party=row['party'], state='', speakerid='',
                             crisis_id=cid, crisis_name=row['crisis_name'], start_date=row['start_date'], end_date=row['end_date'],
                             document_type=DOC, text=text, prev_context='', target='', doc_title=x.get('title', ''),
                             lawmaker=x['person'], source='presidency_project'))
            k += 1
        if k: log['by_crisis'][cid] = k
    log['kept'] = len(rows)
    log['crises_with_gap_rows'] = len(log['by_crisis'])
    log['new_crises'] = sorted(set(log['by_crisis']) - have_c, key=int)
    log['n_new_crises'] = len(log['new_crises'])
    log['chars_mean'] = round(sum(len(r['text']) for r in rows) / max(1, len(rows)))
    log['chars_total'] = sum(len(r['text']) for r in rows)
    with gzip.GzipFile(out / 'gap_csumf.csv.gz', 'wb', mtime=0) as g:
        t = io.TextIOWrapper(g, encoding='utf-8', newline='')
        w = csv.writer(t, **KW)
        w.writerow(COLS)
        for r in rows: w.writerow([r[c] for c in COLS])
        t.flush(); t.detach()
    pd.DataFrame(side).to_csv(out / 'gap_sidecar.csv.gz', index=False, quoting=csv.QUOTE_ALL, compression=dict(method='gzip', mtime=0))
    with open(out / 'gap_corpus_pres.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, list(corp[0]), **KW); w.writeheader(); w.writerows(corp)
    pd.DataFrame(excl).to_csv(out / 'gap_excluded_not_sitting.csv', index=False)
    json.dump(log, open(out / 'gap_build_log.json', 'w'), indent=1)
    print(json.dumps({k: v for k, v in log.items() if k not in ('by_crisis', 'new_crises')}, indent=1))


if __name__ == '__main__':
    main(sys.argv[1])
