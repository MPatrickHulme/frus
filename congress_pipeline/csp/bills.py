"""Bill sponsorship module (congress.gov API v3).

Lists every bill/resolution of the Congresses spanning the crisis window,
keeps those whose title matches crisis keywords and whose introduced date
falls in the window, then writes one position row per sponsor and cosponsor.

Coverage: congress.gov has full bill data from the 93rd Congress (1973) on.
Earlier Congresses are sparse and lack sponsors (e.g. 87th: 36 S.J.Res.,
no sponsor data), so pre-1973 crises need another source (the Adler-
Wilkerson Congressional Bills Project, 1947-2008; not yet wired in).

Direction (pro-force vs restrict) comes from keywords/bill_directions.csv
when hand-coded, otherwise a title-keyword guess flagged uncertain.
The API key is read from $CONGRESS_API_KEY or data/.congress_key (untracked).
"""
import json
import os
import re
import time

import pandas as pd
import requests
from . import config, ids
from .schema import POSITION_COLS, CATEGORY_TO_STANCE

API = "https://api.congress.gov/v3"
TYPES = ["hr", "s", "hjres", "sjres", "hconres", "sconres", "hres", "sres"]
RESTRICT_RX = re.compile(r"withdraw|prohibit|limit|terminat|remov|no funds|cut off|"
                         r"war powers|congressional (approval|authorization)|repeal", re.I)
PRO_RX = re.compile(r"authoriz\w* the (use|president)|use of (united states )?armed forces|"
                    r"support\w* (the )?(president|united states forces|troops)|commend", re.I)


def _key():
    k = os.environ.get("CONGRESS_API_KEY") or config.CONGRESS_API_KEY
    if not k:
        p = config.DATA_DIR / ".congress_key"
        k = p.read_text().strip() if p.exists() else "DEMO_KEY"
    return k


def _get(url, **params):
    params.update(api_key=_key(), format="json")
    for attempt in range(6):
        try:
            r = requests.get(url, params=params, timeout=90)
        except (requests.Timeout, requests.ConnectionError):
            time.sleep(15 * (attempt + 1)); continue
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(10 * (attempt + 1)); continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()


def list_bills(congress: int) -> pd.DataFrame:
    cache = config.DATA_DIR / "congressgov" / f"bills_{congress}.json"
    if cache.exists():
        return pd.DataFrame(json.loads(cache.read_text()))
    rows = []
    for t in TYPES:
        off = 0
        while True:
            d = _get(f"{API}/bill/{congress}/{t}", limit=250, offset=off)
            for b in d.get("bills", []):
                rows.append({"congress": congress, "type": t, "number": b["number"],
                             "title": b.get("title", "")})
            off += 250
            if off >= d["pagination"]["count"]:
                break
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(rows))
    return pd.DataFrame(rows)


def _detail(congress, t, n):
    cache = config.DATA_DIR / "congressgov" / "detail" / f"{congress}_{t}_{n}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    b = _get(f"{API}/bill/{congress}/{t}/{n}")["bill"]
    cos = []
    if b.get("cosponsors", {}).get("count"):
        off = 0
        while True:
            d = _get(f"{API}/bill/{congress}/{t}/{n}/cosponsors", limit=250, offset=off)
            cos += d.get("cosponsors", [])
            off += 250
            if off >= d["pagination"]["count"]:
                break
    out = {"bill": b, "cosponsors": cos}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out))
    return out


def _direction(bill_id, title):
    f = config.KEYWORDS_DIR / "bill_directions.csv"
    if f.exists():
        d = pd.read_csv(f)
        hit = d[d.bill_id == bill_id]
        if not hit.empty:
            return hit.iloc[0].direction, False
    if RESTRICT_RX.search(title):
        return "restrict", True
    if PRO_RX.search(title):
        return "pro", True
    return "unclear", True


def candidate_bills(crisis, patterns: list[str]) -> pd.DataFrame:
    rx = re.compile("|".join(patterns), re.I)
    c0, c1 = ids.congress_of(crisis.win_start), ids.congress_of(crisis.win_end)
    bills = pd.concat([list_bills(c) for c in range(c0, c1 + 1)])
    return bills[bills.title.str.contains(rx, na=False)]


def sponsor_positions(crisis, patterns: list[str]) -> pd.DataFrame:
    rows = []
    for _, b in candidate_bills(crisis, patterns).iterrows():
        det = _detail(b.congress, b.type, b.number)
        bill = det["bill"]
        intro = pd.to_datetime(bill.get("introducedDate"), errors="coerce")
        if pd.isna(intro) or not (crisis.win_start <= intro <= crisis.win_end):
            continue
        bid = f"{b.congress}-{b.type}-{b.number}"
        direction, guessed = _direction(bid, b.title)
        if direction == "irrelevant":
            continue
        people = [(s, "sponsored", bill.get("introducedDate")) for s in bill.get("sponsors", [])]
        people += [(s, "cosponsored", s.get("sponsorshipDate")) for s in det["cosponsors"]]
        for p, role, when in people:
            cat = {"pro": f"{role}_pro_force", "restrict": f"{role}_restrict_force"}.get(
                direction, "sponsored_unclear")
            m = ids.members()
            mm = m[(m.bioguide_id == p.get("bioguideId")) & (m.congress == b.congress)]
            icpsr = int(mm.iloc[0].icpsr) if not mm.empty else None
            stance = CATEGORY_TO_STANCE.get(cat, "unclear")
            if cat.endswith("pro_force"):
                stance = "supports_admin" if not guessed else "unclear"
            rows.append({
                "crisno": crisis.crisno, "crisname": crisis.crisname, "icpsr": icpsr,
                "bioguide_id": p.get("bioguideId"), "lawmaker": p.get("fullName"),
                "party": p.get("party"), "state": p.get("state"),
                "chamber": "House" if b.type.startswith("h") else "Senate",
                "date": when, "stance": stance, "position_category": cat,
                "contact_type": role, "summary": f"{role.capitalize()} {bid.upper()}: {b.title}",
                "uncertain": guessed or direction == "unclear",
                "uncertainty_note": f"direction={direction}" + (" (title-keyword guess)" if guessed else " (hand-coded)"),
                "source_family": "bill", "source_id": bid, "source_title": b.title,
                "url": f"https://www.congress.gov/bill/{b.congress}th-congress/"
                       f"{ {'hr':'house-bill','s':'senate-bill','hjres':'house-joint-resolution','sjres':'senate-joint-resolution','hconres':'house-concurrent-resolution','sconres':'senate-concurrent-resolution','hres':'house-resolution','sres':'senate-resolution'}[b.type] }/{b.number}",
                "quote_verified": True, "match_method": "bioguide",
            })
    return pd.DataFrame(rows, columns=POSITION_COLS)
