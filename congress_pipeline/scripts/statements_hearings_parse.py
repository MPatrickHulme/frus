"""Full-length hearing turns for the CSUMF-layout statement dataset (2026-12-07).

Same turn boundaries and ICPSR matching as hearing_parse_turns_v2.parse() (v2.2), with three additions:
1. statement_full: the whole turn. v2 cut turns at 8,000 characters (0.9% of turns); the last turn of a document keeps
   v2's 8,000-character cap because it runs on into appendices.
2. prev_label / prev_text: the label and last 1,500 characters of the segment just before the turn (usually the
   witness answer the lawmaker is responding to), for coding context.
3. session_date: the date of the sitting the turn belongs to, from GPO session headers ("WEDNESDAY, MAY 18, 1966"
   followed within 700 characters by "met"/"convened"). Multi-day hearings and executive-session volumes otherwise
   carry only their first date. Header dates must fall in [published - 7 days, published + 400 days]; volumes whose
   headers sit mostly more than 400 days before the publication date (reprints, e.g. hrg-1979-for-0043 = 1957
   sessions) keep their header dates and are flagged session_date_source = header_reprint.

v2.3 (2026-12-07, face-validity review of the Cuban Missile Crisis pilot):
4. More turn boundaries: "Acting Chairman SPARKMAN." / "Vice Chairman X." open a lawmaker turn; "Chairman RUSSELL
   [continuing]." resumes one; OCR-garbled member labels ("Senator HUM, RiEY.", "Senator Salto.stall.") end the
   previous turn (boundary only).
5. Inserted material is cut from the turn: the body stops at "(The document referred to follows:)", "[The information
   follows:]", "(The prepared statement of Mr. X follows:)" etc., unless the marker names the speaker himself
   (body_cut = inserted_doc). Turns whose body opens with "Mr. President," or "Mr. Speaker," are floor speeches
   reprinted inside the hearing record and are dropped.
6. Witness surnames: a "Mr. X" label matched to a member is dropped when the hearing introduces a witness with that
   surname ("STATEMENT OF DR. GEORGE E. TAYLOR, DIRECTOR ...", "Taylor, Dr. George E., director") who is not a member
   testifying (George Taylor -> Rep. Roy Taylor; R. James Woolsey -> Lynn Woolsey).
7. sitting_title: the heading printed at the top of the page that opens a sitting in multi-session volumes (e.g. the
   SFRC Historical Series: "BERLIN RESOLUTION (MARK-UP)"), else ''.
8. topic_ctx (when parse_full gets topics = {crisno: regex}): per crisis, where the crisis topic is named, ignoring
   all-capital lines (running heads, section headings): 'turn' (in the turn itself), 'near' (within 3,000 characters
   before or 1,500 after the turn, same sitting), 'title' (in the sitting title), 'sitting_dense' (elsewhere in the
   same sitting, at least one mention per 4,000 characters), 'sitting' (sparser), 'none'. Format "196:turn;197:none".
   ON_TOPIC = turn, near, title, sitting_dense.

Usage: python3 statements_hearings_parse.py IDS.txt OUT.csv.gz PART.jsonl.gz [PART ...]
       (crisis topics for topic_ctx come from hearings_all/hearing_relevance.csv, core and related links)
"""
import bisect, csv, datetime as dt, gzip, json, re, statistics, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hearing_parse_turns_v2 as v2
from hearing_parse_turns_v2 import LABEL, CHAIR, NOT_NAMES, chamber_of, congress_of, Ctx, BOUND, capsish, pool_for

MON = {m: i + 1 for i, m in enumerate(['JANUARY', 'FEBRUARY', 'MARCH', 'APRIL', 'MAY', 'JUNE', 'JULY', 'AUGUST',
                                         'SEPTEMBER', 'OCTOBER', 'NOVEMBER', 'DECEMBER'])}
