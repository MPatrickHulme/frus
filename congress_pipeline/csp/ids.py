"""Member identity: Voteview ICPSR <-> bioguide, name/party/state, and a
surname matcher for text sources (hearings, newspapers, CQ, FRUS)."""
import re
import unicodedata
from datetime import date
from functools import lru_cache

import pandas as pd
from . import config

PARTY = {100: "D", 200: "R", 328: "I", 112: "Conservative", 537: "Farmer-Labor",
         370: "Progressive", 380: "Socialist", 347: "Prohibitionist"}


def congress_of(d) -> int:
    """Congress in session on date d (new Congress starts Mar 4 of odd years
    through 1933, Jan 3 from 1935)."""
    d = pd.Timestamp(d).date()
    n = (d.year - 1789) // 2 + 1
    if d.year % 2 == 1:  # odd year: new Congress begins this year
        start = date(d.year, 3, 4) if d.year <= 1933 else date(d.year, 1, 3)
        if d < start:
            n -= 1
    return n


@lru_cache(maxsize=1)
def members() -> pd.DataFrame:
    m = pd.read_csv(config.MEMBERS, low_memory=False)
    m = m[m.chamber.isin(["House", "Senate"])].copy()
    m["party"] = m.party_code.map(PARTY).fillna(m.party_code.astype(str))
    m["surname"] = m.bioname.str.split(",").str[0].map(_norm)
    m["given"] = m.bioname.str.split(",").str[1].fillna("").str.strip()
    m["display"] = m.given.str.title() + " " + m.bioname.str.split(",").str[0].str.title()
    return m


@lru_cache(maxsize=1)
def president_icpsrs() -> frozenset:
    m = pd.read_csv(config.MEMBERS, usecols=["chamber", "icpsr"])
    return frozenset(m.loc[m.chamber == "President", "icpsr"].astype(int))


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", s.lower())


def lookup(congress: int, chamber: str, icpsr: int) -> dict:
    m = members()
    r = m[(m.congress == congress) & (m.icpsr == icpsr)]
    if chamber:
        r2 = r[r.chamber == chamber]
        r = r2 if not r2.empty else r
    if r.empty:
        return {"icpsr": icpsr}
    r = r.iloc[0]
    return {"icpsr": int(r.icpsr), "bioguide_id": r.bioguide_id, "lawmaker": r.display,
            "party": r.party, "state": r.state_abbrev, "chamber": r.chamber}


def match_name(name: str, when, state: str = None, chamber: str = None) -> dict:
    """Resolve a lawmaker named in text to ICPSR/bioguide for the Congress
    sitting on `when`. Returns match_method: exact / surname+state /
    surname_unique / ambiguous / none."""
    m = members()
    cg = congress_of(when)
    pool = m[m.congress == cg]
    if chamber:
        pool = pool[pool.chamber == chamber]
    toks = [t for t in re.split(r"[\s.,]+", name) if t]
    toks = [t for t in toks if t.lower() not in {"sen", "senator", "rep", "representative",
                                                 "congressman", "jr", "sr", "ii", "iii", "mr"}]
    if not toks:
        return {"match_method": "none"}
    sur = _norm(toks[-1])
    cand = pool[pool.surname == sur]
    if state is not None and len(cand) > 1:
        c2 = cand[cand.state_abbrev == state]
        if len(c2) == 1:
            return _res(c2.iloc[0], "surname+state")
    if len(cand) > 1 and len(toks) > 1:
        first = toks[0].lower()
        c2 = cand[cand.given.str.lower().str.startswith(first)]
        if len(c2) == 1:
            return _res(c2.iloc[0], "exact")
    if len(cand) == 1:
        return _res(cand.iloc[0], "surname_unique")
    if len(cand) > 1:
        return {"match_method": "ambiguous",
                "uncertainty_note": "candidates: " + "; ".join(cand.display + " (" + cand.state_abbrev + ")")}
    return {"match_method": "none"}


def _res(r, how):
    return {"icpsr": int(r.icpsr), "bioguide_id": r.bioguide_id, "party": r.party,
            "state": r.state_abbrev, "chamber": r.chamber, "lawmaker_matched": r.display,
            "match_method": how}
