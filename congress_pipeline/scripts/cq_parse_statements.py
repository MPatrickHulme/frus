"""Rule-based extraction of lawmaker statements from CQ Almanac articles (no stance coding).

Input : data/cq_scan/cq_docs.jsonl  (one article per line: id, title, text)
        data/cq_scan/cq_crisis_docs.csv (crisno, doc_id, query, rank, hits)
Output: data/cq_scan/cq_statements_doc.csv     one row per (doc, sentence, lawmaker)
        data/cq_scan/cq_statements_crisis.csv  same rows joined to every crisis that selected the doc,
                                               with crisis_term_in_para relevance flag; stance left blank.
Rules
1. Paragraphs = blank-line blocks; sentences split on . ? ! followed by space+capital/quote,
   protecting abbreviations (Sen., Rep., U.S., state abbreviations, initials, months).
2. Roster: every "Name (D Ind.)" / "Name, D-Neb." / "Name (R-Ohio)" mention in the article.
   Surname of each roster entry is then also matched as a bare word (e.g. "Keating said").
3. A sentence is a statement when it mentions a roster lawmaker AND contains a quotation mark
   or a speech/position verb (list VERBS). Sentences that start with a pronoun (He/She) or a quote
   and contain a verb/quote carry over the last attributed lawmaker of the paragraph (carry=1).
4. Lawmaker -> ICPSR: Voteview members of the Congress sitting on July 1 of the almanac year (then the
   adjacent Congresses), same surname (multi-word surnames like St. George / Van Deerlin tried too) AND same
   state as printed by CQ; several left -> first-name prefix, then chamber. match_method records the step;
   'none' / 'ambiguous' rows keep icpsr blank.
"""
import csv, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp.ids import members, congress_of, _norm

STATES = {'Ala':'AL','Alaska':'AK','Ariz':'AZ','Ark':'AR','Calif':'CA','Colo':'CO','Conn':'CT','Del':'DE','Fla':'FL',
 'Ga':'GA','Hawaii':'HI','Idaho':'ID','Ill':'IL','Ind':'IN','Iowa':'IA','Kan':'KS','Kans':'KS','Ky':'KY','La':'LA',
 'Maine':'ME','Md':'MD','Mass':'MA','Mich':'MI','Minn':'MN','Miss':'MS','Mo':'MO','Mont':'MT','Neb':'NE','Nebr':'NE',
 'Nev':'NV','N.H':'NH','N.J':'NJ','N.M':'NM','N.Mex':'NM','N.Y':'NY','N.C':'NC','N.D':'ND','N.Dak':'ND','Ohio':'OH',
 'Okla':'OK','Ore':'OR','Oreg':'OR','Pa':'PA','R.I':'RI','S.C':'SC','S.D':'SD','S.Dak':'SD','Tenn':'TN','Texas':'TX',
 'Tex':'TX','Utah':'UT','Vt':'VT','Va':'VA','Wash':'WA','W.Va':'WV','Wis':'WI','Wyo':'WY','Alas':'AK'}
ST_RE = '|'.join(sorted((re.escape(k) for k in STATES), key=len, reverse=True))
NAME = r"((?:[A-Z][a-zA-Z'\-]+\.?|[A-Z]\.)(?:\s+(?:[A-Z][a-zA-Z'\-]+\.?|[A-Z]\.|de|van|von|La|Mc[A-Z][a-z]+|Jr\.?|Sr\.?|II|III)){0,4})"
MENTION = re.compile(NAME + r"(?:,\s*|\s+\()\s*(D|R|I|Ind|Dem|Rep)[\s\-–]+(" + ST_RE + r")\.?\)?")
TITLE = re.compile(r"\b(Sen|Rep|Senator|Representative|Speaker|Rep\.|Sen\.)\b")
VERBS = re.compile(r"\b(said|says|told|argued|urged|called|declared|warned|insisted|contended|charged|proposed|"
                   r"introduced|favou?red|opposed|demanded|asked|stated|criticized|praised|supported|maintained|"
                   r"added|noted|wrote|complained|questioned|suggested|predicted|denounced|endorsed|objected|"
                   r"protested|accused|defended|recommended|advocated|pledged|vowed|conceded|agreed|disagreed|"
                   r"announced|threatened|sponsored|offered|cosponsored|blasted|attacked|backed|rejected)\b")
