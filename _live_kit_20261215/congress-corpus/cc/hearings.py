"""Committee hearings, printed (GovInfo CHRG), as they are published -> one document per member TURN.

GovInfo prints a hearing months after it is held (often 3-12 months). So this collector does not walk
hearing dates; it walks GovInfo's lastModified feed (/collections/CHRG/<since>) and takes every package
that appeared or changed since the last run, whatever its held date. The row date is the HELD date
(MODS <heldDate>), and documents.fetched_at says when we got it. The weekly builder therefore has to pick
hearings up by fetched_at, not by date (see BUILDER_NOTES.md), or a hearing held in October and printed
in March would never enter.

Attribution (deterministic, no model):
  - markers are the GPO turn heads at the start of a paragraph: "    Mr. Meeks.", "    Senator Risch.",
    "    Chairman Mast.", "    Ranking Member Shaheen.", "    Mr. Smith of New Jersey.", "    The Chairman."
  - a named marker maps to a bioguide via (1) the package's MODS congMember list (committee members), then
    (2) members of that chamber serving on the held date (terms table), by surname (+ state for "of X").
    Mr./Ms./Mrs./Dr. markers that match no member, or that match a listed witness's surname, are witnesses
    and are skipped; Secretary/Ambassador/General/Admiral/... markers are always witnesses.
  - "The Chairman." / "The Chair." / "The Chairwoman." go to the presiding member, read from the
    "Hon. X (chairman of the ...) presiding" line, updated by "Mr. X [presiding]." markers.
  - inserted material is cut: a turn ends at "[Whereupon", at an APPENDIX / MATERIAL SUBMITTED heading,
    and at "[The prepared statement of ... follows:]" unless that statement is the speaker's own.
Grain: one row per member turn of >= MIN_CHARS characters (the turn rule of the final files).

  source 'chrg', doc_id '<packageId>:<turn no>', doc_type 'Committee hearing remarks (transcript)'
"""
import re, html, logging, unicodedata, datetime as dt
from lxml import etree
from .util import Http, now_iso, log
from .apikeys import govinfo_key
from . import db

API = "https://api.govinfo.gov"
DOC_TYPE = "Committee hearing remarks (transcript)"
MIN_CHARS = 100
MIN_CONGRESS = 118     # GovInfo re-touches old scanned hearings in bulk (50k packages in Nov 2026); only modern ones have htm
START_DEFAULT = "2026-12-05T00:00:00Z"   # the release's CHRG harvest ran 9 Dec 2026; overlap, appender dedupes

STATES = {"Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
          "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID",
          "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
          "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
          "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
          "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
          "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
          "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX",
          "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "West Virginia": "WV",
          "Wisconsin": "WI", "Wyoming": "WY"}

MEMBER_HON = r"Mr\.|Ms\.|Mrs\.|Miss|Dr\.|Senator|Representative|Congressman|Congresswoman|Chairman|Chairwoman|Chair|Vice Chairman|Vice Chair|Ranking Member|Co-Chairman|Co-Chair|Leader"
WITNESS_HON = r"Secretary|Under Secretary|Assistant Secretary|Deputy Secretary|Ambassador|General|Admiral|Lieutenant General|Major General|Vice Admiral|Colonel|Commissioner|Director|Administrator|Judge|Justice|Governor|Mayor|Professor|Hon\.|Mister"
NAME = r"(?:Mc|Mac|De|Di|La|Le|Van |Von |O')?[A-Z][A-Za-z'\-]+(?:[ \-](?:Mc|De|La|Van |Von )?[A-Z][A-Za-z'\-]+){0,2}"
MARK_RE = re.compile(
    rf"^ {{3,5}}(?:(?P<the>The (?:Acting )?(?:Chairman|Chairwoman|Chair|CHAIRMAN|CHAIR|Presiding Officer))"
    rf"|(?P<hon>{MEMBER_HON}|{WITNESS_HON}) (?P<name>{NAME})(?: of (?P<st>[A-Z][a-z]+(?: [A-Z][a-z]+)?))?"
    rf"|(?P<bare>[A-Z][a-z]+ [A-Z][A-Za-z'\-]+))"
    rf"(?P<pres> \[presiding\])?\.(?= |\n|$)", re.M)
