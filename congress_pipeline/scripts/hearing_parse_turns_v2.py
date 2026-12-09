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
5. v2.1 (2026-12-06): one OCR-aware fuzzy step (canon(), garbled()) with title-dependent cutoffs; replaces the
   v2 loose 0.6 OCR step and the old 0.75 fuzzy step, which matched witnesses ("Mr. SECORD") to members ("Ford").
   When the label names a state ("of New Jersey"), an OCR cutoff of 0.6 is used among that state's members. OCR "rr" is
   tried as both "it" and "ft"; a fuzzy surname shared by several members is narrowed like an exact one.
6. v2.2 (2026-12-06, matching audit): witness labels ("Secretary RUSK.", "General WHEELER.", "Dr. FOSTER.") and member
   labels behind OCR junk ("-- Chairman PROXMIRE.") are turn boundaries. They end the previous turn but open no lawmaker
   turn. v2.1 only split on member titles and "Mr./Mrs.", so 23% of lawmaker turns ran on into the witness's answer
   (25% of lawmaker-turn characters were witness text). ICPSR matching is unchanged.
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

# v2.2 boundary-only labels: title + surname set in capitals (OCR may mix case) + period, at line start after optional
# OCR junk. capsish() keeps in-speech mentions in normal case ("ask General Taylor.") from cutting a turn.
BTITLES = (r"Mr|Mrs|Ms|Miss|Dr|Doctor|General|Gen|Admiral|Adm|Secretary|Colonel|Col|Captain|Capt|Commander|Comdr|Cmdr|Major|Maj|"
           r"Ambassador|Senator|Representative|Chairman|Chairwoman|Judge|Governor|Gov|Lieutenant|Lt|Sergeant|Sgt|Professor|Prof|"
           r"Father|Rabbi|Bishop|Reverend|Rev|Mayor|Justice|Attorney|Commissioner|Director|Undersecretary|Under Secretary|"
           r"Assistant Secretary|Deputy Secretary")
BOUND = re.compile(r"^[ \t\"'\u201c\u201d\u2018\u2019\-\u2013\u2014.,:;*_|~]*(?P<lab>(?:(?:" + BTITLES +
                   r")\.?\s+(?:[A-Z]\.\s*)?(?P<n>(?:Mc|Mac|O'|De|Di|La|Van |St\. )?[A-Z][A-Za-z'\-]{2,}(?:\s+of\s+[A-Z][a-z]+(?:\s[A-Z][a-z]+)?)?)"
                   r"|The\s+(?:CHAIRMAN|CHAIRWOMAN|PRESIDING OFFICER))\s?\.\s)", re.M)
def capsish(n):
    n = n.split(' of ')[0]
    for p in ("Mc", "Mac", "O'", "De", "Di", "La", "Van ", "St. "):
        if n.startswith(p) and len(n) > len(p) + 2: n = n[len(p):]; break
    L = [c for c in n if c.isalpha()]
    return len(L) >= 3 and sum(c.isupper() for c in L) / len(L) >= 0.6

CH_PAREN = re.compile(r"\b([A-Z][A-Za-z'\-]{2,})\s*,?\s*\((?:acting\s+|temporary\s+)?(?:sub)?(?:committee\s+)?chair(?:man|woman)[^)]{0,30}\)")
CH_PRESENT = re.compile(r"Present:?[^.]{0,40}?\bChair(?:man|woman)\s+([A-Z][A-Za-z'\-]{2,})")
CH_ROSTER = re.compile(r"(?:Hon\.|HON\.|HoN\.|Hov\.)?\s*([A-Z][A-Z.'\-]+(?:\s+[A-Z][A-Z.'\-]+)*?)(?:,\s*JR\.)?,\s*(?:[A-Z][a-z]+(?:\s[A-Z][a-z]+)?,\s*)?Chair(?:man|woman)\b")

