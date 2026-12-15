"""House committee documents posted the day of a hearing (congress.gov committee-meeting API -> House Committee
Repository files on docs.house.gov). Two kinds, both attributable without a model:

  * member statements  (meetingDocuments whose documentType/name says "Member Statement" / "Opening Statement")
      -> ONE doc per file, attributed to the one House member whose surname (+ "Chairman/Ranking Member" etc.)
         appears in the document name/description, among members serving that day (unique match only).
      source 'cmte', doc_id 'cmte:<eventId>:<file name>', doc_type 'Statements in Committee Hearings'
  * hearing transcripts (documentType/name says "Transcript")
      -> member turns parsed with cc.hearings.turns() (GPO-style "Mr. X." heads), one doc per turn >= 100 chars.
      source 'cmte', doc_id 'cmte:<eventId>:<file>:<turn>', doc_type 'Committee hearing remarks (transcript)'
Senate committee meetings carry neither (probe, 15 Dec 2026), so this is House only.

GovInfo's printed copy of the same hearing (cc/hearings.py, source chrg) arrives months later; the weekly appender
dedupes copies (5-gram containment within 3 days, same speaker), and the printed copy is the better text.
Dated by the meeting date. Incremental by the meeting list's updateDate (state cmte_last_update).
PDF text: pypdf (pip install pypdf into the venv); files that are scans with no text are skipped and logged.
"""
import io, re, logging, datetime as dt
from .util import Http, log, now_iso, strip_html
from .bills import Api
from . import db, hearings as H

START_DEFAULT = "2026-11-20T00:00:00Z"
STMT_RE = re.compile(r"member statement|opening statement|statement of (?:chair|ranking|rep|the hon|hon)|"
                     r"(?:chairman|chairwoman|chair|ranking member)\b.*statement", re.I)
TRANSCRIPT_RE = re.compile(r"transcript", re.I)
TITLE_HON = r"(?:Chairman|Chairwoman|Chair|Ranking Member|Vice Chair(?:man)?|Rep\.|Representative|Congressman|Congresswoman|Hon\.|Mr\.|Ms\.|Mrs\.|Dr\.)"


def pdf_text(content):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise SystemExit("cmte: pypdf missing: .venv/bin/pip install pypdf")
    try:
        rd = PdfReader(io.BytesIO(content))
        return "\n".join((p.extract_text() or "") for p in rd.pages)
    except Exception as e:
        log.info("cmte: unreadable pdf (%s)", str(e)[:80])
        return ""


def fetch_text(h, url):
    r = h.get(url)
    if r is None:
        return ""
    ct = (r.headers.get("content-type") or "").lower()
    if "pdf" in ct or url.lower().endswith(".pdf"):
        return pdf_text(r.content)
    return strip_html(r.text)


def who(name, roster):
    """Unique House member named in a document title like 'Chairman Mast Opening Statement'."""
    cands = set()
    for m in re.finditer(rf"{TITLE_HON}\s+(?P<n>{H.NAME})", name):
        bg = roster.find(m.group("n"))
        if bg:
            cands.add(bg)
    if not cands:                                   # bare surname anywhere in the title
        for tok in re.findall(r"[A-Z][A-Za-z'\-]+(?: [A-Z][A-Za-z'\-]+)?", name):
            k = H._up(tok)
            pool = roster.mods.get(k) or roster.byname.get(k) or set()
            if len(pool) == 1:
                cands |= pool
    return next(iter(cands)) if len(cands) == 1 else None


def collect_meeting(api, h, url):
    j = api.get(url)
    cm = (j or {}).get("committeeMeeting") or {}
    if not cm:
        return 0
    ev = str(cm.get("eventId") or url.rstrip("/").split("/")[-1].split("?")[0])
    date = (cm.get("date") or "")[:10]
    if not date:
        return 0
    title = cm.get("title") or ""
    comms = [c.get("name") for c in cm.get("committees") or [] if c.get("name")]
    roster = H.Roster([], "House", [date])
    docs = []
    for d in (cm.get("meetingDocuments") or []):
        nm = f"{d.get('name') or ''} {d.get('description') or ''}".strip()
        typ = d.get("documentType") or ""
        url_d = d.get("url")
        if not url_d:
            continue
        fname = url_d.rstrip("/").split("/")[-1]
        meta = dict(event=ev, committees=comms, meeting_type=cm.get("type"), doc_name=nm, doc_type=typ,
                    file=url_d, chamber="House")
        if STMT_RE.search(typ) or STMT_RE.search(nm):
            bg = who(nm, roster)
            if not bg:
                log.info("cmte %s: statement not attributable: %s", ev, nm[:100])
                continue
            text = fetch_text(h, url_d).strip()
            if len(text) < 100:
                log.info("cmte %s: no text in %s", ev, fname)
                continue
            docs.append(dict(source="cmte", doc_id=f"cmte:{ev}:{fname}", bioguide=bg,
                             doc_type="Statements in Committee Hearings", date=date, date_time=None,
                             title=title, text=text, url=url_d, meta=meta))
        elif TRANSCRIPT_RE.search(typ) or TRANSCRIPT_RE.search(nm):
            text = fetch_text(h, url_d)
            if len(text) < 1000:
                log.info("cmte %s: no text in transcript %s", ev, fname)
                continue
            text = re.sub(r"(?m)^(?=(?:Mr|Ms|Mrs|Dr|Chairman|Chairwoman|The Chair)[a-z]*\.? [A-Z])", "    ", text)
            tt, st = H.turns(text, roster, [])
            for k, (bg, body, mk) in enumerate(tt):
                if len(body) < H.MIN_CHARS:
                    continue
                docs.append(dict(source="cmte", doc_id=f"cmte:{ev}:{fname}:{k:04d}", bioguide=bg,
                                 doc_type="Committee hearing remarks (transcript)", date=date, date_time=None,
                                 title=title, text=body, url=url_d, meta=dict(meta, turn=k, marker=mk, **st)))
    n = db.upsert_docs(docs, replace=True)
    if docs:
        log.info("cmte %s %s: %d docs (%d new) | %s", ev, date, len(docs), n, title[:70])
    return n


def collect(since=None, congress=119, limit=None):
    api, h = Api(), Http(min_delay=1.0, timeout=120)
    since = since or db.get_state("cmte_last_update") or START_DEFAULT
    until = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    items, offset = [], 0
    while True:
        j = api.get(f"/committee-meeting/{congress}/house", fromDateTime=since, toDateTime=until,
                    limit=250, offset=offset)
        if j is None:
            raise RuntimeError("congress.gov committee-meeting list failed")
        ms = j.get("committeeMeetings", [])
        items += ms
        if not ms or not (j.get("pagination") or {}).get("next"):
            break
        offset += len(ms)
    if limit:
        items = items[:limit]
    log.info("cmte: %d House meetings updated since %s", len(items), since)
    total = 0
    for m in items:
        try:
            total += collect_meeting(api, h, m["url"])
        except SystemExit:
            raise
        except Exception as e:
            log.warning("cmte: %s failed: %s", m.get("eventId"), str(e)[:150])
    if not limit:
        db.set_state("cmte_last_update", until)
    return total