PRESIDING_RE = re.compile(r"(?:Hon\.|Senator|Representative|Chairman|Chairwoman|Chair) (?P<n>[A-Z][\w.'\- ]+?),? \(?(?:the )?(?:chairman|chairwoman|chair|vice chair\w*|acting chair\w*|ranking member)\b[^)]{0,160}?\)?,?\s+presiding")
PRESIDING2_RE = re.compile(r"(?:Hon\.|Senator|Representative|Chairman|Chairwoman|Chair) (?P<n>[A-Z][\w.'\- ]+?),?\s+presiding")
ST = r"(?:[A-Z]{2}|[A-Z][a-z]+(?: [A-Z][a-z]+)?)"
HEADER_CHAIR_RE = re.compile(rf"^\s*(?P<n>[A-Z][A-Za-z.'\- ]+?)(?:, (?:Jr\.|Sr\.|II|III))?, (?P<st>{ST}),? (?:Chairman|Chairwoman|Chair)\b", re.M)
HEADER_MEMBER_RE = re.compile(rf"(?:^|\s{{2,}})(?P<n>[A-Z][A-Za-z.'\- ]{{2,40}}?)(?:, (?:Jr\.|Sr\.|II|III))?, (?P<st>{ST})(?=,|\s{{2,}}|\s*$)", re.M)
SUFFIX_RE = re.compile(r",?\s+(?:Jr|Sr|II|III|IV)\.?$")
CUT_RE = re.compile(r"^\s*(?:STATEMENT OF |OPENING STATEMENT OF |PREPARED STATEMENT OF |HON\. [A-Z]{2,})|^ {3,5}\[(?:Whereupon|The prepared statement|The information|The material|Additional material|The letter|The article|The report|Questions? )|^\s*A ?P ?P ?E ?N ?D ?I ?X\s*$|^\s*MATERIAL SUBMITTED FOR THE (?:HEARING )?RECORD", re.M)
OWN_STMT_RE = re.compile(r"\[The prepared statement of (?:(?:" + MEMBER_HON + r") )?(?P<n>[A-Z][\w.'\- ]+?)(?: follows| is| appears)", re.I)


