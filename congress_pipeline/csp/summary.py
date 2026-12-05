"""Collapse position rows to one row per lawmaker per crisis.

Row-level tables are kept; this adds <crisno>_lawmaker_summary.csv with:
icpsr (or name when no ICPSR), identity, n_rows total and by source family,
stance shares, modal stance overall / from votes / from text sources,
and a changed flag (more than one non-'unclear' stance across rows).
Modal rule: most frequent non-'unclear' stance; ties -> 'mixed'; only
'unclear' rows -> 'unclear'.
"""
import pandas as pd

TEXT = {"frus", "cq", "newspaper", "hearing"}
STANCES = ["hawk", "supports_admin", "dove", "unclear"]


def _modal(s: pd.Series) -> str:
    s = s[s != "unclear"]
    if s.empty:
        return "unclear"
    vc = s.value_counts()
    return "mixed" if (vc == vc.iloc[0]).sum() > 1 else vc.index[0]


def summarize(P: pd.DataFrame) -> pd.DataFrame:
    P = P.copy()
    P["key"] = P.icpsr.apply(lambda x: f"icpsr:{int(x)}" if pd.notna(x) else None)
    P["key"] = P.key.fillna("name:" + P.lawmaker.astype(str))
    out = []
    for (cn, key), g in P.groupby(["crisno", "key"]):
        first = g.iloc[0]
        row = {"crisno": cn, "crisname": first.crisname,
               "icpsr": first.icpsr, "bioguide_id": g.bioguide_id.dropna().iloc[0] if g.bioguide_id.notna().any() else None,
               "lawmaker": g.lawmaker.dropna().iloc[0] if g.lawmaker.notna().any() else None,
               "party": g.party.dropna().iloc[0] if g.party.notna().any() else None,
               "state": g.state.dropna().iloc[0] if g.state.notna().any() else None,
               "chamber": ";".join(sorted(g.chamber.dropna().unique())),
               "n_rows": len(g)}
        for fam in ["rollcall", "bill", "frus", "cq", "newspaper", "hearing"]:
            row[f"n_{fam}"] = int((g.source_family == fam).sum())
        for st in STANCES:
            row[f"share_{st}"] = round((g.stance == st).mean(), 3)
        row["modal_stance"] = _modal(g.stance)
        row["modal_stance_votes"] = _modal(g[g.source_family == "rollcall"].stance)
        row["modal_stance_bills"] = _modal(g[g.source_family == "bill"].stance)
        row["modal_stance_text"] = _modal(g[g.source_family.isin(TEXT)].stance)
        clear = g[g.stance != "unclear"].stance.unique()
        row["changed"] = len(clear) > 1
        row["stances_seen"] = ";".join(sorted(clear))
        d = pd.to_datetime(g.date, errors="coerce")
        row["first_date"], row["last_date"] = d.min(), d.max()
        row["matched_by_name_only"] = key.startswith("name:")
        out.append(row)
    return pd.DataFrame(out).sort_values(["crisno", "n_rows"], ascending=[True, False])


def summarize_overall(S: pd.DataFrame) -> pd.DataFrame:
    """One row per lawmaker across crises, from per-crisis summaries."""
    S = S.copy()
    S["key"] = S.icpsr.apply(lambda x: f"icpsr:{int(x)}" if pd.notna(x) else None).fillna("name:" + S.lawmaker.astype(str))
    out = []
    for key, g in S.groupby("key"):
        f = g.iloc[0]
        out.append({"icpsr": f.icpsr, "bioguide_id": f.bioguide_id, "lawmaker": f.lawmaker,
                    "party": f.party, "state": f.state, "n_crises": g.crisno.nunique(),
                    "crisnos": ";".join(map(str, sorted(g.crisno.unique()))),
                    "n_rows": int(g.n_rows.sum()),
                    **{f"n_crises_{st}": int((g.modal_stance == st).sum())
                       for st in ["hawk", "supports_admin", "dove", "mixed", "unclear"]},
                    "modal_stance_across_crises": _modal(g.modal_stance[g.modal_stance != "mixed"])})
    return pd.DataFrame(out).sort_values("n_crises", ascending=False)
