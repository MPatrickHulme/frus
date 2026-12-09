"""Rule-based speaker-turn extraction from hearing transcripts (no stance coding).

Input : data/hearing_scan/hearing_text.jsonl  one hearing per line: id, published (YYYY-MM-DD), committee, text
        data/hearing_scan/hearing_crisis_links.csv  (crisno, hearing_id, ...)
Output: data/hearing_scan/hearing_turns_lawmakers.csv   one row per lawmaker speaking turn
        data/hearing_scan/hearing_statements_crisis.csv  turns joined to every crisis whose search returned the hearing
Rules
1. A turn starts at a line beginning with a speaker label: "Senator NAME." / "Representative NAME." /
   "Mr. NAME." / "Mrs.|Ms. NAME." / "Chairman NAME." / "The CHAIRMAN." (OCR variants allowed), and runs to the next label.
2. Lawmaker labels: Senator/Representative/Congressman -> member of that chamber; Mr./Mrs./Ms./Chairman -> member of
   the committee's chamber with that surname (witnesses with no such member are dropped). "The Chairman" is resolved
   from the "(chairman ...) presiding" line when present.
3. Matching: Voteview members for the Congress sitting on the hearing date; surname (OCR-normalized) within chamber;
   if several, the one on the committee roster printed in the front matter (surname appears there), else ambiguous.
4. Turn text kept verbatim up to 8,000 chars (truncated flag); page = form-feed count before the turn.
"""
import csv, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp.ids import members, congress_of, _norm

LABEL = re.compile(r"^\s*(?P<title>Senator|Senators|Representative|Congressman|Congresswoman|Chairman|Chairwoman|Mr|Mrs|Ms|Miss)\.?\s+"
                   r"(?P<name>(?:Mc|Mac|O'|De|Di|La|Van |St\. )?[A-Z][A-Za-z'\-]+(?:\s+of\s+[A-Z][a-z]+(?:\s[A-Z][a-z]+)?)?)\s?\.\s",
                   re.M)
CHAIR = re.compile(r"^\s*The\s+(?:CHAIRMAN|Chairman|CHAIMAN|CHAIRWOMAN|Chairwoman|CHAIRMAN\s*\w*|PRESIDING OFFICER|ACTING CHAIRMAN)\s?\.\s", re.M)
PRESIDING = re.compile(r"(?:Senator|Representative|Hon\.|Honorable|the Honorable)?\s*([A-Z][a-z]+(?:\s+[A-Z]\.)?(?:\s+[A-Z][a-z]+)?\s+[A-Z][A-Za-z'\-]+)\s*,?\s*\((?:chairman|chairwoman|acting chairman)[^)]*\)\s*presid", re.I)
NOT_NAMES = {'Chairman', 'President', 'Secretary', 'Speaker', 'Chair', 'Clerk', 'Counsel', 'Witness', 'Reporter'}

def chamber_of(committee):
    c = committee or ''
    return 'Senate' if c.rstrip().endswith('Senate') else ('House' if c.rstrip().endswith('House') else None)

def match(sur, chamber, cg, roster_text, state=None, present=None):
    m = members()
    pool = m[(m.congress == cg)]
    if chamber: pool = pool[pool.chamber == chamber]
    s = _norm(sur)
    cand = pool[pool.surname == s].drop_duplicates('icpsr')
    if state is not None and len(cand) > 1:
        c2 = cand[cand.state_name.str.lower() == state.lower()] if 'state_name' in cand else cand
        if len(c2) == 1: cand = c2
    if len(cand) > 1 and roster_text:
        c2 = cand[cand.given.str.split().str[0].str.upper().map(lambda g: bool(g) and g in roster_text)]
        if len(c2) == 1: cand = c2
    how = 'surname+chamber'
    if len(cand) == 0 and len(s) >= 4:
        # OCR-garbled surname: closest surname among this chamber's members in this Congress
        import difflib
        close = difflib.get_close_matches(s, sorted(present or []), n=2, cutoff=0.75)
        if len(close) == 1 or (len(close) == 2 and difflib.SequenceMatcher(None, s, close[0]).ratio() - difflib.SequenceMatcher(None, s, close[1]).ratio() > 0.1):
            cand = pool[pool.surname == close[0]].drop_duplicates('icpsr'); how = 'fuzzy_surname+chamber'
    if len(cand) == 1:
        x = cand.iloc[0]
        return dict(icpsr=int(x.icpsr), lawmaker_matched=x.display, party=x.party, state=x.state_abbrev, chamber=x.chamber, match_method=how)
    if len(cand) > 1:
        return dict(match_method='ambiguous', match_note='; '.join(cand.display))
    return dict(match_method='none')

