#!/usr/bin/env python3
"""Export the corpus in a Quorum-shaped flat file so existing pipelines can read it.

  export.py [--since D] [--fetched-since D] [--types "Floor Statement,Tweet"] [--out data/export/corpus.csv.gz]

--since D keeps documents DATED on/after D. --fetched-since D also keeps documents FETCHED on/after D whatever
their date (printed hearings arrive months after they were held; late cosponsors of old bills): the two are OR-ed.

Columns: doc_id, source_system, document_type, bioguide, icpsr, source (Quorum-style
"Rep. Jane Doe (D-CA-12)"), name, party, state, district, chamber, date, date_time,
title, content, source_url, fetched_at, meta. Also writes counts_by_member_type.csv.
"""
import argparse, csv, gzip, os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cc import db
from cc.util import DATA

csv.field_size_limit(sys.maxsize)


def quorum_source(m):
    pre = "Sen." if m["chamber"] == "Senate" else "Rep."
    tag = f"{(m['party'] or '?')[0]}-{m['state']}" + (f"-{m['district']}" if m["chamber"] == "House" and m["district"] else "")
    # The " | US House/Senate" tail is required by build_sept2026_update._pat —
    # without it resolve() rejects every row (2026-11-28 audit, finding 1).
    return f"{pre} {m['official_full']} ({tag}) | US {m['chamber']}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since"); ap.add_argument("--types"); ap.add_argument("--fetched-since")
    ap.add_argument("--out", default=os.path.join(DATA, "export", "corpus.csv.gz"))
    a = ap.parse_args()
    c = db.connect()
    mem = {m["bioguide"]: m for m in db.members("1=1")}
    q, p = "SELECT * FROM documents WHERE 1=1", []
    if a.since and a.fetched_since:
        q += " AND (date>=? OR fetched_at>=?)"; p += [a.since, a.fetched_since]
    elif a.since:
        q += " AND date>=?"; p.append(a.since)
    elif a.fetched_since:
        q += " AND fetched_at>=?"; p.append(a.fetched_since)
    if a.types:
        ts = [t.strip() for t in a.types.split(",")]
        q += f" AND doc_type IN ({','.join('?'*len(ts))})"; p += ts
    q += " ORDER BY date, bioguide"
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    cols = ["doc_id", "source_system", "document_type", "bioguide", "icpsr", "source", "name", "party",
            "state", "district", "chamber", "date", "date_time", "title", "content", "source_url", "fetched_at", "meta"]
    counts = collections.Counter()
    n = 0
    with gzip.open(a.out, "wt", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, quoting=csv.QUOTE_ALL)
        w.writerow(cols)
        for r in c.execute(q, p):
            m = mem.get(r["bioguide"]) or {}
            w.writerow([r["doc_id"], r["source"], r["doc_type"], r["bioguide"], m.get("icpsr"),
                        quorum_source(m) if m else "", m.get("official_full"), m.get("party"), m.get("state"),
                        m.get("district"), m.get("chamber"), r["date"], r["date_time"], r["title"],
                        r["text"], r["url"], r["fetched_at"], r["meta"]])
            counts[(r["bioguide"], r["doc_type"])] += 1
            n += 1
    cp = os.path.join(os.path.dirname(a.out), "counts_by_member_type.csv")
    with open(cp, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["bioguide", "name", "party", "state", "chamber", "doc_type", "n"])
        for (bg, t), k in sorted(counts.items()):
            m = mem.get(bg) or {}
            w.writerow([bg, m.get("official_full"), m.get("party"), m.get("state"), m.get("chamber"), t, k])
    print(f"wrote {n:,} documents -> {a.out}\n       member x type counts -> {cp}")


if __name__ == "__main__":
    main()
