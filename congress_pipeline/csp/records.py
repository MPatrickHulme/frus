"""Turn hand- or model-extracted text records into schema rows:
resolve each named lawmaker to ICPSR/bioguide and check that every quote
appears verbatim in the saved source text (quote_verified)."""
import json
import re
from pathlib import Path

import pandas as pd
from . import ids
from .schema import POSITION_COLS, SENTIMENT_COLS, CATEGORY_TO_STANCE


def _canon(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("—", "-").replace("–", "-").replace("…", "...")
    return re.sub(r"\s+", " ", s).strip().lower()


def verify(quote: str, text: str) -> bool:
    if not isinstance(quote, str) or not quote.strip():
        return False
    return _canon(quote) in _canon(text)


def build(extract_json: Path, source_text: Path, crisis) -> tuple[pd.DataFrame, pd.DataFrame]:
    """extract_json: {"source": {...}, "positions": [...], "sentiment": [...]}."""
    ex = json.loads(Path(extract_json).read_text())
    text = Path(source_text).read_text()
    src = ex["source"]
    pos = []
    for r in ex.get("positions", []):
        m = ids.match_name(r["lawmaker"], r["date"], state=r.get("state"), chamber=r.get("chamber"))
        note = r.get("uncertainty_note", "")
        if m.get("match_method") in ("ambiguous", "none"):
            note = (note + "; ID " + m["match_method"] + " " + m.get("uncertainty_note", "")).strip("; ")
        row = {**{k: src.get(k) for k in ("source_family", "source_id", "source_title", "url")},
               "crisno": crisis.crisno, "crisname": crisis.crisname, **r,
               "icpsr": m.get("icpsr"), "bioguide_id": m.get("bioguide_id"),
               "party": r.get("party") or m.get("party"), "state": r.get("state") or m.get("state"),
               "chamber": r.get("chamber") or m.get("chamber"),
               "match_method": m.get("match_method"), "uncertainty_note": note,
               "quote_verified": verify(r.get("quote", ""), text)}
        row["stance"] = r.get("stance") or CATEGORY_TO_STANCE.get(r.get("position_category"), "unclear")
        row["uncertain"] = bool(r.get("uncertain", False) or m.get("match_method") in ("ambiguous", "none"))
        pos.append(row)
    sen = []
    for r in ex.get("sentiment", []):
        icp = []
        for name in r.get("lawmakers_named", []):
            m = ids.match_name(name, r["date"])
            icp.append(str(m.get("icpsr", "?")))
        sen.append({**{k: src.get(k) for k in ("source_family", "source_id", "source_title", "url")},
                    "crisno": crisis.crisno, "crisname": crisis.crisname, **r,
                    "lawmaker_icpsrs": ";".join(icp),
                    "quote_verified": verify(r.get("quote", ""), text)})
    P = pd.DataFrame(pos).reindex(columns=POSITION_COLS)
    S = pd.DataFrame(sen).reindex(columns=SENTIMENT_COLS)
    return P, S
