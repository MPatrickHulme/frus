#!/usr/bin/env python3
"""QA for cc/hearings.py on given packages (test copy only): per package, list every marker that did NOT become a
member turn with the reason, plus a sample of member turns. Usage (from ~/congress-corpus-test):
  .venv/bin/python qa_hearings.py CHRG-119shrg64456 CHRG-119hhrg62773 ..."""
import sys, os, re, random, collections
sys.path.insert(0, os.getcwd())
from cc.util import load_env, Http
from cc import hearings as H, db
from cc.apikeys import govinfo_key
load_env()
h = Http(min_delay=0.3)
for pid in sys.argv[1:]:
    meta = H.parse_mods(h.get(f"{H.API}/packages/{pid}/mods", params={"api_key": govinfo_key()}).content)
    text = H.clean(h.get(f"{H.API}/packages/{pid}/htm", params={"api_key": govinfo_key()}).text)
    ch = {"hhrg": "House", "shrg": "Senate"}.get(pid.split("-")[1][3:7], "Joint")
    ro = H.Roster(meta["bioguides"], ch, meta["held"][0])
    tt, st = H.turns(text, ro, meta["witnesses"])
    print(f"\n===== {pid} {ch} held {meta['held']} | MODS members {len(meta['bioguides'])} | witnesses {meta['witnesses'][:6]}")
    print("stats", st)
    kept = collections.Counter(m for _, _, m in tt)
    other = collections.Counter()
    for mk in H.MARK_RE.finditer(text):
        s = mk.group(0).strip()
        if s not in kept:
            other[s] += 1
    print("markers NOT kept as member turns (marker: count):")
    for k, v in other.most_common(40):
        print(f"   {v:3d}  {k}")
    print("member markers kept:", dict(kept.most_common(25)))
    c = db.connect()
    random.seed(0)
    for bg, body, mk in random.sample(tt, min(6, len(tt))):
        nm = c.execute("select official_full from members where bioguide=?", (bg,)).fetchone()
        print(f"   {mk} -> {nm[0] if nm else bg}: {body[:140]!r}")
    # unmarked speaker-looking heads the regex missed
    miss = collections.Counter(m.group(1) for m in re.finditer(r"^ {3,5}([A-Z][A-Za-z.]+(?: [A-Z][A-Za-z'\-]+){0,3})\. [A-Z]", text, re.M)
                               if not H.MARK_RE.match("    " + m.group(1) + ". x"))
    print("possible heads the marker regex missed:", miss.most_common(15))