def _up(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()     # Luján -> LUJAN
    return re.sub(r"[^A-Z ]", "", s.upper().replace("-", " ")).strip()


class Roster:
    """surname -> bioguides for one hearing: MODS members first, then the chamber on the held date."""

    def __init__(self, mods_bgs, chamber, held):
        """held: one date or a list of held dates (multi-day prints): members serving on ANY of them."""
        c = db.connect()
        held = sorted(held) if isinstance(held, (list, tuple)) else [held]
        h0, h1 = held[0], held[-1]
        self.byname, self.mods = {}, {}
        rows = c.execute("""SELECT DISTINCT m.bioguide, m.last, t.state FROM terms t JOIN members m USING(bioguide)
                            WHERE t.chamber=? AND t.start<=? AND t.end>=?""", (chamber, h1, h0)).fetchall() \
            if chamber in ("House", "Senate") else \
            c.execute("""SELECT DISTINCT m.bioguide, m.last, t.state FROM terms t JOIN members m USING(bioguide)
                         WHERE t.start<=? AND t.end>=?""", (h1, h0)).fetchall()
        self.state = {}
        for bg, last, st in rows:
            if not last:
                continue
            self.byname.setdefault(_up(last), set()).add(bg)
            self.state[bg] = st
        for bg in mods_bgs:
            r = c.execute("SELECT last FROM members WHERE bioguide=?", (bg,)).fetchone()
            if r and r[0]:
                self.mods.setdefault(_up(r[0]), set()).add(bg)
                st = c.execute("SELECT state FROM terms WHERE bioguide=? ORDER BY start DESC LIMIT 1", (bg,)).fetchone()
                if st:
                    self.state.setdefault(bg, st[0])

    def add_header(self, hdr):
        """No MODS member list: take the committee/subcommittee roster printed at the top of the hearing
        ("BRUCE WESTERMAN, AR, Chairman  ...  Pablo Jose Hernandez, PR") as the committee pool."""
        if self.mods:
            return 0
        n = 0
        for m in HEADER_MEMBER_RE.finditer(hdr):
            nm = SUFFIX_RE.sub("", m.group("n").strip())
            toks = _up(nm).split()
            if not toks:
                continue
            code = STATES.get(m.group("st"), m.group("st"))
            for k in (" ".join(toks[1:]), toks[-1]):
                cand = {b for b in self.byname.get(k, ()) if self.state.get(b) == code}
                if len(cand) == 1:
                    self.mods.setdefault(k, set()).update(cand)
                    n += 1
                    break
        return n

    def find(self, name, state=None):
        key = _up(name)
        keys = [key, key.split()[-1]] if " " in key else [key]
        for pool in (self.mods, self.byname):
            for k in keys:
                cand = set(pool.get(k, ()))
                if state:
                    code = STATES.get(state, state)
                    cand = {b for b in cand if self.state.get(b) == code} or (cand if len(cand) == 1 else set())
                if len(cand) == 1:
                    return next(iter(cand))
                if len(cand) > 1:
                    return None          # ambiguous surname: never guess
        return None


def parse_mods(xml):
    root = etree.fromstring(xml)
    held = sorted({e.text.strip() for e in root.iter("{*}heldDate") if e.text})
    bgs, wit = [], []
    for cm in root.iter("{*}congMember"):
        if cm.get("bioGuideId"):
            bgs.append(cm.get("bioGuideId"))
    for w in root.iter("{*}witness"):
        if w.text:
            wit.append(w.text.strip())
    comms = []
    for cc in root.iter("{*}congCommittee"):
        nm = next((n.text for n in cc.iter("{*}name") if n.text), None)
        if nm:
            comms.append(nm.strip())
    title = root.findtext(".//{*}titleInfo/{*}title") or ""
    return dict(held=held, bioguides=list(dict.fromkeys(bgs)), witnesses=wit,
                committees=list(dict.fromkeys(comms)), title=title.strip())


def clean(htm):
    m = re.search(r"<pre>(.*?)</pre>", htm, re.S | re.I)
    t = m.group(1) if m else htm
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    t = re.sub(r"\n?\[\[Page \d+\]\]\n?", "\n", t)
    return t.replace("\r", "")


def witness_surnames(witnesses):
    out = set()
    for w in witnesses:
        n = re.split(r",", w)[0]
        n = re.sub(r"^(?:Hon\.|The Honorable|Mr\.|Ms\.|Mrs\.|Dr\.|General|Admiral|Ambassador)\s+", "", n.strip())
        toks = [t for t in re.findall(r"[A-Za-z'\-]+", n) if t not in ("Jr", "Sr", "II", "III", "USA", "USN", "USAF", "USMC", "Ret")]
        if toks:
            out.add(_up(toks[-1]))
    return out


def turns(text, roster, witnesses):
    """-> list of (bioguide, turn_text, marker) for member turns, and stats."""
    head = re.sub(r"\s+", " ", text[:40000])
    body0 = re.search(r"met,? pursuant|met at \d|convened,? pursuant", text)
    hdr = text[:body0.start()] if body0 else text[:20000]
    n_hdr = roster.add_header(hdr)
    chair, chair_how = None, None
    for rx in (PRESIDING_RE, PRESIDING2_RE):
        m = rx.search(head)
        if m:
            chair = roster.find(SUFFIX_RE.sub("", m.group("n").strip()).split()[-1])
            if chair:
                chair_how = "presiding line"
                break
    if chair is None:                    # first named "Chairman X." / "Chair X." turn head
        for mk in MARK_RE.finditer(text):
            if mk.group("hon") in ("Chairman", "Chairwoman", "Chair", "Co-Chairman", "Co-Chair"):
                chair = roster.find(mk.group("name"), mk.group("st"))
                if chair:
                    chair_how = "Chairman X marker"
                    break
    if chair is None:                    # committee/subcommittee roster: the LAST "NAME, State, Chairman" before the body
        hits = list(HEADER_CHAIR_RE.finditer(hdr))
        if hits:
            chair = roster.find(SUFFIX_RE.sub("", hits[-1].group("n").strip()).split()[-1], hits[-1].group("st"))
            chair_how = "roster header" if chair else None
    wit = witness_surnames(witnesses)
    marks = list(MARK_RE.finditer(text))
    cuts = [x.start() for x in CUT_RE.finditer(text)]
    out, n_member, n_witness, n_unres = [], 0, 0, 0
    for i, mk in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = text[mk.end():end]
        bg = None
        if mk.group("the"):
            bg = chair
        elif mk.group("hon"):
            hon, name = mk.group("hon"), mk.group("name")
            if re.fullmatch(WITNESS_HON, hon):
                n_witness += 1
                continue
            if hon in ("Mr.", "Ms.", "Mrs.", "Miss", "Dr.") and _up(name).split()[-1] in wit and \
                    _up(name) not in roster.mods and _up(name).split()[-1] not in roster.mods:
                n_witness += 1
                continue
            bg = roster.find(name, mk.group("st"))
            if bg is None and hon in ("Mr.", "Ms.", "Mrs.", "Miss", "Dr."):
                n_witness += 1          # an unknown Mr./Ms. is a witness
                continue
        else:                           # bare "First Last." heads are witnesses in GPO prints
            n_witness += 1
            continue
        if mk.group("pres") and bg:
            chair = bg
        if bg is None:
            n_unres += 1
            continue
        # cut inserted material
        for cpos in cuts:
            if mk.end() <= cpos < end:
                seg = text[cpos:cpos + 300]
                own = OWN_STMT_RE.search(seg)
                if own and roster.find(own.group("n").split()[-1]) == bg:
                    continue            # the speaker's own prepared statement stays
                body = text[mk.end():cpos]
                break
        body = re.sub(r"[ \t]+", " ", body)
        body = re.sub(r"\n\s*\n+", "\n\n", body).strip()
        n_member += 1
        out.append((bg, body, mk.group(0).strip()))
    return out, dict(markers=len(marks), member_turns=n_member, witness_turns=n_witness,
                     unresolved=n_unres, chair=chair, chair_how=chair_how,
                     header_members=n_hdr)


PERMANENT = (400, 404, 410)


def collect_package(h, pid):
    """-> rows written; 0 for a package skipped for good (no htm / no held date); None on a transient failure."""
    r = h.get(f"{API}/packages/{pid}/mods", params={"api_key": govinfo_key()})
    if r is None:
        if h.last_status in PERMANENT:
            log.info("CHRG %s: no MODS (HTTP %s), skipped", pid, h.last_status)
            return 0
        return None
    meta = parse_mods(r.content)
    if not meta["held"]:
        log.info("CHRG %s: no heldDate, skipped", pid)
        return 0
    held = meta["held"][0]
    cls = pid.split("-")[1][3:7] if "-" in pid else ""
    chamber = {"hhrg": "House", "shrg": "Senate"}.get(cls, "Joint")
    r = h.get(f"{API}/packages/{pid}/htm", params={"api_key": govinfo_key()})
    if r is None:
        if h.last_status in PERMANENT:          # scanned print with no text rendition: skip, never halt the run
            log.info("CHRG %s: no htm (HTTP %s), skipped", pid, h.last_status)
            return 0
        return None
    text = clean(r.text)
    roster = Roster(meta["bioguides"], chamber, meta["held"])
    tt, stats = turns(text, roster, meta["witnesses"])
    docs = []
    for k, (bg, body, marker) in enumerate(tt):
        if len(body) < MIN_CHARS:
            continue
        docs.append(dict(source="chrg", doc_id=f"{pid}:{k:04d}", bioguide=bg, doc_type=DOC_TYPE, date=held,
                         date_time=None, title=meta["title"], text=body,
                         url=f"https://www.govinfo.gov/app/details/{pid}",
                         meta=dict(package=pid, turn=k, marker=marker, held_dates=meta["held"],
                                   chamber=chamber, committees=meta["committees"], **stats)))
    n = db.upsert_docs(docs, replace=True)
    log.info("CHRG %s (%s, held %s): %d markers, %d member turns, %d kept, %d witness, %d unresolved",
             pid, chamber, held, stats["markers"], stats["member_turns"], len(docs), stats["witness_turns"],
             stats["unresolved"])
    return n


def congress_of(pid):
    m = re.match(r"CHRG-(\d+)", pid)
    return int(m.group(1)) if m else 0


def list_new(h, since, congress=None):
    url = f"{API}/collections/CHRG/{since}"
    params = {"pageSize": 1000, "offsetMark": "*", "api_key": govinfo_key()}
    if congress:
        params["congress"] = congress
    out = []
    while url:
        r = h.get(url, params=params)
        if r is None:
            raise RuntimeError("GovInfo CHRG collection call failed")
        j = r.json()
        out += [(p["packageId"], p.get("lastModified")) for p in j.get("packages", [])]
        url, params = j.get("nextPage"), {"api_key": govinfo_key()}
    return sorted(out, key=lambda x: x[1] or "")


def collect(since=None, congress=None, packages=None, limit=None, min_congress=MIN_CONGRESS):
    h = Http(min_delay=0.3, timeout=120)
    if packages:
        todo = [(p, None) for p in packages]
    else:
        since = since or db.get_state("chrg_last_modified") or START_DEFAULT
        allp = list_new(h, since, congress)
        todo = [t for t in allp if congress_of(t[0]) >= min_congress]
        log.info("CHRG: %d packages modified since %s, %d from the %dth Congress on",
                 len(allp), since, len(todo), min_congress)
        if allp and not todo:                # all old: still move the cursor past them
            db.set_state("chrg_last_modified", allp[-1][1])
    if limit:
        todo = todo[:limit]
    log.info("CHRG: %d packages modified since %s", len(todo), since)
    total, failed = 0, False
    for pid, lm in todo:
        n = collect_package(h, pid)
        if n is None:
            log.warning("CHRG %s failed (HTTP %s); stopping this run (will resume here)", pid, h.last_status)
            failed = True
            break
        total += n
        if lm:
            db.set_state("chrg_last_modified", lm)
    if not failed and not packages and not limit and allp:
        db.set_state("chrg_last_modified", allp[-1][1])      # also step past the skipped old packages
    return total
