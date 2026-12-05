"""On-demand Voteview downloads, one file per chamber-congress, cached."""
from pathlib import Path
import pandas as pd
import requests
from . import config

BASE = "https://voteview.com/static/data/out"


def _get(kind: str, chamber: str, congress: int) -> Path:
    ch = {"House": "H", "Senate": "S", "H": "H", "S": "S"}[chamber]
    name = f"{ch}{congress:03d}_{kind}.csv"
    path = config.DATA_DIR / "voteview" / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(f"{BASE}/{kind}/{name}", timeout=120)
        r.raise_for_status()
        path.write_bytes(r.content)
    return path


def rollcalls(chamber: str, congress: int) -> pd.DataFrame:
    df = pd.read_csv(_get("rollcalls", chamber, congress), low_memory=False)
    df["desc"] = (df.get("dtl_desc", "").fillna("").astype(str) + " | " +
                  df.get("vote_desc", "").fillna("").astype(str) + " | " +
                  df.get("vote_question", "").fillna("").astype(str) + " | " +
                  df.get("bill_number", "").fillna("").astype(str))
    return df


def votes(chamber: str, congress: int) -> pd.DataFrame:
    """Full chamber-congress file; falls back to a partial file pulled
    through the browser bridge (see BROWSER_BRIDGE.md) when voteview.com is
    not reachable from this machine."""
    ch = {"House": "H", "Senate": "S", "H": "H", "S": "S"}[chamber]
    partial = config.DATA_DIR / "voteview" / f"{ch}{congress:03d}_votes_partial.csv"
    try:
        return pd.read_csv(_get("votes", chamber, congress))
    except Exception:
        if partial.exists():
            return pd.read_csv(partial)
        raise
