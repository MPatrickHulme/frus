"""Speaker-turn extraction v2 (2026-12-06): same turn rules as hearing_parse_turns.py, better ICPSR matching.
Changes vs v1 (which matched 84% of turns):
1. "Mr. SMITH of Florida" / "Senator CLARK of Idaho": state names are mapped to postal codes (v1 compared against a
   column that did not exist, so the state never disambiguated).
2. Ambiguous surnames: keep candidates whose given name appears next to the surname somewhere in the hearing
   ("Oscar E. Bland", "BLAND, Oscar") or whose state appears with the surname ("BLAND, Virginia", "Bland of Virginia").
3. Hearing-level propagation: a surname that is ambiguous at one turn takes the member it resolved to elsewhere in the
   same hearing, if that resolution is unique.
4. "The Chairman": resolved to the most recent chair named before the turn ("Present: Senator Humphrey (chairman)",
   "Present: Chairman Fulbright", "X (chairman) presiding"), else the roster line "NAME, State, Chairman" whose
   member sat in that Congress (reprints list later rosters too, which this filters out).
Usage: python3 scripts/hearing_parse_turns_v2.py OUT.csv.gz IN1.jsonl.gz [IN2 ...]   (lines: id, published, committee, text)
"""
import csv, gzip, json, re, sys, difflib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hearing_parse_turns import LABEL, CHAIR, NOT_NAMES, chamber_of
from csp.ids import members, congress_of, _norm
import pandas as pd

STATES = {'alabama':'AL','alaska':'AK','arizona':'AZ','arkansas':'AR','california':'CA','colorado':'CO','connecticut':'CT','delaware':'DE','florida':'FL','georgia':'GA','hawaii':'HI','idaho':'ID','illinois':'IL','indiana':'IN','iowa':'IA','kansas':'KS','kentucky':'KY','louisiana':'LA','maine':'ME','maryland':'MD','massachusetts':'MA','michigan':'MI','minnesota':'MN','mississippi':'MS','missouri':'MO','montana':'MT','nebraska':'NE','nevada':'NV','new hampshire':'NH','new jersey':'NJ','new mexico':'NM','new york':'NY','north carolina':'NC','north dakota':'ND','ohio':'OH','oklahoma':'OK','oregon':'OR','pennsylvania':'PA','rhode island':'RI','south carolina':'SC','south dakota':'SD','tennessee':'TN','texas':'TX','utah':'UT','vermont':'VT','virginia':'VA','washington':'WA','west virginia':'WV','wisconsin':'WI','wyoming':'WY','puerto rico':'PR','district of columbia':'DC','philippine islands':'PI','philippines':'PI','alaska territory':'AK','hawaii territory':'HI'}
ABBR2NAME = {}
for k, v in STATES.items(): ABBR2NAME.setdefault(v, k)
M = None; _PC = {}
def pool_for(cg, ch):
    global M
    if (cg, ch) in _PC: return _PC[(cg, ch)]
    if M is None:
        M = members(); M['g1'] = M.given.str.replace(r'[^A-Za-z ]', ' ', regex=True).str.split().str[0].fillna('').str.lower()
    p = M[M.congress == cg]
    p = p[p.chamber == ch] if ch else p
    _PC[(cg, ch)] = p
    return p

CH_PAREN = re.compile(r"\b([A-Z][A-Za-z'\-]{2,})\s*,?\s*\((?:acting\s+|temporary\s+)?(?:sub)?(?:committee\s+)?chair(?:man|woman)[^)]{0,30}\)")
CH_PRESENT = re.compile(r"Present:?[^.]{0,40}?\bChair(?:man|woman)\s+([A-Z][A-Za-z'\-]{2,})")
CH_ROSTER = re.compile(r"(?:Hon\.|HON\.|HoN\.|Hov\.)?\s*([A-Z][A-Z.'\-]+(?:\s+[A-Z][A-Z.'\-]+)*?)(?:,\s*JR\.)?,\s*(?:[A-Z][a-z]+(?:\s[A-Z][a-z]+)?,\s*)?Chair(?:man|woman)\b")