DAYH = re.compile(r"^[ \t]*(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY)[ ,.]+([A-Za-z]+)\.?[ \t]+(\d{1,2})[ ,.]+(\d{4})",
                  re.M | re.I)
MET = re.compile(r"\b(met|convened|reconvened)\b", re.I)

# v2.3 labels and markers
_NM = r"(?:Mc|Mac|O'|De|Di|La|Van |St\. )?[A-Z][A-Za-z'\-]+(?:\s+of\s+[A-Z][a-z]+(?:\s[A-Z][a-z]+)?)?"
LABEL_X = re.compile(r"^[ \t]*(?:(?P<pre>Acting|Vice)\s+(?P<t1>Chairman|Chairwoman)\.?\s+(?P<n1>" + _NM + r")(?:\s*[\[(]\s*continuing\s*[\])])?"
                     r"|(?P<t2>Senator|Representative|Congressman|Congresswoman|Chairman|Chairwoman|Mr|Mrs|Ms|Miss)\.?\s+(?P<n2>" + _NM +
                     r")\s*[\[(]\s*continuing\s*[\])])\s?[.:]\s", re.M)
BOUND_G = re.compile(r"^[ \t\"'\-.,:;*_|~]*(?P<lab>(?:Senator|Representative|Chairman|Congressman|Secretary|General|Mr|Dr)\.?\s+"
                     r"(?P<n>[A-Z][A-Za-z.,']{1,14}(?:\s[A-Za-z.,']{1,10})?))\.\s", re.M)
INSERT = re.compile(r"[\[(]['\s]*(?:The|A|An|Tile|Tie|Tho|Thle|Tihe|Tle|Information|Additional|Statement|Prepared|Letter|Material|Document|Chart|Table|Biograph)"
                    r"[^\[\]()]{0,160}?\b(?:follows?|follow)\s*[:.]?\s*[\])]")
FLOOR = re.compile(r"^\W{0,3}Mr\.\s+(?:President|Speaker)\b")
WIT_STMT = re.compile(r"(?:STATEMENT|TESTIMONY|REMARKS)\s+OF\s+(?:(?:THE\s+)?(?:HON(?:ORABLE)?|DR|MR|MRS|MS|MISS|GEN|GENERAL|ADM|ADMIRAL|LT|COL|"
                      r"MAJ|CAPT|PROF|REV|AMB|AMBASSADOR|SECRETARY)\.?\s+)*(?:[A-Z][A-Z.'\-]*\s+){0,3}?(?P<s>(?:MC|MAC|O')?[A-Z][A-Z'\-]{2,})"
                      r"(?:,?\s+(?:JR|SR|II|III)\.?)?\s*,(?P<after>[^\n]{0,120})")
WIT_LIST = re.compile(r"^[ \t]*(?P<s>(?:Mc|Mac|O')?[A-Z][a-z'\-]{2,}),\s+(?:Dr|Hon|Mr|Mrs|Ms|Gen|Adm|Prof|Lt|Col|Maj|Capt|Amb|Rev)\.?\s+"
                      r"[A-Z][^\n]{0,120}", re.M)
MEMBER_WIT = re.compile(r"REPRESENTATIVE IN CONGRESS|SENATOR FROM|U\.\s?S\.\s?SENATOR|UNITED STATES SENATOR|MEMBER OF CONGRESS|"
                        r"CONGRESSMAN FROM|Representative in Congress|Senator from|U\.\s?S\. Senator|Member of Congress", re.I)
CAPSLINE = re.compile(r"^[^a-z\n]*[A-Z][^a-z\n]*$")


ON_TOPIC = {'turn', 'near', 'title', 'sitting_dense'}


def capsline(ln):
    """All-capital line with at least 6 letters: running head, section heading, page head."""
    letters = [c for c in ln if c.isalpha()]
    return len(letters) >= 6 and not any(c.islower() for c in letters)


