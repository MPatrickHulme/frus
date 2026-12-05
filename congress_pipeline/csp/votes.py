"""Roll-call module.

1. Reuses Michael's verified crisis-tagged use-of-force votes
   (07_aux/vote_data_v3.csv, 515 votes; yea_meaning etc. from
   War_votes_USABLE.csv). Each member's vote on each tagged roll call
   becomes a position row (voted_for_force / voted_against_force).
2. For crises with few or no tagged votes, searches every roll call in the
   crisis window for crisis keywords and writes candidates for manual check.
"""
import re
import pandas as pd
from . import config, ids, voteview
from .schema import POSITION_COLS


def tagged_votes() -> pd.DataFrame:
    v3 = pd.read_csv(config.CSUMF_DIR / "07_aux" / "vote_data_v3.csv", dtype={"crisno": str})
    u = pd.read_csv(config.TAGGED_VOTES, dtype={"crisno": str})
    u = u.rename(columns={"Vote (Voteview ID)": "vote_id"})
    v3 = v3.merge(u[["vote_id", "yea_meaning", "rationale", "Crisis"]], on="vote_id", how="left")
    v3["chamber"] = v3.vote_id.str[1].map({"H": "House", "S": "Senate"})
    v3["congress"] = v3.vote_id.str[2:5].astype(int)
    v3["rollnumber"] = v3.vote_id.str[5:].astype(int)
    v3["fa"] = v3["Against or For Force?"]
    return v3


def added_votes() -> pd.DataFrame:
    """Votes found by keyword search and hand-coded in keywords/added_votes.csv
    (status=proposed until Michael confirms)."""
    a = pd.read_csv(config.KEYWORDS_DIR / "added_votes.csv", dtype={"crisno": str})
    a["chamber"] = a.vote_id.str[1].map({"H": "House", "S": "Senate"})
    a["congress"] = a.vote_id.str[2:5].astype(int)
    a["rollnumber"] = a.vote_id.str[5:].astype(int)
    a["confidence"] = "proposed"
    a["date_vs_crisis_window"] = "in"
    a["yea_meaning"] = a["note"]
    return a


def _stance(cat, cast_side, pres_side, fixed=None):
    """cast_side / pres_side: 'yea', 'nay' or None."""
    if fixed is not None:
        return fixed
    if cat == "abstained":
        return "unclear"
    if pres_side is None:
        # no presidential position recorded: guess pro-force = with admin
        return "supports_admin" if cat == "voted_for_force" else "dove"
    if cast_side == pres_side:
        return "supports_admin"
    return "hawk" if cat == "voted_for_force" else "dove"


def member_positions(crisis) -> pd.DataFrame:
    tv = pd.concat([tagged_votes().assign(origin="tagged"), added_votes().assign(origin="added")],
                   ignore_index=True)
    tv = tv[tv.crisno == str(crisis.crisno)]
    rows = []
    for _, v in tv.iterrows():
        mv = voteview.votes(v.chamber, v.congress)
        mv = mv[mv.rollnumber == v.rollnumber]
        pres = mv[mv.icpsr.isin(ids.president_icpsrs())]
        pres_side = None
        if not pres.empty:
            pc = int(pres.iloc[0].cast_code)
            pres_side = "yea" if pc in (1, 2, 3) else "nay" if pc in (4, 5, 6) else None
        for _, m in mv.iterrows():
            if m.cast_code == 0 or int(m.icpsr) in ids.president_icpsrs():
                continue  # not a member at the time / president's position
            side = "yea" if m.cast_code in (1, 2, 3) else "nay" if m.cast_code in (4, 5, 6) else None
            fa = v.fa if v.origin == "added" else v["fa"]
            if side is None:
                cat = "abstained"
            elif (side == "yea") == (fa == "F"):
                cat = "voted_for_force"
            else:
                cat = "voted_against_force"
            fixed = None
            if v.origin == "added" and side is not None:
                fixed = v.yea_stance if side == "yea" else v.nay_stance
            stance = _stance(cat, side, pres_side, fixed)
            info = ids.lookup(v.congress, v.chamber, int(m.icpsr))
            how = "president_position" if pres_side and fixed is None else (
                "hand_coded" if fixed else "guess_no_president_position")
            ym = v.yea_meaning if isinstance(v.yea_meaning, str) else ""
            rows.append({
                "crisno": crisis.crisno, "crisname": crisis.crisname, **info,
                "chamber": v.chamber, "date": v.date, "stance": stance,
                "position_category": cat, "contact_type": "roll_call",
                "summary": f"{ {'yea':'Yea','nay':'Nay'}.get(side,'Did not vote') } on {v.Bill}. {ym}".strip(),
                "uncertain": v.confidence in ("low", "proposed") or v.date_vs_crisis_window != "in"
                             or how.startswith("guess"),
                "uncertainty_note": f"vote origin={v.origin}; confidence={v.confidence}; "
                                    f"window={v.date_vs_crisis_window}; stance via {how}",
                "source_family": "rollcall", "source_id": v.vote_id, "source_title": v.Bill,
                "url": f"https://voteview.com/rollcall/{v.vote_id}",
                "quote_verified": True, "match_method": "icpsr",
            })
    return pd.DataFrame(rows, columns=POSITION_COLS)


def candidate_votes(crisis, patterns: list[str]) -> pd.DataFrame:
    """Roll calls in the crisis window whose description matches any
    keyword pattern and that are not already tagged. For manual review."""
    rx = re.compile("|".join(patterns), re.I)
    tagged = set(tagged_votes().vote_id)
    cgs = sorted({ids.congress_of(crisis.win_start), ids.congress_of(crisis.win_end)})
    cgs = list(range(cgs[0], cgs[-1] + 1))
    out = []
    for cg in cgs:
        for ch in ("House", "Senate"):
            rc = voteview.rollcalls(ch, cg)
            rc["date"] = pd.to_datetime(rc["date"])
            rc = rc[(rc.date >= crisis.win_start) & (rc.date <= crisis.win_end)]
            hit = rc[rc.desc.str.contains(rx)]
            for _, r in hit.iterrows():
                vid = f"R{ch[0]}{cg:03d}{int(r.rollnumber):04d}"
                out.append({"crisno": crisis.crisno, "vote_id": vid, "date": r.date.date(),
                            "chamber": ch, "yea": r.yea_count, "nay": r.nay_count,
                            "already_tagged": vid in tagged,
                            "matched": ";".join(sorted({m.group(0).lower() for m in rx.finditer(r.desc)})),
                            "desc": r.desc[:500]})
    return pd.DataFrame(out)