QUOTE = re.compile(r'[“”"]')
ABBR = r"(?:Sen|Rep|Gov|Gen|Adm|Col|Lt|Capt|Mr|Mrs|Ms|Dr|Jr|Sr|St|U\.S|U\.N|No|Nos|Jan|Feb|Aug|Sept|Oct|Nov|Dec|vs|Inc|Co|" + ST_RE + r"|[A-Z])"
STOP = {'The','A','An','In','On','But','And','However','House','Senate','President','Secretary','Committee','Chairman',
        'Sen','Rep','Senator','Representative','Speaker','Leader','Majority','Minority','Democrat','Republican','Then','After','When'}

def split_sentences(p):
    out, start = [], 0
    for m in re.finditer(r"[.?!][”\"’']?\s+(?=[“\"A-Z])", p):
        before = p[start:m.start()+1]
        tail = re.search(r"(\b[\w.]+)\.$", before.rstrip('”"’\''))
        if tail and re.fullmatch(ABBR, tail.group(1).rstrip('.')):
            continue
        out.append(p[start:m.end()].strip()); start = m.end()
    if p[start:].strip(): out.append(p[start:].strip())
    return out

def clean_name(n):
    n = re.split(r"(?<=[a-z]{3})[.:;]\s+(?=[A-Z])", n)[-1]
    n = re.split(r"\b(?:Sens?|Reps?|Senators?|Representatives?|Leader|Whip|Chairman|Chairwoman|Speaker|By|Said|Rep|Sen)\.?\s+", n)[-1]
    toks = n.split()
    while toks and toks[0].rstrip('.') in STOP: toks = toks[1:]
    return ' '.join(toks)

def match_member(r, yr):
    m = members(); cg = congress_of(f"{yr}-07-01")
    toks = [t for t in re.sub(r"[,]|\b(Jr|Sr|II|III|IV)\b\.?|'s\b", " ", r['name']).split() if t]
    if not toks: return {'match_method': 'none'}
    surs = [_norm(toks[-1])] + ([_norm(''.join(toks[-2:]))] if len(toks) > 1 else []) + ([_norm(''.join(toks[-3:]))] if len(toks) > 2 else [])
    surs += [pre + surs[0] for pre in ('dela', 'du', 'de', 'van', 'von', 'st', 'mc')]
    for step, cgs in (('', [cg]), ('_adjacent_congress', [cg - 1, cg + 1])):
        cand = m[m.congress.isin(cgs) & m.surname.isin(surs) & (m.state_abbrev == r['state'])].drop_duplicates('icpsr')
        if len(cand) > 1 and len(toks) > 1:
            first = toks[0].lower().rstrip('.')
            c2 = cand[cand.given.str.lower().str.contains(r"\b" + re.escape(first))]
            if len(c2) >= 1: cand = c2
        if len(cand) > 1 and r['chamber']:
            c2 = cand[cand.chamber == r['chamber']]
            if len(c2) >= 1: cand = c2
        if len(cand) == 1:
            x = cand.iloc[0]
            # audit fix (2026-12-06): CQ sometimes misprints the state ("Robert C. Byrd, D-Va."). If the printed first
            # initial fits none of the matched member's given names, and exactly one same-surname member of that
            # Congress has a given name with that initial, take that member instead.
            ini = toks[0][0].lower() if len(toks) > 1 else ''
            gnames = [g[0] for g in re.findall(r"[A-Za-z]+", str(x.given).lower())]
            if ini and ini not in gnames:
                alt = m[m.congress.isin(cgs) & m.surname.isin(surs)].drop_duplicates('icpsr')
                alt = alt[alt.given.str.lower().str.findall(r"[a-z]+").map(lambda gs: any(g[0] == ini for g in gs))]
                if len(alt) == 1:
                    x = alt.iloc[0]
                    return {'icpsr': int(x.icpsr), 'lawmaker_matched': x.display, 'chamber': x.chamber, 'state': x.state_abbrev,
                            'match_method': 'surname+given_state_misprint' + step}
            return {'icpsr': int(x.icpsr), 'lawmaker_matched': x.display, 'chamber': x.chamber, 'state': x.state_abbrev,
                    'match_method': 'surname+state' + step}
        if len(cand) > 1:
            return {'match_method': 'ambiguous' + step, 'uncertainty_note': '; '.join(cand.display)}
    return {'match_method': 'none'}

