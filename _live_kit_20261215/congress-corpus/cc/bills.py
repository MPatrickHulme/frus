"""Bills and resolutions + sponsors/cosponsors from the congress.gov API (api.congress.gov/v3).

Grain (same as the ProQuest bills in the final files): ONE document per bill x member, for the sponsor and
for every cosponsor. All rows of a bill carry the same text, so the coder can label the bill once and copy
the label to every signer (codebook: "coded once, labels copied to every sponsor, cosponsor or signer").

  source    'bills'
  doc_id    '<congress>-<type><number>:<bioguide>'            e.g. '119-hjres12:M001199'
  doc_type  'Bill or resolution introduced in Congress (text)'                 when bill text is held
            'Bill or resolution introduced in Congress (official summary only)' when only CRS summary/title
  date      sponsor and original cosponsors: introducedDate; later cosponsors: their sponsorshipDate
            (the day that member signed on, which is the date of their position)
  title     the bill's title
  text      "<TYPE NUM>: <title>\n\n[SUMMARY]\n<latest CRS summary>\n\n[BILL TEXT]\n<introduced text>"
            The weekly builder term-matches only the part before "[BILL TEXT]" (see BUILDER_NOTES.md), so an
            omnibus bill (NDAA, approps) does not enter a crisis on one passing mention deep in its text.
  meta      role (sponsor/cosponsor), original, withdrawn date, policy area, latest action, text version...

Incremental: bills whose updateDate moved since the last run (state key bills_last_update). Each bill's
detail, summary, text and cosponsor list are re-read only when needed (table bill_state remembers the
last update, cosponsor count, summary and text version per bill). A rerun is idempotent (INSERT OR
REPLACE on documents for the bill's rows, so a new summary/text version refreshes every signer's row).

Rate: the api.data.gov key allows 5,000 requests/hour; we pace at 1.0 s per call (3,600/h max) so CREC on the same key keeps headroom.
"""
import re, json, logging, datetime as dt
from .util import Http, now_iso, log, strip_html
from .apikeys import congress_key, govinfo_key
from . import db

API = "https://api.congress.gov/v3"
GOVINFO = "https://api.govinfo.gov"
TYPES = ("hr", "s", "hjres", "sjres", "hconres", "sconres", "hres", "sres")
LABEL = {"hr": "H.R.", "s": "S.", "hjres": "H.J.Res.", "sjres": "S.J.Res.", "hconres": "H.Con.Res.",
         "sconres": "S.Con.Res.", "hres": "H.Res.", "sres": "S.Res."}
SLUG = {"hr": "house-bill", "s": "senate-bill", "hjres": "house-joint-resolution", "sjres": "senate-joint-resolution",
        "hconres": "house-concurrent-resolution", "sconres": "senate-concurrent-resolution",
        "hres": "house-resolution", "sres": "senate-resolution"}
DT_TEXT = "Bill or resolution introduced in Congress (text)"
DT_SUMM = "Bill or resolution introduced in Congress (official summary only)"
MAX_TEXT = 400_000          # chars kept of one text version (NDAA-size bills run to millions)
START_DEFAULT = "2026-11-20T00:00:00Z"   # live-collection era start (Quorum rows end 20 Nov 2026)

STATE_SQL = """CREATE TABLE IF NOT EXISTS bill_state(
  bill TEXT PRIMARY KEY, congress INTEGER, type TEXT, number TEXT, update_date TEXT,
  n_cosponsors INTEGER, summary_ver TEXT, text_ver TEXT, n_docs INTEGER, checked_at TEXT)"""


class Api:
    def __init__(self, delay=1.0):
        self.h = Http(min_delay=delay, timeout=90)
        self.calls = 0

    def get(self, path_or_url, **params):
        url = path_or_url if path_or_url.startswith("http") else API + path_or_url
        params = {k: v for k, v in params.items() if v is not None}
        params.setdefault("format", "json")
        params["api_key"] = congress_key()
        self.calls += 1
        r = self.h.get(url, params=params)
        return r.json() if r is not None else None


def bill_key(congress, typ, num):
    return f"{congress}-{typ.lower()}{num}"