def witness_surnames(text):
    out = set()
    for m in WIT_STMT.finditer(text):
        if MEMBER_WIT.search(m.group('after')): continue
        out.add(m.group('s').upper())
    for m in WIT_LIST.finditer(text):
        if MEMBER_WIT.search(m.group(0)): continue
        out.add(m.group('s').upper())
    return out


def sitting_titles(text, sess):
    """For each sitting header, the first all-capital line after the last page break within 3,000 characters before
    it (skipping MINUTES, page numbers and editor's notes)."""
    out = []
    for p, _ in sess:
        lo = max(0, p - 3000); seg = text[lo:p]
        k = seg.rfind('\f'); title = ''
        cand = seg[k + 1:] if k >= 0 else ''
        for ln in cand.split('\n')[:6]:
            ln = ln.strip()
            if not ln or re.fullmatch(r"[\[(]?\d{1,4}[\])]?", ln): continue
            if capsline(ln) and not re.match(r"MINUTES\b|U\.\s?S\.\s+SENATE|HOUSE OF REPRESENTATIVES|COMMITTEE ON", ln):
                title = re.sub(r"\s*\d+$", "", ln).strip(' -'); break
            if ln.startswith('['): break
        out.append(title)
    return out


def topic_hits(text, rx):
    """Positions of crisis-topic mentions outside all-capital lines."""
    if rx is None: return []
    pos = []
    for m in rx.finditer(text):
        a = text.rfind('\n', 0, m.start()) + 1; b = text.find('\n', m.end()); b = len(text) if b < 0 else b
        if capsline(text[a:b]): continue
        pos.append(m.start())
    return pos


def sessions(text, published):
    pub = dt.date.fromisoformat(published)
    out = []
    for m in DAYH.finditer(text):
        mon = MON.get(m.group(2).upper())
        if not mon: continue
        try: d = dt.date(int(m.group(4)), mon, int(m.group(3)))
        except ValueError: continue
        if not MET.search(text[m.end():m.end() + 700]): continue
        if not -7 <= (d - pub).days <= 400:
            # OCR misread one digit of the year ("1905" for 1965): take the year one digit away that lands in range
            ys = str(d.year)
            for k in range(4):
                for ch in '0123456789':
                    y2 = ys[:k] + ch + ys[k + 1:]
                    if y2 == ys: continue
                    try: d2 = dt.date(int(y2), d.month, d.day)
                    except ValueError: continue
                    if -7 <= (d2 - pub).days <= 400: d = d2; break
                else: continue
                break
        if d.year < 1870 or d.year > pub.year + 2: continue
        out.append((m.start(), d))
    if not out: return [], ''
    gaps = [(d - pub).days for _, d in out]
    if statistics.median(gaps) < -400:
        return out, 'header_reprint'
    return [(p, d) for p, d in out if -7 <= (d - pub).days <= 400], 'header'


