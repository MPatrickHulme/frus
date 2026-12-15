#!/usr/bin/env python3
"""Probe (read-only, writes nothing to the DB): what do congress.gov committee-meeting records offer as a FAST
hearing source? For recent meetings, tally meeting/witness document types and names, and how many look like
member statements (opening statement of a chair / ranking member) or transcripts. Prints a JSON summary.

  .venv/bin/python probe_committee_docs.py [--since 2026-10-01T00:00:00Z] [--max 120]
"""
import sys, os, json, re, argparse, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cc.util import load_env
from cc.bills import Api

STMT = re.compile(r"opening statement|statement of (?:chair|ranking|rep\.|sen\.|senator|congress)|chairman|chairwoman|ranking member|remarks", re.I)


def main():
    load_env()
    ap = argparse.ArgumentParser(); ap.add_argument("--since", default="2026-10-01T00:00:00Z")
    ap.add_argument("--max", type=int, default=120); a = ap.parse_args()
    api = Api(delay=0.8)
    out = {}
    for ch in ("house", "senate"):
        j = api.get(f"/committee-meeting/119/{ch}", fromDateTime=a.since, limit=250) or {}
        ms = j.get("committeeMeetings", [])[: a.max]
        types, kinds, stmt_names, n_tr, n_hear = collections.Counter(), collections.Counter(), [], 0, 0
        for m in ms:
            d = api.get(m["url"]) if m.get("url") else None
            cm = (d or {}).get("committeeMeeting") or {}
            kinds[cm.get("type")] += 1
            if cm.get("type") == "Hearing":
                n_hear += 1
            if cm.get("hearingTranscript"):
                n_tr += 1
            for key in ("meetingDocuments", "witnessDocuments"):
                for doc in cm.get(key) or []:
                    t = doc.get("documentType") or "?"
                    types[f"{key}:{t}"] += 1
                    nm = f"{doc.get('name') or ''} {doc.get('description') or ''}"
                    if STMT.search(nm) and len(stmt_names) < 40:
                        stmt_names.append(dict(date=cm.get("date"), title=(cm.get("title") or "")[:80],
                                               name=nm.strip()[:160], type=t, url=doc.get("url")))
        out[ch] = dict(meetings_listed=len(j.get("committeeMeetings", [])), read=len(ms), kinds=dict(kinds),
                       hearings=n_hear, with_transcript_link=n_tr, doc_types=dict(types.most_common()),
                       statement_like_docs=stmt_names)
    out["api_calls"] = api.calls
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
