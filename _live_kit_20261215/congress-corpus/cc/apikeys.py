"""api.data.gov keys. One key serves api.congress.gov (v3) and api.govinfo.gov.
CONGRESS_API_KEY wins if set; otherwise GOVINFO_API_KEY (the key already in .env)."""
import os


def congress_key():
    return os.environ.get("CONGRESS_API_KEY") or os.environ.get("GOVINFO_API_KEY") or "DEMO_KEY"


def govinfo_key():
    return os.environ.get("GOVINFO_API_KEY") or os.environ.get("CONGRESS_API_KEY") or "DEMO_KEY"
