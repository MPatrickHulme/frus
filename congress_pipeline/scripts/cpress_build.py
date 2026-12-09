"""Congress Press (Derek Willis, github.com/dwillis/congress-press, MIT) press releases for the CSUMF crises and wars
(2026-12-09). Michael: "lets do these three" (Congress Press, DCinbox, MediaSum) and "use sources OTHER THAN QUORUM as
much as possible" (Dec 9, ~08:55 UTC).

Selection mirrors the CSUMF Quorum crisis files: a release counts for a crisis when it is dated in the crisis window
(90 days before start_date to end_date, Lookups.crisis_fields) and its title or text matches the crisis terms --
CSUMF_Crises_v2 'Terms' (the terms CSUMF searched Quorum with) when the crisis has them, else our bill pattern
(keywords/bill_patterns_all.csv, as for the congresstweets collection) -- as case-insensitive word-start prefixes.
Crises without CSUMF Terms (the post-2022 crises 20001-20042) can take the terms Michael's Quorum downloads used from a
CSV named by env CSUMF_EXTRA_TERMS (columns crisis_id or crisno, and crisis_terms or Terms, '|'-separated OR terms; on
the Mac ~/css-relabel/data/crisis_terms_post22.csv); they then win over the bill pattern (match_rule 'post22_terms').
Multi-word terms allow any whitespace between words.
Wars: dated in the war window and matching CSUMF's own war rule (war_topics.STRICT; Afghanistan and Iraq are the only
wars in Congress Press's span). One row per crisis (or war) x release, like the Quorum masters.
Speaker: the release's bioguide_id -> ICPSR by Congress (Voteview HSall); releases dated when the member was not
serving are dropped (service check). Text = title + blank line + body (Quorum press-release texts carry the title).

Inputs: CPRESS (yearly zips YYYY.zip with YYYY/YYYY-MM.jsonl, plus YYYY-MM.jsonl for the current year).
Writes OUTDIR/cpress_{crises,wars}_wide.csv.gz (the 102 CSUMF columns, labels empty, corpus 'CongressPress',
document_type 'Press release'), cpress_{crises,wars}_sidecar.csv.gz (uid, url, title, domain, scraper, date_source,
bioguide_id, match_rule, terms) and cpress_build_log.json.
Usage: python3 scripts/cpress_build.py OUTDIR
"""
import csv, glob, gzip, hashlib, io, json, os, re, sys, zipfile
from collections import Counter
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from csumf_lookups import Lookups, congress_of, CRISES_CSV
import war_topics as W

ROOT = Path(__file__).resolve().parents[1]
CPRESS = Path(os.environ.get('CPRESS', '/home/user/newsrc/cpress'))
CRISES = CRISES_CSV   # env CSUMF_CRISES (csumf_lookups)
PATTERNS = ROOT / 'keywords' / 'bill_patterns_all.csv'
# any file with the 102 CSUMF columns (only the header is read); on the Mac: 01_masters/CR_crises_wide.csv
COLS_FROM = Path(os.environ.get('CSUMF_COLS_FROM', '/mnt/project-files/congress_pipeline/statements_csumf/masters/'
                                'NewMedia_crises_wide_not_coded.csv.gz'))
FIRST_DAY, LAST_DAY = '2001-01-01', '2026-12-31'
SIDE_COLS = ['uid', 'url', 'title', 'domain', 'scraper', 'date_source', 'bioguide_id', 'match_rule', 'terms']


def display_name(bioname):
    """Masters' convention: given names (nickname in parentheses kept) + surname, suffixes dropped, title case.
    'MANSFIELD, Michael Joseph (Mike)' -> 'Michael Joseph (Mike) Mansfield'; 'LODGE, Henry Cabot, Jr.' -> 'Henry Cabot
    Lodge'; 'BONNER, Jr., Josiah Robins (Jo)' -> 'Josiah Robins (Jo) Bonner'."""
    last, _, rest = str(bioname).partition(',')
    parts = [t.strip() for t in rest.split(',') if t.strip()]
    parts = [t for t in parts if not re.fullmatch(r'(?:Jr|Sr|II|III|IV)\.?', t, flags=re.I)]
    return f"{(parts[0] if parts else '').title()} {last.strip().title()}".strip()


