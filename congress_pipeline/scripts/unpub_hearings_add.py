"""Unpublished committee hearings 1969-1984 (ProQuest Congressional "Hearings Unpublished"): text, speaker turns,
crisis links. Collection: scripts/unpub_hearings_browser.js (2026-12-06); 1,117 hearings of SFRC, HFAC/HIR, SASC, HASC
and SSCI (subcommittees included) that were not already in hearings_all. Most are closed or executive sessions.

These hearings were collected by committee, not by crisis search, and the crisis searches had already picked up the
115 unpublished hearings whose title/abstract named a crisis term. So two link rules are recorded:
  search_match  the crisis query (data/hearing_scan/queries.json, all words, case-insensitive) is in the title or abstract
                and the hearing year is inside the query's year range (the rule the ProQuest search applied);
  window_topic  the hearing date is inside the crisis window (win_start..win_end) and at least one lawmaker turn matches
                the crisis's FRUS topic regex (frus_all/replication/mapping/<crisno>.json; query words if none).
link_strength: strong = search_match or >=3 lawmaker turns matching the topic; weak = 1-2 such turns.
Turns are parsed with hearing_parse_turns_v2 (v2.1 matching + v2.2 boundaries), the same parser as hearings_all, after
the transcript normaliser below; then the post-parse resolution below. Stance is not coded.

Usage: python3 scripts/unpub_hearings_add.py data/unpub/in/unpub_hearing_text.jsonl.gz OUTDIR
Writes OUTDIR/unpub_hearings.csv, unpub_text.jsonl.gz (not for the repo), unpub_turns_lawmakers.csv.gz,
unpub_crisis_links.csv, unpub_turns_crisis.csv.gz, unpub_lawmaker_crisis.csv"""
import csv, glob, gzip, html, json, re, sys
from multiprocessing import Pool
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hearing_build_text import pick
from hearing_parse_turns import NOT_NAMES
from csp.ids import _norm
import hearing_parse_turns_v2 as v2
from csp.crises import load_crises