def year_of(doc_id):
    yy = int(re.match(r"cqal(\d\d)", doc_id).group(1))
    return 1900 + yy if yy >= 45 else 2000 + yy

def parse_doc(doc):
    text, did = doc.get('text') or '', doc['id']
    yr = year_of(did)
    roster = {}
    for m in MENTION.finditer(text):
        name = clean_name(m.group(1))
        if not name or len(name) < 3: continue
        sur = re.sub(r",?\s+(Jr|Sr|II|III)\.?$", "", name).split()[-1]
        pre = text[max(0, m.start()-15):m.start()]
        ch = 'Senate' if re.search(r"Sen\.?\s*$|Senator\s*$", pre) else ('House' if re.search(r"Rep\.?\s*$|Representative\s*$", pre) else None)
        roster.setdefault(sur, dict(name=name, party=m.group(2)[0], state=STATES[m.group(3).rstrip('.')], chamber=ch))
    if not roster: return []
    sur_re = re.compile(r"\b(" + "|".join(re.escape(s) for s in sorted(roster, key=len, reverse=True)) + r")\b")
    ids = {s: match_member(r, yr) for s, r in roster.items()}
    rows = []
    for pi, para in enumerate(p for p in re.split(r"\n\s*\n", text) if p.strip()):
        last = None
        for si, s in enumerate(split_sentences(para)):
            found = list(dict.fromkeys(m.group(1) for m in sur_re.finditer(s)))
            vq = bool(VERBS.search(s)) or bool(QUOTE.search(s))
            carry = 0
            if not found and last and vq and re.match(r"^[“\"]|^(He|She)\b", s):
                found, carry = [last], 1
            if not found or not vq: 
                if found: last = found[-1]
                continue
            for sur in found:
                r, i = roster[sur], ids[sur]
                rows.append(dict(doc_id=did, almanac_year=yr, para_idx=pi, sent_idx=si, lawmaker_text=r['name'],
                                 party_text=r['party'], state=r['state'], chamber_text=r['chamber'] or '',
                                 icpsr=i.get('icpsr', ''), lawmaker_matched=i.get('lawmaker_matched', ''),
                                 chamber=i.get('chamber', ''), match_method=i.get('match_method'), match_note=i.get('uncertainty_note', ''),
                                 n_lawmakers_in_sentence=len(found), carry=carry,
                                 has_quote=int(bool(QUOTE.search(s))), verb=(VERBS.search(s) or [''])[0],
                                 statement=s, paragraph=para))
            last = found[-1]
    return rows

if __name__ == '__main__':
    base = Path(sys.argv[1] if len(sys.argv) > 1 else 'data/cq_scan')
    docs = [json.loads(l) for l in open(base/'cq_docs.jsonl')]
    rows = [r for d in docs for r in parse_doc(d)]
    cols = list(rows[0].keys())
    with open(base/'cq_statements_doc.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rows)
    links = list(csv.DictReader(open(base/'cq_crisis_docs.csv')))
    bydoc = {}
    for r in rows: bydoc.setdefault(r['doc_id'], []).append(r)
    out = []
    for l in links:
        terms = [t for t in re.split(r"\s+", l['query']) if len(t) > 2 and t.lower() not in {'war','and','the','aid','troops','nuclear','bombing','invasion'}] or l['query'].split()
        tre = re.compile(r"\b(" + "|".join(re.escape(t[:max(4, len(t)-2)]) for t in terms) + r")", re.I)
        for r in bydoc.get(l['doc_id'], []):
            out.append(dict(crisno=l['crisno'], crisname=l['crisname'], **r,
                            crisis_term_in_para=int(bool(tre.search(r['paragraph']))), stance='', position_category=''))
    with open(base/'cq_statements_crisis.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, list(out[0].keys())); w.writeheader(); w.writerows(out)
    print(len(docs), 'docs', len(rows), 'doc-level statement rows', len(out), 'crisis-level rows')