def release_text(r):
    """-> (title, text): title + blank line + body, unless the body already starts with the title."""
    title, body = (r.get('title') or '').strip(), (r.get('text') or '').strip()
    return title, ((title + '\n\n' + body).strip() if title and not body.startswith(title) else body)


def release_key(r, d):
    """Dedupe key and uid hash: the URL, else title + date."""
    key = (r.get('url') or '') or ((r.get('title') or '') + d)
    return key, hashlib.sha1(key.encode()).hexdigest()[:12]


def bioguide_map(L):
    hs = L.hs[L.hs.bioguide_id != '']
    return {(int(r.congress), r.bioguide_id): int(r.icpsr) for r in hs.itertuples()}


def icpsr_of(bio, bg, d):
    if not bg: return None
    cg = congress_of(d)
    return bio.get((cg, bg)) or bio.get((cg - 1, bg))


def records():
    for z in sorted(glob.glob(str(CPRESS / '*.zip'))):
        with zipfile.ZipFile(z) as zf:
            for n in sorted(zf.namelist()):
                if not n.endswith('.jsonl'): continue
                with zf.open(n) as f:
                    for line in io.TextIOWrapper(f, encoding='utf-8'):
                        if line.strip(): yield json.loads(line)
    for j in sorted(glob.glob(str(CPRESS / '*.jsonl'))):
        with open(j, encoding='utf-8') as f:
            for line in f:
                if line.strip(): yield json.loads(line)


def member_of(r):
    m = r.get('member') or {}
    if isinstance(m, str):   # older months store the dict as its Python repr
        try: m = json.loads(m.replace("'", '"'))
        except ValueError:
            g = re.search(r"'bioguide_id':\s*'([A-Z]\d{6})'", m); m = {'bioguide_id': g.group(1)} if g else {}
    return m


def terms_regex(terms):
    """'A|B c' -> case-insensitive word-start prefixes, any whitespace inside a multi-word term"""
    alts = [re.escape(t.strip()).replace('\\ ', r'\s+') for t in terms.split('|') if t.strip()]
    return re.compile(r'\b(?:' + '|'.join(alts) + ')', re.I)


def extra_terms():
    """crisno -> terms from env CSUMF_EXTRA_TERMS (none when unset)"""
    f = os.environ.get('CSUMF_EXTRA_TERMS', '').strip()
    if not f: return {}
    x = pd.read_csv(os.path.expanduser(f), dtype=str, keep_default_na=False)
    idc = 'crisis_id' if 'crisis_id' in x.columns else 'crisno'
    tc = 'crisis_terms' if 'crisis_terms' in x.columns else 'Terms'
    return {str(a).strip(): str(b).strip() for a, b in zip(x[idc], x[tc]) if str(b).strip()}


def crisis_patterns(L):
    v = pd.read_csv(CRISES, dtype=str, keep_default_na=False)
    pat = pd.read_csv(PATTERNS, dtype=str, keep_default_na=False).drop_duplicates('crisno').set_index('crisno')
    ex = extra_terms()
    out = {}
    for r in v.drop_duplicates('crisno').itertuples():
        if r.end_date < FIRST_DAY: continue
        if L.crisis(r.crisno) is None: continue
        if r.Terms.strip():
            out[r.crisno] = ('csumf_terms', r.Terms, terms_regex(r.Terms))
        elif r.crisno in ex:
            out[r.crisno] = ('post22_terms', ex[r.crisno], terms_regex(ex[r.crisno]))
        elif r.crisno in pat.index:
            p = pat.loc[r.crisno, 'pattern']
            out[r.crisno] = ('bill_pattern', p, re.compile(p, re.I))
    return out