MAP = '/mnt/project-files/frus_all/replication/mapping'
clean = lambda s: re.sub(r'\s+([.,])', r'\1', re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', s or '')))).strip()

# Transcript normaliser (unpublished hearings are typed reporter transcripts, not GPO prints): numbered lines
# ("21 Senator Sarbanes: ...") and colon labels that OCR often reads as s/i/;/, ("Senator Pells", "The Chairmans").
# Rewrites line-initial labels to the printed form the v2 parser reads ("Senator Pell. ", "The CHAIRMAN. ") and witness
# labels ("Ambassador Eagleburger:", "... Eagleburger.", or a glued s/i/t) to "Secretary SHULTZ. " (a v2.2 boundary). A glued letter is dropped only if the shorter name is a member
# surname of that Congress (+-1) and the longer one is not. Line-initial labels with no terminator are kept only for
# member titles followed by a capitalised word when the name is a member surname.
MEMT = r"Senator|Senators|Representative|Congressman|Congresswoman|Chairman|Chairwoman|Mr\.?|Mrs\.?|Ms\.?|Miss"
NAME = r"(?:Mc|Mac|O'|De|Di|La|Van |St\. )?[A-Z][A-Za-z'\-]+"
LAB = re.compile(rf"^(?P<t>{MEMT})\s+(?P<n>{NAME}(?:\s+of\s+[A-Z][a-z]+(?:\s[A-Z][a-z]+)?)?)(?P<p>\s?[:;.,]|)(?P<rest>\s+\S.*)$")
WIT = re.compile(rf"^(?P<t>{v2.BTITLES})\.?\s+(?P<n>{NAME}?)(?:\s?[:;,.]|[sit](?=\s+[A-Z]))(?P<rest>\s+\S.*)$")
CHR = re.compile(r"^The\s+(?:Chairman|CHAIRMAN|Chairwoman|CHAIRWOMAN|Acting Chairman|ACTING CHAIRMAN|Presiding Officer|PRESIDING OFFICER)(?:\s?[:;.,]|[sizl1!t])(?P<rest>\s+\S.*)$")
NUM = re.compile(r"^\s{0,3}\d{1,2}\s+(?=\S)")
_SUR = {}
def surnames(cg):
    if cg not in _SUR:
        m = v2.members() if hasattr(v2, 'members') else None
        _SUR[cg] = set(m[m.congress.between(cg - 1, cg + 1)].surname)
    return _SUR[cg]

def normalise(text, cg):
    S = surnames(cg); lines = text.split('\n')
    nonempty = [l for l in lines if l.strip()]
    numbered = nonempty and sum(bool(NUM.match(l)) for l in nonempty) / len(nonempty) > 0.3
    out, n_lab = [], 0
    for l in lines:
        if numbered: l = NUM.sub('', l, count=1)
        x = l.lstrip(' \t"\'-.*_|~')
        m = CHR.match(x)
        if m: out.append('The CHAIRMAN.' + m.group('rest')); n_lab += 1; continue
        m = LAB.match(x)
        if m:
            t, n, pch, rest = m.group('t'), m.group('n'), m.group('p'), m.group('rest')
            t = t.rstrip('.'); sur = n.split(' of ')[0]; name = None
            if pch: name = n
            elif ' of ' not in n and len(sur) > 3 and sur[-1] in 'sizl1!t' and _norm(sur[:-1]) in S and _norm(sur) not in S: name = sur[:-1]
            elif t in ('Senator', 'Representative', 'Congressman', 'Congresswoman', 'Chairman') and _norm(sur) in S and rest.strip()[:1].isupper(): name = n
            elif t in ('Mr', 'Mrs', 'Ms', 'Miss') and len(sur) > 3 and sur[-1] in 'si' and rest.strip()[:1].isupper(): name = n  # witness: boundary only
            if name and name.split()[0] not in NOT_NAMES:
                out.append(f"{t}. {name}. {rest.strip()}" if t in ('Mr', 'Mrs', 'Ms') else f"{t} {name}. {rest.strip()}"); n_lab += 1; continue
        m = WIT.match(x)
        if m and m.group('t') not in ('Senator', 'Representative', 'Chairman', 'Chairwoman', 'Mr', 'Mrs', 'Ms', 'Miss'):
            out.append(f"{m.group('t')} {m.group('n').upper()}. {m.group('rest').strip()}"); n_lab += 1; continue
        out.append(l)
    return '\n'.join(out), n_lab

def parse(h):
    try: cg = v2.congress_of(h['published'])
    except Exception: return v2.parse(h)
    t, _ = normalise(h['text'], cg)
    return v2.parse(dict(h, text=t))

# Post-parse resolution for transcripts (no committee roster on a cover page, so many "The Chairman" turns and
# shared surnames stay open). First, Mr./Mrs./Ms. labels in Senate committees are dropped (see resolve()). Then:
#  chair_presiding  "Senator Church presiding" / "Hon. Charles H. Percy (chairman) presiding" in the first 20,000
#                   characters; used when all such mentions name one member of that Congress and chamber.
#  chair_committee  else the member who chairs most resolved "The Chairman" turns of the same (sub)committee in the
#                   same Congress across hearings_all and these transcripts (>=75% share, >=5 turns).
#  committee_congress_propagated  an ambiguous or unmatched surname takes the member that the same parent committee's
#                   turns resolve that surname to in the same calendar year (>=90% share, >=3 turns; never Mrs./Ms./Miss).
PRES = re.compile(r"(?:Senator|Representative|Congressman|Hon\.|Honorable|Chairman)\s+(?:[A-Z][a-z]+\.?\s+){0,2}(?:[A-Z]\.\s+)?"
                  r"([A-Z][A-Za-z'\-]+)\s*(?:,|\([^)]{0,60}\))?\s*(?:\n\s*\d{0,2}\s*)?presiding")
OPEN = ('none', 'ambiguous', 'chair_unresolved')
parent = lambda c: '. '.join(str(c).split('. ')[-2:])
def resolve(T, H):
    from collections import Counter
    # Senate transcripts call senators "Senator X"; a "Mr./Mrs./Ms. X" label there is a witness or staff member
    # ("Mr. Helms" = Richard Helms before the Church committee), so it is a turn boundary, not a lawmaker turn.
    sen_mr = T.committee.str.strip().str.endswith('Senate') & T.label_title.isin(['Mr', 'Mrs', 'Ms', 'Miss'])
    print('Senate Mr./Mrs./Ms. labels dropped', int(sen_mr.sum()), 'of which had matched', int((sen_mr & (T.icpsr != '')).sum()))
    T = T[~sen_mr].copy(); T['cg'] = T.published.map(lambda d: v2.congress_of(d))
    T['sur'] = T.label.str.split(' ', n=1).str[1].fillna('').str.split(' of ').str[0].map(_norm)
    A = pd.read_csv('/mnt/project-files/congress_pipeline/hearings_all/hearing_turns_lawmakers.csv.gz', dtype=str,
                    keep_default_na=False, usecols=['published', 'committee', 'label', 'icpsr', 'match_method'])
    A = A[A.published.str[:4].between('1967', '1986')].copy()
    A['cg'] = A.published.map(lambda d: v2.congress_of(d))
    A['sur'] = A.label.str.split(' ', n=1).str[1].fillna('').str.split(' of ').str[0].map(_norm)
    E = pd.concat([A, T[A.columns]], ignore_index=True)
    ok = (E.icpsr != '') & ~E.match_method.str.startswith(OPEN)
    chair = E[ok & E.match_method.str.startswith('chair_') & ~E.match_method.str.startswith('chair_committee')]
    CH = {k: Counter(g.icpsr) for k, g in chair.groupby(['committee', 'cg'])}
    mem = E[ok & ~E.match_method.str.startswith('chair')].assign(pc=lambda d: d.committee.map(parent))
    mem['yr'] = mem.published.str[:4]
    SU = {k: Counter(g.icpsr) for k, g in mem.groupby(['pc', 'yr', 'sur'])}
    txt = {h['id']: h['text'][:20000] for h in H}
    M = v2.members(); M['icpsr'] = M.icpsr.astype(str)
    def row(ic, cg):
        x = M[(M.icpsr == ic) & (M.congress == cg)]
        return x.iloc[0] if len(x) else None
    def put(i, ic, cg, how):
        x = row(ic, cg)
        if x is None: return
        T.loc[i, ['icpsr', 'lawmaker_matched', 'party', 'state', 'chamber', 'match_method']] = [ic, x.display, x.party, x.state_abbrev, x.chamber, how]
    n = Counter()
    for hid, g in T[T.match_method == 'chair_unresolved'].groupby('hearing_id'):
        cg = g.cg.iloc[0]; ch = v2.chamber_of(g.committee.iloc[0]); pool = v2.pool_for(cg, ch) if ch else None
        ics = set()
        for nm in PRES.findall(txt.get(hid, '')):
            if pool is not None:
                hit = pool[pool.surname == _norm(nm)]
                if len(hit) == 1: ics.add(str(hit.icpsr.iloc[0]))
        if len(ics) == 1:
            ic = ics.pop()
            for i in g.index: put(i, ic, cg, 'chair_presiding')
            n['chair_presiding'] += len(g); continue
        c = CH.get((g.committee.iloc[0], cg))
        if c:
            ic, k = c.most_common(1)[0]
            if k >= 5 and k / sum(c.values()) >= 0.75:
                for i in g.index: put(i, ic, cg, 'chair_committee')
                n['chair_committee'] += len(g)
    for i in T.index[T.match_method.str.startswith(('none', 'ambiguous')) & ~T.label_title.isin(['Mrs', 'Ms', 'Miss'])]:
        c = SU.get((parent(T.at[i, 'committee']), T.at[i, 'published'][:4], T.at[i, 'sur']))
        if c:
            ic, k = c.most_common(1)[0]
            if k >= 3 and k / sum(c.values()) >= 0.9:
                put(i, ic, T.at[i, 'cg'], 'committee_congress_propagated' + ('_title_mr' if T.at[i, 'match_method'].endswith('_title_mr') else ''))
                n['committee_congress_propagated'] += 1
    print('post-parse resolution', dict(n))
    return T.drop(columns=['cg', 'sur'])

def main(src, out):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    recs, meta = [], None
    for l in gzip.open(src, 'rt'):
        o = json.loads(l)
        if o['id'] == '__meta__': meta = {m['id']: m for m in o['meta']}
        else: recs.append(o)
    H = []
    with gzip.open(out/'unpub_text.jsonl.gz', 'wt') as f:
        for r in recs:
            m = meta[r['id']]
            keep = pick([x for x in r.get('files', []) if x.get('text') is not None])
            text = '\n\f\n'.join(x['text'] for x in keep)
            h = dict(id=r['id'], published=r.get('published') or m['published'], committee=clean(m['committee']),
                     title=clean(m['title']), n_files=len(keep), pages=sum(int(x.get('pages') or 0) for x in keep),
                     chars=len(text), text=text)
            f.write(json.dumps(h) + '\n'); H.append(h)
    hm = pd.DataFrame([dict(hearing_id=h['id'], published=h['published'], date_text=meta[h['id']]['date'], committee=h['committee'],
                            title=h['title'], summary=clean(meta[h['id']]['summary']), pages=h['pages'], chars=h['chars'],
                            collation=meta[h['id']]['collation']) for h in H])
    hm.to_csv(out/'unpub_hearings.csv', index=False)
    with Pool(8) as p:
        rows = [r for rs in p.map(parse, H, chunksize=4) for r in rs]
    T = pd.DataFrame(rows).astype(str)
    T = resolve(T, H)
    T.to_csv(out/'unpub_turns_lawmakers.csv.gz', index=False)
    bad = T.match_method.str.startswith(('none', 'ambiguous', 'chair_unresolved'))
    print('hearings', len(H), 'with turns', T.hearing_id.nunique(), 'turns', len(T), 'matched', round(1 - bad.mean(), 4))

    cr = load_crises()
    q = {x['c']: x for x in json.load(open('data/hearing_scan/queries.json'))}
    q['10104'] = dict(c='10104', q='Lebanon', y0=1983, y1=1984)  # pilot query (scripts/pilot_hearings_add.py); the pilots are not in queries.json
    rx = {}
    for fn in glob.glob(MAP + '/*.json'):
        j = json.load(open(fn))
        if j.get('topic_regex'): rx[str(j['crisno'])] = re.compile(j['topic_regex'])
    hm['date'] = pd.to_datetime(hm.published, errors='coerce'); hm['year'] = hm.date.dt.year
    meta_txt = (hm.title + ' ' + hm.summary).str.lower()
    links, tc = [], []
    G = {k: g for k, g in T.groupby('hearing_id')}; E = T.iloc[0:0]
    for c in cr.itertuples():
        c_ = str(c.crisno)
        if c.win_end < pd.Timestamp('1968-11-01') or c.win_start > pd.Timestamp('1985-03-01'): continue
        qq = q.get(c_, {}); words = [w for w in re.findall(r'\w+', (qq.get('q') or '').lower())]
        r = rx.get(c_) or (re.compile(r'(?i)' + ''.join(rf'(?=.*\b{re.escape(w)})' for w in words), re.S) if words else None)
        sm = pd.Series(False, index=hm.index)
        if words and qq:
            sm = meta_txt.apply(lambda t: all(re.search(rf'\b{re.escape(w)}', t) for w in words)) & hm.year.between(qq['y0'], qq['y1'])
        inwin = hm.date.between(c.win_start, c.win_end)
        for i in hm.index[sm | inwin]:
            hid = hm.at[i, 'hearing_id']; g = G.get(hid, E)
            hit = g[g.statement.str.contains(r)] if r is not None and len(g) else g.iloc[0:0]
            rule = 'search_match' if sm[i] else ('window_topic' if len(hit) else None)
            if rule is None: continue
            links.append(dict(crisno=c_, crisname=c.crisname, hearing_id=hid, link_rule=rule, in_window=bool(inwin[i]),
                              published=hm.at[i, 'published'], committee=hm.at[i, 'committee'], title=hm.at[i, 'title'],
                              n_turns=len(g), n_turns_topic=len(hit), topic_source='frus_topic_regex' if c_ in rx else 'query_words',
                              link_strength='strong' if (sm[i] or len(hit) >= 3) else 'weak'))
            x = g.copy(); x.insert(0, 'crisname', c.crisname); x.insert(0, 'crisno', c_); x['link_rule'] = rule
            x['crisis_term_in_turn'] = x.index.isin(hit.index).astype(int); x['stance'] = ''
            x['link_strength'] = links[-1]['link_strength']
            tc.append(x)
    L = pd.DataFrame(links); L.to_csv(out/'unpub_crisis_links.csv', index=False)
    S = pd.concat(tc); S.to_csv(out/'unpub_turns_crisis.csv.gz', index=False)
    m = S[S.icpsr != '']
    lm = m.groupby(['crisno', 'crisname', 'icpsr']).agg(
        lawmaker=('lawmaker_matched', 'first'), party=('party', 'first'), state=('state', 'first'), chamber=('chamber', 'first'),
        n_turns=('statement', 'size'), n_turns_crisis_term=('crisis_term_in_turn', 'sum'),
        n_chars=('n_chars', lambda s: pd.to_numeric(s).sum()), n_hearings=('hearing_id', 'nunique'),
        n_turns_strong=('link_strength', lambda s: int((s == 'strong').sum())),
        first_date=('published', 'min'), last_date=('published', 'max'),
        link_rules=('link_rule', lambda s: ';'.join(sorted(set(s)))), hearings=('hearing_id', lambda s: ';'.join(sorted(set(s))))).reset_index()
    lm['stance'] = ''
    lm.to_csv(out/'unpub_lawmaker_crisis.csv', index=False)
    print('strength', dict(L.link_strength.value_counts()))
    print('links', len(L), dict(L.link_rule.value_counts()), 'hearings linked', L.hearing_id.nunique(), 'crises', L.crisno.nunique())
    print('lawmaker-crisis rows', len(lm), 'with a crisis-term turn', int((lm.n_turns_crisis_term > 0).sum()), 'lawmakers', lm.icpsr.nunique())

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