class Ctx:
    def __init__(s, text, cg, ch):
        s.text, s.cg, s.ch = text, cg, ch
        s.low = text.lower()
        s.words = set(re.sub(r"[^a-z]", "", w) for w in re.findall(r"[a-z'\-]{3,}", s.low))
        s.pool = pool_for(cg, ch)
        s.present = set(s.pool.surname) & s.words
        s.resolved = {}   # (surname, chamber) -> set of icpsr resolved uniquely elsewhere in the hearing
        s.cache = {}
    def evidence(s, r):
        sur = r.bioname.split(',')[0].strip().lower(); g = r.g1
        if g and len(g) > 1 and re.search(re.escape(g) + r"[a-z]*\.?\s+(?:[a-z]\.\s*)*(?:[a-z]+\s+)?" + re.escape(sur) + r"\b", s.low): return True
        if g and re.search(re.escape(sur) + r",\s+" + re.escape(g), s.low): return True
        st = ABBR2NAME.get(r.state_abbrev)
        if st and re.search(re.escape(sur) + r"(?:,\s*jr\.)?,?\s+(?:of\s+)?" + re.escape(st), s.low): return True
        return False
    def match(s, sur, chamber, state=None, fuzzy=True):
        key = (sur.upper(), chamber, state)
        if key in s.cache: return s.cache[key]
        pool = pool_for(s.cg, chamber)
        n = _norm(sur)
        cand = pool[pool.surname == n].drop_duplicates('icpsr')
        how = 'surname+chamber'
        if state and len(cand) > 1:
            ab = STATES.get(state.lower().strip())
            c2 = cand[cand.state_abbrev == ab] if ab else cand
            if len(c2) >= 1: cand, how = c2, 'surname+state'
        if len(cand) > 1:
            c2 = cand[[s.evidence(r) for r in cand.itertuples()]]
            if len(c2) == 1: cand, how = c2, 'surname+hearing_evidence'
        if len(cand) == 0 and fuzzy and len(n) >= 4:
            close = difflib.get_close_matches(n, sorted(s.present if chamber == s.ch else set(pool.surname)), n=2, cutoff=0.75)
            if len(close) == 1 or (len(close) == 2 and difflib.SequenceMatcher(None, n, close[0]).ratio() - difflib.SequenceMatcher(None, n, close[1]).ratio() > 0.1):
                cand = pool[pool.surname == close[0]].drop_duplicates('icpsr'); how = 'fuzzy_surname+chamber'
        if len(cand) == 1:
            x = cand.iloc[0]
            res = dict(icpsr=int(x.icpsr), lawmaker_matched=x.display, party=x.party, state=x.state_abbrev, chamber=x.chamber, match_method=how)
            s.resolved.setdefault((n, chamber), set()).add(int(x.icpsr))
        elif len(cand) > 1:
            res = dict(match_method='ambiguous', match_note='; '.join(cand.display), _cands=set(cand.icpsr.astype(int)))
        else:
            res = dict(match_method='none')
        s.cache[key] = res
        return res
    def chairs(s):
        out = []
        for rx, kind in ((CH_PAREN, 'paren'), (CH_PRESENT, 'present')):
            for m in rx.finditer(s.text):
                out.append((m.start(), m.group(1), kind))
        rost = []
        for m in CH_ROSTER.finditer(s.text):
            sur = m.group(1).split()[-1].strip('.')
            if _norm(sur) in set(s.pool.surname): rost.append((m.start(), sur, 'roster'))
        return sorted(out + rost), rost