def main(outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    L = Lookups()
    cols = list(pd.read_csv(COLS_FROM, nrows=0).columns)
    bio = bioguide_map(L)
    cps = crisis_patterns(L)
    cwin = {}
    for c in cps:
        k = L.crisis(c)
        cwin[c] = ((pd.Timestamp(k['start_date']) - pd.Timedelta(days=90)).strftime('%Y-%m-%d'), k['end_date'])
    wars = {w: W.WARS[w] for w in ('afghanistan', 'iraq')}
    log = Counter(); per = Counter()
    rows = {'crises': [], 'wars': []}; side = {'crises': [], 'wars': []}
    seen = set()
    for r in records():
        log['records'] += 1
        d = (r.get('date') or '')[:10]
        if not (FIRST_DAY <= d <= LAST_DAY): log['date_outside_or_missing'] += 1; continue
        url = r.get('url') or ''
        key, hid = release_key(r, d)
        if key in seen: log['duplicate_url'] += 1; continue
        seen.add(key)
        title, body = (r.get('title') or '').strip(), (r.get('text') or '').strip()
        hay = title + '\n' + body
        hits = [(c, v) for c, v in cps.items() if cwin[c][0] <= d <= cwin[c][1] and v[2].search(hay)]
        whits = [w for w, (_, a, b, _, _) in wars.items() if a <= d <= b and W.STRICT[w].search(hay)]
        if not hits and not whits: continue
        log['matched_any'] += 1
        m = member_of(r)
        bg = m.get('bioguide_id') or ''
        ic = icpsr_of(bio, bg, d)
        if not ic: log['no_icpsr'] += 1; continue
        p, note = L.person(ic, d, {'Senate': 'S', 'House': 'H'}.get(m.get('chamber', ''), ''))
        if p is None: log['not_serving'] += 1; continue
        if p.pop('_delegate', False): log['delegate'] += 1; continue
        _, text = release_text(r)
        if len(text) < 100: log['short_text'] += 1; continue
        base = dict(corpus='CongressPress', date=d, speaker_id=f'icpsr:{ic}', text=text, document_type='Press release',
                    is_social='False', human_labeled='0',
                    lawmaker=display_name(p['bioname']), **{k: str(v) for k, v in p.items()})
        sd = dict(url=url, title=title, domain=r.get('domain', ''), scraper=r.get('scraper', ''),
                  date_source=r.get('date_source', ''), bioguide_id=bg)
        for c, (rule, terms, _) in hits:
            f = L.crisis_fields(c, d)
            if f is None or f['crisis_status'] not in ('pre_crisis', 'during_crisis'): continue
            row = {k: '' for k in cols}; row.update(base); row.update({k: str(v) for k, v in f.items()})
            row.update(uid=f'{c}:cpress-{hid}', crisis_id=c)
            rows['crises'].append(row); side['crises'].append(dict(sd, uid=row['uid'], match_rule=rule, terms=terms))
            per[f'crisis:{c}'] += 1
        for w in whits:
            f = W.war_fields(w, d)
            row = {k: '' for k in cols}; row.update(base); row.update({k: str(v) for k, v in f.items()})
            row.update(uid=f'{w}:cpress-{hid}')
            rows['wars'].append(row); side['wars'].append(dict(sd, uid=row['uid'], match_rule='war_strict',
                                                              terms='|'.join(W.STRICT_TERMS[w])))
            per[f'war:{w}'] += 1
    for s in ('crises', 'wars'):
        D = pd.DataFrame(rows[s], columns=cols)
        D.to_csv(out / f'cpress_{s}_wide.csv.gz', index=False, quoting=csv.QUOTE_MINIMAL, lineterminator='\n')
        pd.DataFrame(side[s], columns=SIDE_COLS).to_csv(out / f'cpress_{s}_sidecar.csv.gz', index=False)
        log[f'rows_{s}'] = len(D)
        if len(D): log[f'releases_{s}'] = int(D.uid.str.split(':', n=1).str[1].nunique())
    yrs = Counter(r['date'][:4] for r in rows['crises'])
    res = dict(log=dict(log), by_unit=dict(sorted(per.items(), key=lambda x: -x[1])), crisis_rows_by_year=dict(sorted(yrs.items())))
    json.dump(res, open(out / 'cpress_build_log.json', 'w'), indent=1)
    print(json.dumps(res, indent=1)[:4000])


if __name__ == '__main__':
    main(sys.argv[1])
