#!/usr/bin/env python3
"""[dec18 clone, 15 Dec 2026: adds the two new live sources -- congress.gov bills/cosponsors (source_system
'bills') and GovInfo CHRG printed hearings ('chrg'). Changes vs dec11b, all marked "NEW 15 Dec":
  1. NEW_SOURCES switch (default OFF): while OFF, bills/chrg rows are dropped before term matching, so the
     weekly run builds, labels and pays for exactly what it did before. Only the author turns it ON (it
     adds model-labelling spend), by editing NEW_SOURCES below.
  2. Late arrivals: chrg/bills rows enter by FETCHED date (fetched_at >= FROM) as well as by row date,
     because GPO prints hearings months after they are held and cosponsors sign old bills. Every row
     must still fall inside its crisis window (date >= crisis start, <= end): the dec11b script never
     checked the start because a date >= FROM was always inside it.
  3. Term matching cuts the blob at "[BILL TEXT]" as it does at "[TRANSCRIPT]": a bill enters a crisis on
     its title or CRS summary, not on one mention deep inside an omnibus text. The stored Content keeps
     the text for labelling.
  4. In-batch cross-platform dedupe keeps bills/chrg rows out of the (crisis, member, day, text) collapse:
     different members of one bill share its text by design.
 The export must be made with   export.py --since <FROM> --fetched-since <FROM>   (fetched_at column).]

Build the 2026-12-11 corpus-update (final_live era) statement table for labeling — FIRST RUN OFF
THE congress-corpus PIPELINE (Quorum access ended ~2026-11-22; author directed the
switch to the free collector on 2026-11-28).

Source: ~/congress-corpus/data/export/corpus.csv.gz (export.py --since 2026-11-20),
which is Quorum-shaped (doc_id, document_type, Quorum-style source string, icpsr,
date, title, content, source_url) and built from GovInfo CREC + member-site press
releases + X syndication + Bluesky + YouTube RSS (+ caption transcripts) + DCInbox
e-newsletters. Coverage differences vs Quorum, documented in the changelog/codebook:
no Facebook (Meta Content Library application pending); no committee transcripts yet;
X is the latest 20 posts per handle (no backfill). Bluesky is NEW (Quorum never
carried it). Term matching uses title + content BEFORE any [TRANSCRIPT] marker, so a
long caption track cannot smuggle a video into a crisis corpus on one spoken mention;
the stored Content keeps the full text for labeling.

Term matching replicates Quorum semantics (stems, NO prefix match — "Iran" never
matched "Iranian" there) with word-boundary regexes over title+content.

Dedupe: (1) by uid against the master (new uids are cc_<system>_<doc_id>, disjoint
from Quorum ids by construction); (2) cross-vendor near-dupe for the 11-27/11-28
boundary days, where Quorum rows already cover part of the window: drop any row
whose (icpsr, date, normalized first 60 chars of text) matches an existing master
row for these crises dated >= 2026-11-18. Output: data/dec8_2026_new_statements.csv.
"""
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.expanduser("~/css-relabel"))
from build_sept2026_update import load_hsall, resolve

REL = os.path.expanduser("~/Documents/CSUMF_WARS_RELEASE")
MASTER = os.path.join(REL, "01_masters", "final_live", "CSUMF_crises_full.csv.gz")   # final_live since 2026-12-11 (frozen Quorum master lacks newest rows)
EXPORT = os.path.expanduser("~/congress-corpus/data/export/corpus_vps_20261211.csv.gz")   # VPS DB copy (author OK 2026-12-11: Mac X feed throttled)
TODAY = "2026-12-11"
FROM = "2026-11-27"          # live_end 12-08; re-sweep from 11-27 (uid-idempotent) to catch late-arriving docs + 12-07 X outage
OUT = "data/dec18_2026_new_statements.csv"
NEW_SOURCES = False          # NEW 15 Dec: bills + chrg. OFF until the author approves labelling spend.
LATE = {"bills", "chrg", "cmte"}   # NEW 15 Dec: sources picked up by fetched_at as well as by row date (cmte: House committee docs)
# NEW 15 Dec: the release's ProQuest bills hold every bill introduced through 2026-06-03 with its signers as of the
# 6 Dec 2026 harvest. A congress.gov row of such a bill dated on/before that harvest is a copy: leave it out.
PQ_BILLS_INTRO_END, PQ_BILLS_HARVEST = "2026-06-03", "2026-12-06"