def parse_full(h, topics=None):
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
    have = {a for a, _, _, _ in marks}
    for m in LABEL_X.finditer(text):   # v2.3: "Acting Chairman X.", "Senator X [continuing]."
        if m.start() in have: continue
        t, name = (m.group('t1'), m.group('n1')) if m.group('t1') else (m.group('t2'), m.group('n2'))
        if name.split()[0] in NOT_NAMES: continue
        marks.append((m.start(), m.end(), t, name))
    marks.sort()
    starts = [a for a, _, _, _ in marks]; ends = [b for _, b, _, _ in marks]
    extra = []
    for m in BOUND.finditer(text):
        if m.group('n') and not capsish(m.group('n')): continue
        s0 = m.start('lab'); i = bisect.bisect_right(starts, s0) - 1
        if i >= 0 and ends[i] > s0: continue
        extra.append((s0, m.end(), 'BOUNDARY', ''))
    for m in BOUND_G.finditer(text):   # v2.3: OCR-garbled member labels end the previous turn
        n = m.group('n')
        if not re.search(r"[.,]|\s", n): continue
        core = re.sub(r"[^A-Za-z]", "", n)
        if len(core) < 4 or not (capsish(core) or re.search(r"[a-z][.,][a-z]", n)): continue
        s0 = m.start('lab'); i = bisect.bisect_right(starts, s0) - 1
        if i >= 0 and ends[i] > s0: continue
        extra.append((s0, m.end(), 'BOUNDARY', ''))
    if extra: marks = sorted(set(marks + extra))
    ff = [m.start() for m in re.finditer('\f', text)]
    sess, sess_src = sessions(text, date)
    sess_pos = [p for p, _ in sess]
    titles = sitting_titles(text, sess)
    wit = witness_surnames(text)
    thits = {c: topic_hits(text, rx) for c, rx in (topics or {}).items()}
    rows = []
    for i, (s_, e, t, name) in enumerate(marks):
        last = i + 1 >= len(marks)
        end = min(len(text), e + 8000) if last else marks[i + 1][0]
        if t == 'BOUNDARY': continue
        body = text[e:end].strip()
        if not body: continue
        sur0 = re.sub(r"\s+of\s+.*$", "", name).split()[-1].lower() if name else ''
        body_cut = ''
        for mi in INSERT.finditer(body):
            if sur0 and sur0 in mi.group(0).lower(): continue    # the speaker's own prepared statement
            body = body[:mi.start()].rstrip(); body_cut = 'inserted_doc'; break
        if not body or FLOOR.match(body): continue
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
        if t in ('Mr', 'Mrs', 'Ms', 'Miss') and sur0 and sur0.upper() in wit and res.get('icpsr'):
            res = dict(match_method='none', match_note='witness_surname')   # v2.3: a witness shares the surname
        if not explicit and res['match_method'] == 'none' and t != 'The Chairman':
            continue
        if i > 0:
            ps, pe = marks[i - 1][0], marks[i - 1][1]
            prev_label, prev_text = text[ps:pe].strip(), text[pe:s_].strip()[-1500:]
        else:
            prev_label, prev_text = '', text[max(0, s_ - 1500):s_].strip()
        k = bisect.bisect_right(sess_pos, s_) - 1
        sdate, ssrc = (sess[k][1].isoformat(), sess_src) if k >= 0 else (date, 'published')
        stitle = titles[k] if k >= 0 else ''
        lo_s = sess_pos[k] if k >= 0 else 0; hi_s = sess_pos[k + 1] if 0 <= k + 1 < len(sess_pos) else len(text)
        tc = []
        for c, hp in thits.items():
            rx = topics[c]; e_body = e + len(body)
            if topic_hits(body, rx): f = 'turn'
            elif bisect.bisect_left(hp, min(hi_s, e_body + 1500)) > bisect.bisect_left(hp, max(lo_s, s_ - 3000)): f = 'near'
            elif stitle and rx.search(stitle): f = 'title'
            else:
                ns = bisect.bisect_left(hp, hi_s) - bisect.bisect_left(hp, lo_s)
                f = 'none' if ns == 0 else ('sitting_dense' if ns * 4000 >= hi_s - lo_s else 'sitting')
            
            tc.append(f'{c}:{f}')
        rows.append(dict(hearing_id=h['id'], published=date, committee=h.get('committee', ''), label=f"{t} {name}".strip(),
                         label_title=t, page=bisect.bisect_left(ff, s_) + 1, char_offset=s_, icpsr=res.get('icpsr', ''),
                         lawmaker_matched=res.get('lawmaker_matched', ''), party=res.get('party', ''), state=res.get('state', ''),
                         chamber=res.get('chamber', mch or ''), match_method=res['match_method'] + ('' if explicit or t == 'The Chairman' else '_title_mr'),
                         match_note=res.get('match_note', ''), n_chars=len(body), last_mark=int(last),
                         session_date=sdate, session_date_source=ssrc, n_sessions=len(sess), sitting_title=stitle,
                         body_cut=body_cut, topic_ctx=';'.join(tc),
                         statement_full=re.sub(r"[ \t]+", " ", body), prev_label=prev_label,
                         prev_text=re.sub(r"[ \t]+", " ", prev_text), _cands=res.get('_cands'), _sur=res.get('_sur')))
    for r in rows:
        if r['icpsr'] == '' and r['_cands']:
            hit = C.resolved.get((r['_sur'], r['chamber'] or ch), set()) & r['_cands']
            if len(hit) == 1:
                ic = hit.pop(); x = C.pool if (r['chamber'] or ch) == ch else pool_for(cg, r['chamber'])
                x = x[x.icpsr == ic].iloc[0]
                r.update(icpsr=ic, lawmaker_matched=x.display, party=x.party, state=x.state_abbrev, chamber=x.chamber,
                         match_method=r['match_method'].replace('ambiguous', 'hearing_propagated'))
    for j, r in enumerate(rows):
        r.pop('_cands', None); r.pop('_sur', None); r['turn_index'] = j
    return rows