_CANON = str.maketrans({'g': 'o', 'q': 'o', '0': 'o', '1': 'i', 'l': 'i', '!': 'i', '|': 'i', '5': 's', '8': 'b'})
def canon(x, label=False):
    """OCR-normalised surname: letters OCR confuses (g/o, l/i, ii/h, rn/m, vv/w; rr/it on labels) mapped together."""
    x = str(x).lower()
    if label: x = x.replace('rr', 'it')
    x = x.replace('ii', 'h').replace('rn', 'm').replace('vv', 'w').translate(_CANON)
    return re.sub(r'[^a-z]', '', x)
def canon_label(x):
    """OCR-normalised label surname variants: OCR reads both "it" and "ft" as "rr" (SMrrH = Smith, TArr = Taft)."""
    x = str(x)
    return {canon(x.replace('rr', 'it'), label=False), canon(x.replace('rr', 'ft'), label=False), canon(x)}
def garbled(raw):
    """True when a label surname looks OCR-damaged: stray marks/digits, or lower-case letters among capitals."""
    x = str(raw).strip('.,:;')
    if re.search(r"[^A-Za-z'\-]", x): return True
    core = re.sub(r"^(Mc|Mac|O'|D'|De|Di|Du|La|Le|Van|Von)", '', x)
    return sum(ch.isupper() for ch in core) >= 2 and any(ch.islower() for ch in core)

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
    def narrow(s, cand, state):
        """Shrink a multi-member candidate set by the label's state, then by given-name/state evidence in the hearing."""
        if state and len(cand) > 1:
            ab = STATES.get(state.lower().strip())
            c2 = cand[cand.state_abbrev == ab] if ab else cand
            if len(c2) >= 1: return c2, 'state'
        if len(cand) > 1:
            c2 = cand[[s.evidence(r) for r in cand.itertuples()]]
            if len(c2) == 1: return c2, 'hearing_evidence'
        return cand, ''
    def match(s, sur, chamber, state=None, fuzzy=True, title=None):
        key = (sur, chamber, state, title)
        if key in s.cache: return s.cache[key]
        pool = pool_for(s.cg, chamber)
        n = _norm(sur); sur_c = n
        cand = pool[pool.surname == n].drop_duplicates('icpsr')
        cand, how = s.narrow(cand, state)
        how = 'surname+' + (how or 'chamber')
        if len(cand) == 0 and fuzzy and state and len(n) >= 3:
            # "Senator SMrrH of New Jersey": the state narrows the pool to a few members, so a looser OCR cutoff is safe
            ab = STATES.get(state.lower().strip())
            ps = pool[pool.state_abbrev == ab].drop_duplicates('icpsr') if ab else pool.iloc[0:0]
            if len(ps):
                cls = canon_label(sur)
                sc = sorted(((max(difflib.SequenceMatcher(None, cl, canon(r.surname)).ratio() for cl in cls), r.icpsr) for r in ps.itertuples()), reverse=True)
                if sc[0][0] >= 0.6 and (len(sc) == 1 or sc[0][0] - sc[1][0] >= 0.15):
                    cand, how = ps[ps.icpsr == sc[0][1]], 'ocr_fuzzy_state'
        if len(cand) == 0 and fuzzy and len(n) >= 3 and not (title or '').startswith(('Mrs', 'Miss', 'Ms')):
            # OCR-garbled label (v2.1): compare OCR-normalised forms of the label and of member surnames. Members whose
            # surname is spelled correctly somewhere in this hearing are the candidates (whole chamber pool when the
            # title names another chamber). "Senator"/"Representative"/"Chairman" labels need a score of 0.75; "Mr."
            # labels are often witnesses, so a clean-looking "Mr." label must be identical after normalisation and a
            # visibly garbled one (mixed case, digits, stray marks) needs 0.8; "Mrs."/"Miss"/"Ms." labels never fuzzy-match.
            # A surname shared by several members is then narrowed like an exact match (state, evidence, propagation).
            cls = canon_label(sur)
            pres = s.present if chamber == s.ch else set(pool.surname)
            sc = sorted(((max(difflib.SequenceMatcher(None, cl, canon(c)).ratio() for cl in cls), c) for c in pres), reverse=True)
            member_title = (title or '') in ('Senator', 'Senators', 'Representative', 'Congressman', 'Congresswoman', 'Chairman', 'Chairwoman', 'The Chairman')
            need = 0.75 if member_title else 0.8 if garbled(sur) else 1.0
            if sc and sc[0][0] >= need and (len(sc) == 1 or sc[0][0] - sc[1][0] >= 0.1) and abs(len(sc[0][1]) - len(n)) <= 3:
                sur_c = sc[0][1]
                c2, sfx = s.narrow(pool[pool.surname == sur_c].drop_duplicates('icpsr'), state)
                cand, how = c2, ('ocr_fuzzy_present' if chamber == s.ch else 'fuzzy_surname+chamber') + ('+' + sfx if sfx else '')
        if len(cand) == 1:
            x = cand.iloc[0]
            res = dict(icpsr=int(x.icpsr), lawmaker_matched=x.display, party=x.party, state=x.state_abbrev, chamber=x.chamber, match_method=how)
            s.resolved.setdefault((x.surname, chamber), set()).add(int(x.icpsr))
        elif len(cand) > 1:
            res = dict(match_method='ambiguous', match_note='; '.join(cand.display), _cands=set(cand.icpsr.astype(int)), _sur=sur_c)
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
    # v2.2: boundary-only marks for witness labels and junk-prefixed member labels not already covered by a label
    starts = [a for a, _, _, _ in marks]; ends = [b for _, b, _, _ in marks]
    extra = []
    for m in BOUND.finditer(text):
        if m.group('n') and not capsish(m.group('n')): continue
        s0 = m.start('lab'); i = bisect.bisect_right(starts, s0) - 1
        if i >= 0 and ends[i] > s0: continue
        extra.append((s0, m.end(), 'BOUNDARY', ''))
    if extra: marks = sorted(marks + extra)
    ff = [m.start() for m in re.finditer('\f', text)]
    rows = []
    for i, (s_, e, t, name) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else min(len(text), e + 8000)
        if t == 'BOUNDARY': continue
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
                r = C.match(c[1], ch, None, fuzzy=False, title='The Chairman')
                if r.get('icpsr'):
                    res = dict(r); res['match_method'] = 'chair_' + c[2]; name = c[1]; break
        else:
            sm = re.match(r"(.+?)\s+of\s+(.+)$", name)
            sur, st = (sm.group(1), sm.group(2)) if sm else (name, None)
            res = C.match(sur.split()[-1], mch, st, title=t)
        explicit = t in ('Senator', 'Senators', 'Representative', 'Congressman', 'Congresswoman')
        if not explicit and res['match_method'] == 'none' and t != 'The Chairman':
            continue
        rows.append(dict(hearing_id=h['id'], published=date, committee=h.get('committee', ''), label=f"{t} {name}".strip(),
                         label_title=t, page=bisect.bisect_left(ff, s_) + 1, icpsr=res.get('icpsr', ''),
                         lawmaker_matched=res.get('lawmaker_matched', ''), party=res.get('party', ''), state=res.get('state', ''),
                         chamber=res.get('chamber', mch or ''), match_method=res['match_method'] + ('' if explicit or t == 'The Chairman' else '_title_mr'),
                         match_note=res.get('match_note', ''), n_chars=len(body), truncated=int(len(body) > 8000),
                         statement=re.sub(r"[ \t]+", " ", body[:8000]), _cands=res.get('_cands'), _sur=res.get('_sur')))
    # propagation pass: ambiguous turns take the member this hearing resolved that (canonical) surname to, if unique among candidates
    for r in rows:
        if r['icpsr'] == '' and r['_cands']:
            hit = C.resolved.get((r['_sur'], r['chamber'] or ch), set()) & r['_cands']
            if len(hit) == 1:
                ic = hit.pop(); x = C.pool if (r['chamber'] or ch) == ch else pool_for(cg, r['chamber'])
                x = x[x.icpsr == ic].iloc[0]
                r.update(icpsr=ic, lawmaker_matched=x.display, party=x.party, state=x.state_abbrev, chamber=x.chamber,
                         match_method=r['match_method'].replace('ambiguous', 'hearing_propagated'))
    for r in rows: r.pop('_cands', None); r.pop('_sur', None)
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