# Quorum stems but does not prefix-match: "Iran" matches Iran/Iran's, not Iranian.
TERMS = {
    "Iran": re.compile(r"\biran(?:'s|’s)?\b", re.I),
    "Houthi": re.compile(r"\bhouthis?(?:'s|’s)?\b", re.I),
    "Yemen": re.compile(r"\byemen(?:'s|’s)?\b", re.I),
    "Saudi Arabia": re.compile(r"\bsaudi[\s-]+arabia(?:'s|’s)?\b", re.I),
}
CRISES = [
    # (crisno, name, start, slug, terms, end) — end is TODAY for open crises.
    # 20042 CLOSED at 2026-11-19 (author decision 2026-11-28): the US-response
    # question that defined the crisis resolved in the negative — Reuters 11-19:
    # no offensive support approved for the Saudi campaign, Trump defers strike
    # decisions past year-end. Later Houthi-Saudi fighting belongs to 20040.
    ("20039", "2026 Iran War", "2025-10-15", "Iran2026", ["Iran"], TODAY),
    ("20040", "Houthi blockade of Saudi Arabia", "2026-04-27", "Houthistrike", ["Houthi", "Yemen"], TODAY),
]


CHRG_HELD = set()   # NEW 15 Dec: GovInfo CHRG packages already in the release (corpus CHRG), filled by master_keys()


def norm60(t):
    return re.sub(r"\W+", "", str(t).lower())[:60]


def _ic(x):
    """icpsr as a canonical string (master is text, resolve() may give int/float)."""
    try:
        return str(int(float(x)))
    except (TypeError, ValueError):
        return ""


def master_keys():
    """uids for the three crises, plus (icpsr, date, norm60) for recent rows."""
    uids, near = set(), set()
    global CHRG_HELD
    cols = ["uid", "crisis_id", "icpsr", "date", "text", "corpus", "source_doc_id", "source_url"]
    for ch in pd.read_csv(MASTER, usecols=cols, dtype=str,
                          keep_default_na=False, chunksize=400000):
        cg = ch[ch.corpus.str.startswith("CHRG")]                                                      # NEW 15 Dec
        CHRG_HELD.update((cg.source_doc_id + " " + cg.source_url + " " + cg.uid)
                         .str.extract(r"(CHRG-\d+[hsj]hrg\d+)", expand=False).dropna())
        m = ch[ch.crisis_id.isin(["20039", "20040", "20042"])]
        uids.update(m.uid)
        r = m[m.date >= "2026-11-26"]
        near.update(zip(r.icpsr.map(_ic), r.date, r.text.map(norm60)))
    return uids, near


