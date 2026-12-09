"""Load the CSUMF v2 crisis list, one row per crisno, with a search window."""
import pandas as pd
from . import config


def load_crises() -> pd.DataFrame:
    c = pd.read_csv(config.CRISES_CSV, dtype={"crisno": str})
    # 57 crises appear twice (CR and Quorum corpora). Keep one row per
    # crisno, taking the widest date span across the duplicates.
    c["start_date"] = pd.to_datetime(c["start_date"], errors="coerce")
    c["end_date"] = pd.to_datetime(c["end_date"], errors="coerce")
    agg = c.groupby("crisno", as_index=False).agg(
        crisname=("crisname", "first"),
        start_date=("start_date", "min"),
        end_date=("end_date", "max"),
        US_force_init=("US_force_init", "first"),
        corpora=("corpus", lambda s: ";".join(sorted(set(s.dropna())))),
    )
    agg["win_start"] = agg["start_date"] - pd.Timedelta(days=config.WINDOW_PAD_BEFORE)
    agg["win_end"] = agg["end_date"] + pd.Timedelta(days=config.WINDOW_PAD_AFTER)
    agg["crisname"] = agg["crisname"].str.replace(r"\s+", " ", regex=True).str.strip()
    return agg


def get(crisno: str) -> pd.Series:
    c = load_crises()
    row = c[c.crisno == str(crisno)]
    if row.empty:
        raise KeyError(f"crisno {crisno} not in {config.CRISES_CSV}")
    return row.iloc[0]
