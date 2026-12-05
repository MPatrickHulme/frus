"""Paths and tunables. Override paths with environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Folder holding Michael's CSUMF release (07_aux, 08_inputs ...)
CSUMF_DIR = Path(os.environ.get("CSUMF_DIR", "/mnt/user-data/uploads/CSUMF_WARS_RELEASE"))
CRISES_CSV = Path(os.environ.get("CSUMF_CRISES", "/mnt/project-files/csumf/CSUMF_Crises_v2.csv"))
# Big downloaded files (Voteview, congress.gov cache). Not committed.
DATA_DIR = Path(os.environ.get("CSP_DATA", ROOT / "data"))
OUT_DIR = Path(os.environ.get("CSP_OUT", ROOT / "out"))
KEYWORDS_DIR = ROOT / "keywords"

TAGGED_VOTES = CSUMF_DIR / "07_aux" / "War_votes_USABLE.csv"
MEMBERS = CSUMF_DIR / "08_inputs" / "HSall_members.csv"

# Days added before start_date and after end_date when searching for
# candidate votes, bills, hearings and articles (a guess; tune per source).
WINDOW_PAD_BEFORE = 60
WINDOW_PAD_AFTER = 60

CONGRESS_API_KEY = os.environ.get("CONGRESS_API_KEY", "")
