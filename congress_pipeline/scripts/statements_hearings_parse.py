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

v2.4 (2026-12-08, QA of the five Dec 8 pilots: 8-14% of transcript turns held someone else's words):
9. OCR-tolerant speaker labels. A label at line start whose title is a witness title (now also Corporal, Private,
   Seaman, Ensign, Airman, Agent, Chief, Witness; OCR-damaged "Secretary"/"General"/"Admiral" spellings) and whose name
   is OCR-damaged ("Secretary RusK.", "Admiral HowE.", "General SrrnH.", "Secretary McNAMA&.") or is a near-spelling of a
   witness named elsewhere in the volume ("Secretary Durus." ~ DULLES) ends the previous turn. Garbled chair labels
   ("The CnAmMA.") open a chair turn. Member labels with digits or marks ("Mr. ZABLOCK1.") open a member turn.
10. Labels run into the previous line by OCR ("No questions, Mr. Chairman. Mr. ZABLOCKI. It is customary"): a title plus
   a capitalised surname after a sentence end opens (member) or ends (witness) a turn.
11. "[presiding]", "[resuming]" and "(in the chair)" after a member label open that member's turn like "[continuing]".
12. More inserted material is cut: "[The prepared statement of X:]", "[From the ...]", "[Following is/are ...]",
   "[The following ...]" (unless it names the speaker).
13. Speaker names: a member label whose surname is a witness's label surname in the same sitting, and which appears
   there no more often than the witness label, is the witness ("Senator McNAMARA." in Secretary McNamara's testimony;
   "Senator DuLLEs") and is dropped. Unresolved member labels are matched to the members who speak elsewhere in the
   same volume at a looser OCR cutoff ("Senator FUamGHnT" -> Fulbright), unless a witness name fits better.

Usage: python3 statements_hearings_parse.py IDS.txt OUT.csv.gz PART.jsonl.gz [PART ...]
       (crisis topics for topic_ctx come from hearings_all/hearing_relevance.csv, core and related links)
"""
import bisect, collections, csv, datetime as dt, functools, gzip, json, re, statistics, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hearing_parse_turns_v2 as v2
from hearing_parse_turns_v2 import LABEL, CHAIR, NOT_NAMES, chamber_of, congress_of, Ctx, BOUND, capsish, pool_for, canon, canon_label, garbled
import difflib

MON = {m: i + 1 for i, m in enumerate(['JANUARY', 'FEBRUARY', 'MARCH', 'APRIL', 'MAY', 'JUNE', 'JULY', 'AUGUST',
                                         'SEPTEMBER', 'OCTOBER', 'NOVEMBER', 'DECEMBER'])}
DAYH = re.compile(r"^[ \t]*(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY)[ ,.]+([A-Za-z]+)\.?[ \t]+(\d{1,2})[ ,.]+(\d{4})",
                  re.M | re.I)
MET = re.compile(r"\b(met|convened|reconvened)\b", re.I)

# v2.3 labels and markers
_NM = r"(?:Mc|Mac|O'|De|Di|La|Van |St\. )?[A-Z][A-Za-z'\-]+(?:\s+of\s+[A-Z][a-z]+(?:\s[A-Z][a-z]+)?)?"
LABEL_X = re.compile(r"^[ \t]*(?:(?P<pre>Acting|Vice)\s+(?P<t1>Chairman|Chairwoman)\.?\s+(?P<n1>" + _NM + r")(?:\s*[\[(]\s*(?:continuing|presiding|resuming|in the chair)\s*[\])])?"
                     r"|(?P<t2>Senator|Representative|Congressman|Congresswoman|Chairman|Chairwoman|Mr|Mrs|Ms|Miss)\.?\s+(?P<n2>" + _NM +
                     r")\s*[\[(]\s*(?:continuing|presiding|resuming|in the chair)\s*[\])])\s?[.:]\s", re.M)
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


# v2.4 OCR-tolerant labels
MEMBER_T = {'Senator', 'Senators', 'Representative', 'Congressman', 'Congresswoman', 'Chairman', 'Chairwoman', 'Mr', 'Mrs', 'Ms', 'Miss'}
WIT_T = {'Secretary', 'Undersecretary', 'General', 'Gen', 'Admiral', 'Adm', 'Ambassador', 'Colonel', 'Col', 'Captain', 'Capt',
         'Commander', 'Comdr', 'Cmdr', 'Major', 'Maj', 'Lieutenant', 'Lt', 'Sergeant', 'Sgt', 'Corporal', 'Cpl', 'Private', 'Pvt',
         'Seaman', 'Specialist', 'Ensign', 'Airman', 'Dr', 'Doctor', 'Professor', 'Prof', 'Judge', 'Justice', 'Governor', 'Gov',
         'Mayor', 'Father', 'Rabbi', 'Bishop', 'Reverend', 'Rev', 'Director', 'Commissioner', 'Attorney', 'Agent', 'Chief', 'Witness',
         'Deputy', 'Administrator', 'Chaplain', 'Brigadier', 'President', 'Premier', 'Minister', 'Chancellor', 'King', 'Prince'}
FUZZ_T = ('secretary', 'general', 'admiral', 'ambassador', 'commander', 'colonel', 'lieutenant')
_JUNK = r"[ \t\"'“”‘’\-–—.,:;*_|~]*"
OCRLAB = re.compile(r"^" + _JUNK + r"(?P<lab>(?P<t>Vice[ \t]+President(?:-elect)?|(?:Prime|Foreign)[ \t]+Minister|(?:(?:Under|Assistant|Deputy|Acting|Vice|"
                    r"Lieutenant|Brigadier|Major|Staff|Gunnery|Master|Lance|Petty|Warrant|Chief|Rear|Lt\.)[ \t]+)?[A-Za-z][a-z]{1,12})\.?(?:[ \t]+|(?=[A-Z]{3}))"
                    r"(?P<n>(?:Mc|Mac|O'|De|Di|La|Du)?[A-Z][A-Za-z0-9&'`~^\-]{1,14})[ \t]*(?P<br>[\[(][ \t]*[a-z][a-z ]{3,20}[\])])?[ \t]?(?P<p>[.,:])\s+)"
                    r"(?=[A-Z\"'\u201c(\[])", re.M)
MIDLAB = re.compile(r"(?<=[.?!:;\"'\u201d)\]] )(?P<lab>(?P<t>Senator|Representative|Chairman|Mr|Mrs|Ms|Secretary|General|Admiral|Ambassador|Dr)\.?[ \t]+"
                    r"(?P<n>(?:Mc|Mac|O')?[A-Z][A-Z0-9&'\-]{3,15}(?:[ \t]+of[ \t]+[A-Z][a-z]+(?:[ \t][A-Z][a-z]+)?)?)\.\s+)(?=[A-Z\"'\u201c])")
MIDCHAIR = re.compile(r"(?<=[.?!\"'”] )The (?:CHAIRMAN|CHAIRWOMAN)\.\s+(?=[A-Z\"'“])")
GCHAIR = re.compile(r"^" + _JUNK + r"(?:\d{1,3}[ \t]+)?The[ \t]+(?P<n>[CG][A-Za-z&'\-]{1,9}(?: [A-Za-z&'\-]{1,6})?)[ \t]?[.,][ \t]+(?=[A-Z\"'\u201c])", re.M)
INSERT2 = re.compile(r"[\[(]\s*(?:(?:The\s+)?prepared\s+statement\s+of|From\s+the|Following\s+(?:is|are)|The\s+following)\b[^\[\]()]{0,200}[\])]", re.I)
BRACKET_RESUME = re.compile(r"continuing|presiding|resuming|in the chair", re.I)


def title_kind(t):
    t = t.strip()
    if re.match(r"(?:Vice\s+President|Prime\s+Minister|Foreign\s+Minister)", t): return 'witness'
    t0 = t.split()[-1].rstrip('.')
    if t0 in MEMBER_T: return 'member'
    if t0 in WIT_T or t.split()[0] in ('Under', 'Assistant', 'Deputy', 'Lieutenant', 'Brigadier', 'Rear'): return 'witness'
    tl = t0.lower()
    if len(tl) >= 5 and max(difflib.SequenceMatcher(None, tl, f).ratio() for f in FUZZ_T) >= 0.78: return 'witness'
    return None


def caps_share(n):
    L = [c for c in re.sub(r"^(Mc|Mac|O')", '', n) if c.isalpha()]
    return sum(c.isupper() for c in L) / len(L) if L else 0


def best_ratio(n, pool):
    """Best and second-best OCR-normalised similarity of label surname n to the names in pool."""
    return _best_ratio(n, frozenset(pool))


@functools.lru_cache(maxsize=200000)
def _best_ratio(n, pool):
    cls = canon_label(n)
    sc = sorted(((max(difflib.SequenceMatcher(None, cl, canon(c)).ratio() for cl in cls), c) for c in pool if c), reverse=True)
    return (sc[0] if sc else (0, '')), (sc[1][0] if len(sc) > 1 else 0)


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
    # v2.4: OCR-tolerant labels (witness labels with damaged names, garbled chair labels, labels run into the line before)
    wit = witness_surnames(text)
    wlab = []                                   # (position, surname) of witness-title labels
    for m in BOUND.finditer(text):
        if not m.group('n'): continue
        t0 = m.group('lab')[:m.start('n') - m.start('lab')].strip()
        if t0 and title_kind(t0) == 'witness' and capsish(m.group('n')): wlab.append((m.start('lab'), m.group('n')))
    wnames = {w for _, w in wlab} | wit
    wlow = {canon(w) for w in wnames}
    spans = sorted((a, b) for a, b, _, _ in marks)
    sa = [a for a, _ in spans]
    def covered(pos):
        i = bisect.bisect_right(sa, pos + 3) - 1
        return i >= 0 and spans[i][1] >= pos - 1 and spans[i][0] <= pos + 3
    new = []
    for m in OCRLAB.finditer(text):
        pos, t, n = m.start('lab'), m.group('t'), m.group('n')
        if covered(pos): continue
        kind = title_kind(t)
        if kind is None: continue
        mark_ok = garbled(n) or caps_share(n) >= 0.6 or bool(re.search(r"[0-9&`~^]", n))
        if m.group('p') == ',' and not mark_ok: continue
        if kind == 'witness':
            if not mark_ok:
                # a normal-case name: must be (close to) a witness named in this volume; if spelled cleanly it must also
                # follow a finished sentence (wrapped mentions like "according to\nAmbassador Bennett. They" do not)
                if len(n) < 4 or not wnames: continue
                (sc, _), _ = best_ratio(n, wnames)
                if sc < 0.5: continue
                exact = canon(n) in wlow
                if re.fullmatch(r"(?:Mc|Mac|O')?[A-Z][a-z'\-]+", n) and (exact or sc < 0.6):
                    prev = text[max(0, pos - 300):pos].rstrip()
                    pl = prev[prev.rfind('\n') + 1:]
                    if not (re.search(r"[.?!:;\-\u2014_\"'\u201d)\]]$", prev) or capsline(pl)) or re.search(r"\b(?:Mr|Mrs|Dr|Gen|Adm|Sen)\.$", prev): continue
            new.append((pos, m.end('lab'), 'BOUNDARY', '')); wlab.append((pos, n))
        else:
            if not (mark_ok or m.group('br')): continue
            nm = re.sub(r"[^A-Za-z'\-]", "", n)
            if len(nm) < 3 or nm.upper() in {x.upper() for x in NOT_NAMES}: continue
            t0 = t.split()[-1]
            new.append((pos, m.end('lab'), t0, nm))
    for m in GCHAIR.finditer(text):
        pos, n = m.start('n') - 4, m.group('n')
        if covered(m.start()) or covered(pos): continue
        if caps_share(n) >= 0.4 and (difflib.SequenceMatcher(None, canon(n), 'chairman').ratio() >= 0.55
                                     or (n[:2].upper() in ('CH', 'CA', 'GH') and caps_share(n) >= 0.5)):
            new.append((m.start(), m.end(), 'The Chairman', ''))
    for m in MIDLAB.finditer(text):
        pos, t, n = m.start('lab'), m.group('t'), m.group('n')
        if covered(pos) or caps_share(n) < 0.8: continue
        if n.split()[0].upper() in {x.upper() for x in NOT_NAMES} | {'PRESIDENT', 'SPEAKER', 'CHAIRMAN'}: continue
        if t in MEMBER_T:
            new.append((pos, m.end('lab'), t, re.sub(r"[^A-Za-z'\- ]", "", n)))
        else:
            new.append((pos, m.end('lab'), 'BOUNDARY', '')); wlab.append((pos, n))
    for m in MIDCHAIR.finditer(text):
        if not covered(m.start()): new.append((m.start(), m.end(), 'The Chairman', ''))
    if new: marks = sorted(set(marks + new))
    global LAST_MARKS; LAST_MARKS = marks   # for checks
    wnames = {w for _, w in wlab} | wit
    wpos = sorted((p, canon(w)) for p, w in wlab)
    mem_pos = sorted((a, canon(re.sub(r"\s+of\s+.*$", "", nm).split()[-1])) for a, _, t, nm in marks
                     if t not in ('BOUNDARY', 'The Chairman') and nm)
    sit_counts, sit_close = {}, {}
    ff = [m.start() for m in re.finditer('\f', text)]
    sess, sess_src = sessions(text, date)
    sess_pos = [p for p, _ in sess]
    titles = sitting_titles(text, sess)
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
        for mi in INSERT2.finditer(body):   # v2.4
            if sur0 and sur0 in mi.group(0).lower(): continue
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
        k = bisect.bisect_right(sess_pos, s_) - 1
        lo_s = sess_pos[k] if k >= 0 else 0; hi_s = sess_pos[k + 1] if 0 <= k + 1 < len(sess_pos) else len(text)
        if t != 'The Chairman' and sur0:   # v2.4: a witness's label printed with a member title ("Senator McNAMARA.")
            cs = canon(sur0)
            if k not in sit_counts:
                lo_i, hi_i = bisect.bisect_left(wpos, (lo_s, '')), bisect.bisect_left(wpos, (hi_s, ''))
                lo_j, hi_j = bisect.bisect_left(mem_pos, (lo_s, '')), bisect.bisect_left(mem_pos, (hi_s, ''))
                sit_counts[k] = (collections.Counter(c for _, c in wpos[lo_i:hi_i]), collections.Counter(c for _, c in mem_pos[lo_j:hi_j]))
            cw, cm = sit_counts[k]
            if (k, cs) not in sit_close:
                close = lambda c: c == cs or (len(cs) >= 4 and difflib.SequenceMatcher(None, c, cs).ratio() >= 0.85)
                sit_close[(k, cs)] = (sum(v for c, v in cw.items() if close(c)), sum(v for c, v in cm.items() if close(c)))
            n_w, n_m = sit_close[(k, cs)]
            if n_w and n_w >= n_m: continue
        if i > 0:
            ps, pe = marks[i - 1][0], marks[i - 1][1]
            prev_label, prev_text = text[ps:pe].strip(), text[pe:s_].strip()[-1500:]
        else:
            prev_label, prev_text = '', text[max(0, s_ - 1500):s_].strip()
        sdate, ssrc = (sess[k][1].isoformat(), sess_src) if k >= 0 else (date, 'published')
        stitle = titles[k] if k >= 0 else ''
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
    # v2.4: unresolved member labels -> members who speak elsewhere in this volume (looser OCR cutoff), or witnesses
    speakers = {}
    for (sur, chm), ics in C.resolved.items():
        if len(ics) == 1: speakers.setdefault(chm, {})[sur] = next(iter(ics))
    keep = []
    for r in rows:
        if r['icpsr'] == '' and r['label_title'] in ('Senator', 'Senators', 'Representative', 'Congressman', 'Congresswoman', 'Chairman', 'Chairwoman') \
                and r['match_method'] in ('none', 'ambiguous'):
            nm = re.sub(r"\s+of\s+.*$", "", r['label'].split(' ', 1)[-1]).split()[-1]
            sp = speakers.get(r['chamber'] or ch, {})
            ini = re.sub(r"^(Mc|Mac|O')", '', nm)[:1].lower()
            same = [x for x in sp if re.sub(r"^(mc|mac|o')", '', x)[:1] == ini]
            (sc, sbest), sc2 = best_ratio(nm, same) if same else ((0, ''), 0)
            if not same and sp:                       # initial damaged too: only a close match
                (sc, sbest), sc2 = best_ratio(nm, sp.keys())
                if sc < 0.75: sc = 0
            (wsc, _), _ = best_ratio(nm, wnames) if wnames else ((0, ''), 0)
            if wsc >= 0.6 and wsc >= sc:
                continue                                                  # a witness ("Senator DuLLEs")
            if not (sc >= 0.5 and sc - sc2 >= 0.12):
                # OCR rarely damages the capital initial: among speakers with the same initial, score similarity plus
                # the share of the label's capitals found in order in the surname ("GmLErm" -> GiLLEtte)
                caps = [c.lower() for c in nm[1:] if c.isupper()]
                def subseq(a, b):
                    it = iter(b); return sum(1 for c in a if c in it)
                cand = []
                for sname in sp:
                    if re.sub(r"^(mc|mac|o')", '', sname)[:1] != ini: continue
                    rr = max(difflib.SequenceMatcher(None, cl, canon(sname)).ratio() for cl in canon_label(nm))
                    cf = subseq(caps, sname[1:]) / len(caps) if caps else 0
                    cand.append((0.5 * rr + 0.5 * cf if caps else rr, rr, sname))
                cand.sort(reverse=True)
                if cand and cand[0][1] >= 0.34 and cand[0][0] >= 0.4 and (len(cand) == 1 or cand[0][0] - cand[1][0] >= 0.1) and wsc < 0.6:
                    sc, sbest, sc2 = cand[0][0], cand[0][2], 0
            if sc >= 0.5 and sc - sc2 >= 0.12:
                ic = sp[sbest]; chm = r['chamber'] or ch
                x = C.pool if chm == ch else pool_for(cg, chm)
                x = x[x.icpsr == ic].iloc[0]
                r.update(icpsr=ic, lawmaker_matched=x.display, party=x.party, state=x.state_abbrev, chamber=x.chamber,
                         match_method='ocr_fuzzy_speaker', match_note=f'{nm}~{sbest}:{sc:.2f}')
        keep.append(r)
    rows = keep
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