EXTRA = {   # crisis-specific topic words beyond hearing_relevance.csv's topic (pilot crises)
    '196': r"Castro|Havana|quarantine|Monroe Doctrine",
    '210': r"Tonkin|Hanoi|Saigon|Indochin\w*|Southeast Asia|SEATO",
    '213': r"Tonkin|Hanoi|Saigon|Indochin\w*|Southeast Asia|Pleiku|Da ?Nang|SEATO",
    '10121': r"Tonkin|Hanoi|Saigon|Indochin\w*|Southeast Asia|Da ?Nang|SEATO",
    '10104': r"Beirut|Lebanese|Gemayel|multinational force|Shouf|Chouf",
    '145': r"Indo-?[Cc]hina\w*|INDO-?CHINA|Dien ?[Bb]ien ?[Pp]hu|Dienbienphu|DIEN ?BIEN ?PHU|Viet[\s.\-]*(?:[Nn]am|NAM|Minh|MINH)\w*|"
           r"VIET[\s.\-]*NAM|Tonkin|Hanoi|Saigon|Navarre|Geneva [Cc]onference|united action|Laos|Cambodia"}


def topic_regex(topic, crisno=None):
    parts = []
    for w in re.split(r"[|,;/ ]+", topic or ''):
        if len(w) < 3: continue
        if w.lower() == 'vietnam':
            parts.append(r"Viet[\s.\-]*(?:[Nn]am|NAM|[Cc]ong|CONG|Minh|MINH)\w*|VIET[\s.\-]*NAM\w*")
        else:
            parts.append(re.escape(w[0].upper() + w[1:]) + r"\w*|" + re.escape(w.upper()) + r"\w*")
    if crisno in EXTRA: parts.append(EXTRA[crisno])
    return re.compile(r"\b(?:" + "|".join(parts) + r")") if parts else None


def load_topics(path=Path('/mnt/project-files/congress_pipeline/hearings_all/hearing_relevance.csv')):
    out = {}
    with open(path) as f:
        for r in csv.DictReader(f):
            if r['relevance'] not in ('core', 'related'): continue
            rx = topic_regex(r['topic'], r['crisno'])
            if rx is not None: out.setdefault(r['hearing_id'], {})[r['crisno']] = rx
    return out


if __name__ == '__main__':
    ids = set(open(sys.argv[1]).read().split())
    out = sys.argv[2]; n = k = 0; w = None
    TOP = load_topics()
    with gzip.open(out, 'wt', newline='') as f:
        for p in sys.argv[3:]:
            for line in gzip.open(p, 'rt'):
                h = json.loads(line)
                if h['id'] not in ids: continue
                n += 1
                for r in parse_full(h, TOP.get(h['id'])):
                    if w is None: w = csv.DictWriter(f, list(r.keys())); w.writeheader()
                    w.writerow(r); k += 1
                if n % 50 == 0: print(n, k, flush=True)
    print('done', n, 'hearings', k, 'turns', flush=True)