def parse(h):
    text = h.get('text') or ''
    if not text.strip(): return []
    date = h.get('published') or ''
    try: cg = congress_of(date)
    except Exception: return []
    ch = chamber_of(h.get('committee'))
    front = text[:15000].upper()
    words = set(_norm(w) for w in re.findall(r"[A-Za-z'\-]{3,}", text))
    m_ = members(); pool_ = m_[m_.congress == cg]
    if ch: pool_ = pool_[pool_.chamber == ch]
    present = set(pool_.surname) & words   # members whose surname is spelled correctly somewhere in the hearing
    chair = None
    pm = PRESIDING.search(text[:30000])
    if pm: chair = [t for t in pm.group(1).split() if t not in ('Honorable', 'Hon.', 'Senator', 'Representative')][-1]
    marks = []
    for m in LABEL.finditer(text):
        t, name = m.group('title'), m.group('name')
        if name.split()[0] in NOT_NAMES: continue
        marks.append((m.start(), m.end(), t, name))
    for m in CHAIR.finditer(text):
        marks.append((m.start(), m.end(), 'The Chairman', chair or ''))
    marks.sort()
    rows, cache = [], {}
    for i, (s, e, t, name) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else min(len(text), e + 8000)
        body = text[e:end].strip()
        if not body: continue
        if t in ('Senator', 'Senators'): mch = 'Senate'
        elif t in ('Representative', 'Congressman', 'Congresswoman'): mch = 'House'
        else: mch = ch
        sm = re.match(r"(.+?)\s+of\s+(.+)$", name)
        sur, st = (sm.group(1), sm.group(2)) if sm else (name, None)
        if not sur:
            res = dict(match_method='chair_unresolved')
        else:
            key = (sur.upper(), mch, st)
            if key not in cache: cache[key] = match(sur.split()[-1], mch, cg, front, st, present if mch == ch else None)
            res = cache[key]
        explicit = t in ('Senator', 'Senators', 'Representative', 'Congressman', 'Congresswoman')
        if not explicit and res['match_method'] in ('none',) and t != 'The Chairman':
            continue  # Mr./Ms. X with no member of that name: a witness
        rows.append(dict(hearing_id=h['id'], published=date, committee=h.get('committee', ''), label=f"{t} {name}".strip(),
                         label_title=t, page=text.count('\f', 0, s) + 1, icpsr=res.get('icpsr', ''),
                         lawmaker_matched=res.get('lawmaker_matched', ''), party=res.get('party', ''), state=res.get('state', ''),
                         chamber=res.get('chamber', mch or ''), match_method=res['match_method'] + ('' if explicit or t == 'The Chairman' else '_title_mr'),
                         match_note=res.get('match_note', ''), n_chars=len(body), truncated=int(len(body) > 8000),
                         statement=re.sub(r"[ \t]+", " ", body[:8000])))
    return rows

if __name__ == '__main__':
    base = Path(sys.argv[1] if len(sys.argv) > 1 else 'data/hearing_scan')
    out, n = [], 0
    for line in open(base / 'hearing_text.jsonl'):
        h = json.loads(line); n += 1
        out.extend(parse(h))
    cols = list(out[0].keys())
    with open(base / 'hearing_turns_lawmakers.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(out)
    links = list(csv.DictReader(open(base / 'hearing_crisis_links.csv')))
    by = {}
    for r in out: by.setdefault(r['hearing_id'], []).append(r)
    with open(base / 'hearing_statements_crisis.csv', 'w', newline='') as f:
        w = None; k = 0
        for l in links:
            for r in by.get(l['hearing_id'], []):
                row = dict(crisno=l['crisno'], crisname=l['crisname'], **r, stance='', position_category='')
                if w is None: w = csv.DictWriter(f, list(row.keys())); w.writeheader()
                w.writerow(row); k += 1
    print(n, 'hearings', len(out), 'lawmaker turns', k, 'crisis-level rows')