def list_updated(api, since, until=None, congress=None):
    """Bills whose updateDate falls in [since, until]; -> list of (congress, type, number, updateDate)."""
    path = f"/bill/{congress}" if congress else "/bill"
    out, offset = [], 0
    while True:
        j = api.get(path, fromDateTime=since, toDateTime=until, sort="updateDate asc", limit=250, offset=offset)
        if j is None:
            raise RuntimeError("congress.gov bill list failed (key? rate limit?)")
        bills = j.get("bills", [])
        for b in bills:
            out.append((int(b["congress"]), b["type"].lower(), str(b["number"]),
                        b.get("updateDateIncludingText") or b.get("updateDate")))
        if not bills or not (j.get("pagination") or {}).get("next"):
            break
        offset += len(bills)
    return out


def _all_pages(api, path, key):
    out, offset = [], 0
    while True:
        j = api.get(path, limit=250, offset=offset)
        if j is None:
            return None
        items = j.get(key, [])
        out += items
        if not items or not (j.get("pagination") or {}).get("next"):
            return out
        offset += len(items)


def latest_summary(api, base):
    s = _all_pages(api, f"{base}/summaries", "summaries")
    if not s:
        return None, None
    s = sorted(s, key=lambda x: (x.get("actionDate") or "", x.get("updateDate") or ""))[-1]
    return strip_html(s.get("text") or ""), f"{s.get('versionCode')}|{s.get('actionDate')}"


