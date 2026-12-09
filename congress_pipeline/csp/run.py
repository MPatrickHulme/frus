"""Assemble all source families for a crisis into the two output tables.

    python -m csp.run 196 10104            # write out/<crisno>_positions.csv etc.
    python -m csp.run 196 --merge-frus PATH_POS PATH_SENT --out-dir DIR
"""
import argparse
from pathlib import Path

import pandas as pd
from . import bills, config, crises, ids, records, summary, votes
from .schema import POSITION_COLS, SENTIMENT_COLS, CATEGORY_TO_STANCE

EXTRACTS = config.ROOT / "extracts"
RAW = config.DATA_DIR / "raw"


def text_sources(crisis):
    P, S = [], []
    for ex in sorted(EXTRACTS.glob(f"{crisis.crisno}_*.json")):
        fam, sid = ex.stem.split("_", 2)[1:]
        raw = RAW / fam / f"{sid}.txt"
        p, s = records.build(ex, raw, crisis)
        P.append(p); S.append(s)
    return (pd.concat(P) if P else pd.DataFrame(columns=POSITION_COLS),
            pd.concat(S) if S else pd.DataFrame(columns=SENTIMENT_COLS))


def frus_pilot(pos_csv, sent_csv, crisis):
    """Bring the FRUS pilot tables into the shared schema."""
    p = pd.read_csv(pos_csv, encoding="utf-8-sig")
    rows = []
    for _, r in p.iterrows():
        m = ids.match_name(r.lawmaker, r.date, state=r.get("state"), chamber=r.get("chamber"))
        cat = r.position_category
        rows.append({**r.to_dict(), "crisno": crisis.crisno, "crisname": crisis.crisname,
                     "icpsr": m.get("icpsr"), "bioguide_id": m.get("bioguide_id"),
                     "match_method": m.get("match_method"),
                     "stance": r.get("force_stance") if isinstance(r.get("force_stance"), str)
                               else CATEGORY_TO_STANCE.get(cat, "unclear"),
                     "source_family": "frus", "source_id": f"{r.vol}/{r.doc}",
                     "source_title": r.doc_title})
    P = pd.DataFrame(rows).reindex(columns=POSITION_COLS)
    s = pd.read_csv(sent_csv, encoding="utf-8-sig")
    s = s.assign(crisno=crisis.crisno, crisname=crisis.crisname, source_family="frus",
                 source_id=s.vol + "/" + s.doc, source_title=s.doc_title,
                 lawmaker_icpsrs="")
    return P, s.reindex(columns=SENTIMENT_COLS)


def assemble(crisno, frus=None):
    c = crises.get(crisno)
    parts_p, parts_s = [votes.member_positions(c)], []
    kw = pd.read_csv(config.KEYWORDS_DIR / "crisis_keywords.csv", dtype={"crisno": str})
    kw = kw[kw.crisno == str(crisno)]
    if not kw.empty:
        parts_p.append(bills.sponsor_positions(c, kw.iloc[0].patterns.split("|")))
    tp, ts = text_sources(c)
    parts_p.append(tp); parts_s.append(ts)
    if frus:
        fp, fs = frus_pilot(*frus, c)
        parts_p.append(fp); parts_s.append(fs)
    P = pd.concat([x for x in parts_p if len(x)], ignore_index=True)
    S = pd.concat([x for x in parts_s if len(x)], ignore_index=True)
    return P, S


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("crisno", nargs="+")
    ap.add_argument("--merge-frus", nargs=2, metavar=("POS", "SENT"))
    ap.add_argument("--out-dir", default=str(config.OUT_DIR))
    a = ap.parse_args()
    out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    for cn in a.crisno:
        P, S = assemble(cn, a.merge_frus)
        P.to_csv(out / f"{cn}_lawmaker_positions.csv", index=False)
        S.to_csv(out / f"{cn}_sentiment_log.csv", index=False)
        summary.summarize(P).to_csv(out / f"{cn}_lawmaker_summary.csv", index=False)
        print(cn, "positions", len(P), "sentiment", len(S))
        print(P.groupby(["source_family", "stance"]).size().unstack(fill_value=0))


if __name__ == "__main__":
    main()