def parse(h):
    text = h.get('text') or ''
    if not text.strip(): return []
    date = h.get('published') or ''
    try: cg = congress_of(date)
    except Exception: return []
    ch = chamber_of(h.get('committee'))
    C = Ctx(text, cg, ch)
    chairs, roster = C.chairs()
    marks = []
    for m in LABEL.finditer(text):
        t, name = m.group('title'), m.group('name')
        if name.split()[0] in NOT_NAMES: continue
        marks.append((m.start(), m.end(), t, name))
    for m in CHAIR.finditer(text):
        marks.append((m.start(), m.end(), 'The Chairman', ''))
    marks.sort()
    import bisect
    ff = [m.start() for m in re.finditer('\f', text)]
    rows = []
    for i, (s_, e, t, name) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else min(len(text), e + 8000)
        body = text[e:end].strip()
        if not body: continue
        if t in ('Senator', 'Senators'): mch = 'Senate'
        elif t in ('Representative', 'Congressman', 'Congresswoman'): mch = 'House'
        else: mch = ch
        if t == 'The Chairman':
            res = dict(match_method='chair_unresolved')
            prior = [c for c in chairs if c[0] < s_ and c[2] != 'roster']
            tries = ([prior[-1]] if prior else []) + roster[:1]
            for c in tries:
                r = C.match(c[1], ch, None, fuzzy=False)
                if r.get('icpsr'):
                    res = dict(r); res['match_method'] = 'chair_' + c[2]; name = c[1]; break
        else:
            sm = re.match(r"(.+?)\s+of\s+(.+)$", name)
            sur, st = (sm.group(1), sm.group(2)) if sm else (name, None)
            res = C.match(sur.split()[-1], mch, st)
        explicit = t in ('Senator', 'Senators', 'Representative', 'Congressman', 'Congresswoman')
        if not explicit and res['match_method'] == 'none' and t != 'The Chairman':
            continue
        rows.append(dict(hearing_id=h['id'], published=date, committee=h.get('committee', ''), label=f"{t} {name}".strip(),
                         label_title=t, page=bisect.bisect_left(ff, s_) + 1, icpsr=res.get('icpsr', ''),
                         lawmaker_matched=res.get('lawmaker_matched', ''), party=res.get('party', ''), state=res.get('state', ''),
                         chamber=res.get('chamber', mch or ''), match_method=res['match_method'] + ('' if explicit or t == 'The Chairman' else '_title_mr'),
                         match_note=res.get('match_note', ''), n_chars=len(body), truncated=int(len(body) > 8000),
                         statement=re.sub(r"[ \t]+", " ", body[:8000]), _cands=res.get('_cands')))
    # propagation pass: ambiguous turns take the member this hearing resolved that surname to, if unique among candidates
    for r in rows:
        if r['icpsr'] == '' and r['_cands']:
            n = _norm(r['label'].split()[-1] if ' of ' not in r['label'] else re.sub(r'\s+of\s+.*$', '', r['label']).split()[-1])
            hit = C.resolved.get((n, r['chamber'] or ch), set()) & r['_cands']
            if len(hit) == 1:
                ic = hit.pop(); x = C.pool if (r['chamber'] or ch) == ch else pool_for(cg, r['chamber'])
                x = x[x.icpsr == ic].iloc[0]
                r.update(icpsr=ic, lawmaker_matched=x.display, party=x.party, state=x.state_abbrev, chamber=x.chamber,
                         match_method=r['match_method'].replace('ambiguous', 'hearing_propagated'))
    for r in rows: r.pop('_cands', None)
    return rows

if __name__ == '__main__':
    out = sys.argv[1]; n = k = 0; w = None
    with gzip.open(out, 'wt', newline='') as f:
        for p in sys.argv[2:]:
            op = gzip.open if p.endswith('.gz') else open
            for line in op(p, 'rt'):
                h = json.loads(line); n += 1
                for r in parse(h):
                    if w is None: w = csv.DictWriter(f, list(r.keys())); w.writeheader()
                    w.writerow(r); k += 1
                if n % 100 == 0: print(n, k, flush=True)
    print('done', n, 'hearings', k, 'turns')