def first_text(api, base, http_gi):
    """Text of the EARLIEST version (as introduced): the signers' own words. -> (text, version_label, url)"""
    v = _all_pages(api, f"{base}/text", "textVersions")
    if not v:
        return None, None, None
    v = [x for x in v if x.get("formats")]
    if not v:
        return None, None, None
    v = sorted(v, key=lambda x: x.get("date") or "9999")[0]
    url = next((f["url"] for f in v["formats"] if f.get("type") == "Formatted Text"), None)
    if not url:
        return None, v.get("type"), None
    pkg = url.rsplit("/", 1)[-1].rsplit(".", 1)[0]          # BILLS-119hr1234ih
    r = None
    if pkg.startswith("BILLS-"):                              # GovInfo copy: same text, keyed API, no WAF
        r = http_gi.get(f"{GOVINFO}/packages/{pkg}/htm", params={"api_key": govinfo_key()})
    if r is None:
        r = http_gi.get(url)
    if r is None:
        return None, v.get("type"), url
    t = r.text
    m = re.search(r"<pre>(.*?)</pre>", t, re.S | re.I)
    t = strip_html(m.group(1) if m else t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    return t[:MAX_TEXT], f"{v.get('type')}|{v.get('date')}", url


def collect_bill(api, http_gi, congress, typ, num, upd, force=False):
    c = db.connect()
    bk = bill_key(congress, typ, num)
    st = c.execute("SELECT * FROM bill_state WHERE bill=?", (bk,)).fetchone()
    if st and st["update_date"] == upd and not force:
        return 0
    base = f"/bill/{congress}/{typ}/{num}"
    j = api.get(base)
    if j is None or "bill" not in j:
        log.warning("bills: no detail for %s", bk)
        return 0
    b = j["bill"]
    intro = b.get("introducedDate")
    n_cos = int(((b.get("cosponsors") or {}).get("countIncludingWithdrawnCosponsors")
                 or (b.get("cosponsors") or {}).get("count") or 0))
    # summary / text only when the bill's text-including update moved (or first sight)
    summ, sver = latest_summary(api, base) if (b.get("summaries") or {}).get("count") else (None, None)
    old_text = None
    if st and st["text_ver"]:
        r0 = c.execute("SELECT text FROM documents WHERE source='bills' AND doc_id LIKE ? AND doc_type=? LIMIT 1",
                       (bk + ":%", DT_TEXT)).fetchone()
        old_text = r0[0] if r0 else None
    text = tver = turl = None
    if (b.get("textVersions") or {}).get("count"):
        if old_text and "[BILL TEXT]\n" in old_text and st["text_ver"]:
            text, tver = old_text.split("[BILL TEXT]\n", 1)[1], st["text_ver"]   # introduced text never changes
        else:
            text, tver, turl = first_text(api, base, http_gi)
    signers = []
    for s in b.get("sponsors") or []:
        signers.append(dict(bioguide=s.get("bioguideId"), role="sponsor", original=True, date=intro,
                            withdrawn=None, name=s.get("fullName")))
    if n_cos:
        cos = _all_pages(api, f"{base}/cosponsors", "cosponsors") or []
        for s in cos:
            orig = bool(s.get("isOriginalCosponsor"))
            signers.append(dict(bioguide=s.get("bioguideId"), role="cosponsor", original=orig,
                                date=intro if orig else (s.get("sponsorshipDate") or intro),
                                withdrawn=s.get("sponsorshipWithdrawnDate"), name=s.get("fullName")))
    label = f"{LABEL.get(typ, typ.upper())} {num}"
    title = b.get("title") or ""
    body = f"{label} ({congress}th Congress): {title}"
    if summ:
        body += f"\n\n[SUMMARY]\n{summ}"
    if text:
        body += f"\n\n[BILL TEXT]\n{text}"
    dtype = DT_TEXT if text else DT_SUMM
    la = b.get("latestAction") or {}
    url = f"https://www.congress.gov/bill/{congress}th-congress/{SLUG[typ]}/{num}"
    docs = []
    for s in signers:
        if not s["bioguide"]:
            continue
        docs.append(dict(source="bills", doc_id=f"{bk}:{s['bioguide']}", bioguide=s["bioguide"], doc_type=dtype,
                         date=s["date"], date_time=None, title=title, text=body, url=url,
                         meta=dict(bill=bk, label=label, congress=congress, type=typ, number=num,
                                   role=s["role"], original=s["original"], withdrawn=s["withdrawn"],
                                   introduced=intro, signer_name=s["name"], n_signers=len(signers),
                                   policy_area=(b.get("policyArea") or {}).get("name"),
                                   latest_action=f"{la.get('actionDate')}: {la.get('text')}",
                                   summary_version=sver, text_version=tver, text_url=turl,
                                   origin_chamber=b.get("originChamber"), update_date=upd)))
    n = db.upsert_docs(docs, replace=True)
    with db._write_lock:
        c.execute("INSERT OR REPLACE INTO bill_state VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (bk, congress, typ, num, upd, n_cos, sver, tver, len(docs), now_iso()))
        c.commit()
    return n


def collect(since=None, until=None, congress=None, limit=None, bills=None, force=False):
    """since/until: ISO datetimes (updateDate window). bills: explicit list like ['119-hjres12']."""
    c = db.connect()
    c.execute(STATE_SQL); c.commit()
    api = Api()
    http_gi = Http(min_delay=0.3, timeout=120)
    if bills:
        todo = []
        for bk in bills:
            m = re.match(r"(\d+)-([a-z]+)(\d+)$", bk.lower())
            todo.append((int(m.group(1)), m.group(2), m.group(3), None))
        force = True
    else:
        since = since or db.get_state("bills_last_update") or START_DEFAULT
        until = until or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        todo = list_updated(api, since, until, congress)
    todo = [t for t in todo if t[1] in TYPES]
    if limit:
        todo = todo[:limit]
    log.info("bills: %d bills to check (updated %s .. %s)", len(todo), since, until)
    total, done_upd = 0, None
    for i, (cg, typ, num, upd) in enumerate(todo):
        try:
            total += collect_bill(api, http_gi, cg, typ, num, upd, force=force)
        except Exception as e:                       # one bad bill must not stop the run
            log.warning("bills: %s failed: %s", bill_key(cg, typ, num), str(e)[:200])
            continue
        if upd:
            # the list may not come back in date order: the cursor only ever moves to the newest date done,
            # and mid-run checkpoints are skipped (a crash just re-lists; bill_state makes re-checks free)
            done_upd = max(done_upd or upd, upd)
    if done_upd and not bills:
        db.set_state("bills_last_update", done_upd)
    log.info("bills: %d member-docs written, %d API calls", total, api.calls)
    return total