def main():
    hs = load_hsall()
    d = pd.read_csv(EXPORT, dtype=str, keep_default_na=False)
    late = d.source_system.isin(LATE)
    if not NEW_SOURCES:                                          # NEW 15 Dec
        print(f"NEW_SOURCES OFF: {int(late.sum())} bills/chrg/cmte export rows left out")
        d, late = d[~late], late[~late]
    if late.any():                                               # NEW 15 Dec: ProQuest-covered bill signers
        import json as _json
        intro = d.get("meta", pd.Series("", index=d.index)).map(
            lambda m: (_json.loads(m).get("introduced") or "") if str(m).startswith("{") else "")
        pq = (d.source_system == "bills") & (intro != "") & (intro <= PQ_BILLS_INTRO_END) & (d.date <= PQ_BILLS_HARVEST)
        print(f"bills rows already in the ProQuest harvest, left out: {int(pq.sum())}")
        d, late = d[~pq], late[~pq]
    fetched = d.get("fetched_at", pd.Series("", index=d.index)).fillna("").str[:10]
    d = d[((d.date >= FROM) | (late & (fetched >= FROM))) & (d.date <= TODAY)]   # NEW 15 Dec: late arrivals
    # Term-match on title + pre-[TRANSCRIPT] / pre-[BILL TEXT] text only (audit finding 11; NEW 15 Dec for
    # bills): the caption track / bill text stays in Content for labeling but cannot trigger inclusion.
    d["blob"] = (d.title.fillna("") + " " + d.content.fillna("").str.split(r"\[(?:TRANSCRIPT|BILL TEXT)\]", n=1, regex=True).str[0])
    print(f"export rows in window: {len(d)}")

    frames = []
    for crisno, crisis, start, slug, terms, end in CRISES:
        hit = pd.Series(False, index=d.index)
        for t in terms:
            hit |= d.blob.str.contains(TERMS[t])
        c = d[hit & (d.date >= start) & (d.date <= end)].drop_duplicates(["source_system", "doc_id"]).copy()
        c["crisno"], c["crisis"] = crisno, crisis
        c["crisis_start"], c["crisis_end"], c["slug"] = start, end, slug
        frames.append(c)
    d = pd.concat(frames, ignore_index=True)
    n0 = len(d)

    ident = d["source"].map(lambda s: resolve(s, hs) if s else None)
    keep = ident.notna()
    d = d[keep].reset_index(drop=True)
    d = pd.concat([d.drop(columns=["icpsr", "chamber", "state", "district", "party"],
                          errors="ignore"),
                   pd.DataFrame(list(ident[keep]))], axis=1)
    print(f"rows {n0} -> member-resolved {len(d)} "
          f"(dropped {n0 - len(d)} unresolvable/no-roster sources)")

    import hashlib
    d["uid"] = d.slug + "_cc_" + d.source_system + "_" + d.doc_id.map(
        lambda x: hashlib.sha1(str(x).encode()).hexdigest()[:16])   # tail-24 collided (audit finding 7)
    have, near = master_keys()
    pkg = d.doc_id.str.split(":").str[0]
    held = (d.source_system == "chrg") & pkg.isin(CHRG_HELD)                     # NEW 15 Dec
    print(f"chrg rows of hearings already in the release (corpus CHRG), left out: {int(held.sum())}")
    d = d[~held].reset_index(drop=True)
    new = ~d.uid.isin(have)
    d = d[new].reset_index(drop=True)
    nd = d.apply(lambda r: (_ic(r.icpsr), r.date, norm60(r.content)) in near, axis=1)
    print(f"uid-dups: {(~new).sum()}, cross-vendor near-dups dropped: {nd.sum()}")
    d = d[~nd].reset_index(drop=True)

    # In-batch cross-platform dedupe (audit finding 8): members cross-post the
    # same text to X and Bluesky; keep one copy per (crisis, member, day, text),
    # preferring X (the platform Quorum carried) so the series stays comparable.
    pref = {"x": 0, "press": 1, "crec": 2, "newsletter": 3, "youtube": 4, "bluesky": 5, "chrg": 6, "cmte": 7, "bills": 8}
    d["_rk"] = d.source_system.map(lambda s: pref.get(s, 9))
    d["_nk"] = d.content.map(norm60)
    before = len(d)
    d["_nk"] = d._nk.where(~d.source_system.isin(LATE), d.source_system + ":" + d.doc_id)   # NEW 15 Dec
    d = (d.sort_values("_rk").drop_duplicates(["crisno", "icpsr", "date", "_nk"])
           .drop(columns=["_rk", "_nk"]).reset_index(drop=True))
    print(f"in-batch cross-platform dups dropped: {before - len(d)}")

    d["Document Type"] = d.document_type
    d["Date"] = d.date
    d["Content"] = d.content
    d["lawmaker"] = d["source"].map(lambda s: re.sub(r"\s*\|.*$", "", str(s)))
    d["quorum_id"] = ""          # vendor id column kept for schema compatibility

    out = d[["uid", "crisno", "crisis", "crisis_start", "crisis_end", "Date",
             "Document Type", "Content", "lawmaker", "source", "quorum_id", "title",
             "icpsr", "bioname", "chamber", "state", "district", "party"]]
    assert out.uid.is_unique
    out.to_csv(OUT, index=False)
    print("\nby crisis:", d.crisno.value_counts().to_dict())
    print("by date:", d.Date.value_counts().sort_index().to_dict())
    print("doc types:", d["Document Type"].value_counts().head(8).to_dict())
    print(f"wrote {OUT}: {len(out)} rows")


if __name__ == "__main__":
    main()
