#!/usr/bin/env python3
"""congress-corpus command line.

  collect.py roster [--refresh] [--bluesky]        members table (+ Bluesky handle discovery)
  collect.py crec   [--since D] [--until D] [--mode api|zip] [--date D] [--zip-file F] [--redo]
  collect.py press  [--discover] [--pages N] [--members B,B] [--workers N] [--since D]
  collect.py social [--x] [--bluesky] [--youtube] [--full] [--since D] [--budget N] [--loop]
                                                   (default: all three; X polls N handles per call)
  collect.py newsletters                           DCInbox anonymous latest-5 poll (e-newsletters)
  collect.py ytx [--since D] [--limit N] [--retry] transcripts for collected YouTube videos
  collect.py bills  [--since DT] [--until DT] [--congress N] [--bill 119-hjres12,...] [--limit N]
                                                   congress.gov bills/resolutions, one doc per sponsor/cosponsor
  collect.py hearings [--since DT] [--congress N] [--package CHRG-...,...] [--limit N]
                                                   GovInfo CHRG printed hearings as published, one doc per member turn
  collect.py committee [--since DT] [--limit N]    House committee same-day member statements + transcripts
  collect.py all                                   roster -> crec (incremental) -> press -> social
  collect.py status                                counts by source / type / member coverage
"""
import argparse, logging, os, sys, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cc.util import load_env, now_iso, log
from cc import db, roster, crec, press, social, newsletters, ytx, watch, votes_watch, health, bills, hearings, committee

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")


def cmd_roster(a):
    roster.fetch(refresh=a.refresh)
    roster.build()
    if a.bluesky:
        roster.discover_bluesky(only_missing=not a.refresh)


def cmd_crec(a):
    t0 = now_iso()
    if a.date or a.zip_file:
        d = a.date or os.path.basename(a.zip_file)[5:15]
        n = crec.collect_day(d, mode=a.mode, zip_file=a.zip_file)
    else:
        n = crec.collect(since=a.since, until=a.until, mode=a.mode, redo=a.redo)
    db.log_run(t0, "crec", n or 0)


def cmd_press(a):
    t0 = now_iso()
    n = press.run(discover_sites=a.discover, pages=a.pages, workers=a.workers,
                  members=a.members.split(",") if a.members else None, since=a.since)
    db.log_run(t0, "press", n)
    log.info("press: %d new releases", n)


def cmd_social(a):
    which = [w for w in ("x", "bluesky", "youtube") if getattr(a, w)] or ["x", "bluesky", "youtube"]
    for w in which:
        t0 = now_iso()
        if w == "x":
            n = social.collect_x(budget=a.budget, loop=a.loop)
        elif w == "bluesky":
            n = social.collect_bluesky(since=a.since, full=a.full)
        else:
            n = social.collect_youtube()
        db.log_run(t0, w, n)


def cmd_all(a):
    a.refresh, a.bluesky = False, True
    cmd_roster(a)
    a.since = a.until = a.date = a.zip_file = None; a.mode = "api"; a.redo = False
    cmd_crec(a)
    a.discover, a.pages, a.workers, a.members = False, 1, 8, None
    cmd_press(a)
    a.x = a.bluesky = a.youtube = False; a.full = False; a.budget = 28; a.loop = False
    cmd_social(a)


def cmd_bills(a):
    t0 = now_iso()
    n = bills.collect(since=a.since, until=a.until, congress=a.congress, limit=a.limit,
                      bills=a.bill.split(",") if a.bill else None)
    db.log_run(t0, "bills", n)


def cmd_hearings(a):
    t0 = now_iso()
    n = hearings.collect(since=a.since, congress=a.congress, limit=a.limit,
                         packages=a.package.split(",") if a.package else None)
    db.log_run(t0, "chrg", n)


def cmd_committee(a):
    t0 = now_iso()
    n = committee.collect(since=a.since, limit=a.limit)
    db.log_run(t0, "cmte", n)


def cmd_newsletters(a):
    t0 = now_iso()
    n = newsletters.collect()
    db.log_run(t0, "newsletter", n)


def cmd_ytx(a):
    t0 = now_iso()
    n = ytx.collect(since=a.since, limit=a.limit, retry=a.retry)
    db.log_run(t0, "ytx", n)


def cmd_watch(a):
    for x in watch.run(weeks=a.weeks):
        print(x)


def cmd_votes(a):
    for x in votes_watch.run():
        print(x)


def cmd_health(a):
    for x in health.run(fix=not a.no_fix):
        print(x)


def cmd_status(a):
    c = db.connect()
    print("members:", c.execute("SELECT count(*) FROM members WHERE current=1").fetchone()[0], "current,",
          c.execute("SELECT count(*) FROM members").fetchone()[0], "total")
    for col in ("website", "twitter", "youtube_id", "bluesky"):
        print(f"  with {col:11s}", c.execute(f"SELECT count(*) FROM members WHERE current=1 AND {col} IS NOT NULL").fetchone()[0])
    print("sites with feed/listing:", c.execute(
        "SELECT count(*) FROM sites WHERE feed_url IS NOT NULL OR listing_url IS NOT NULL").fetchone()[0],
        "| failed:", c.execute("SELECT count(*) FROM sites WHERE last_error IS NOT NULL").fetchone()[0])
    print("\ndocuments by type:")
    for r in c.execute("SELECT doc_type, count(*), min(date), max(date), count(DISTINCT bioguide) FROM documents GROUP BY 1"):
        print(f"  {r[0]:16s} {r[1]:>9,}  {r[2]} .. {r[3]}  members={r[4]}")
    print("\nCREC days done:", c.execute("SELECT count(*), min(date), max(date) FROM crec_days").fetchone()[:])
    print("\nlast runs:")
    for r in c.execute("SELECT started, task, n_new FROM runs ORDER BY started DESC LIMIT 8"):
        print(f"  {r[0]}  {r[1]:8s} +{r[2]}")


def main():
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("roster"); p.add_argument("--refresh", action="store_true"); p.add_argument("--bluesky", action="store_true")
    p = sp.add_parser("crec")
    p.add_argument("--since"); p.add_argument("--until"); p.add_argument("--date"); p.add_argument("--zip-file")
    p.add_argument("--mode", default="api", choices=["api", "zip"]); p.add_argument("--redo", action="store_true")
    p = sp.add_parser("press")
    p.add_argument("--discover", action="store_true"); p.add_argument("--pages", type=int, default=1)
    p.add_argument("--members"); p.add_argument("--workers", type=int, default=8); p.add_argument("--since")
    p = sp.add_parser("social")
    for w in ("x", "bluesky", "youtube", "full"):
        p.add_argument(f"--{w}", action="store_true")
    p.add_argument("--since"); p.add_argument("--budget", type=int, default=28)
    p.add_argument("--loop", action="store_true", help="X only: keep polling, sleeping between rate windows")
    p = sp.add_parser("watch"); p.add_argument("--weeks", type=int, default=14)
    sp.add_parser("votes")
    p = sp.add_parser("health"); p.add_argument("--no-fix", action="store_true")
    sp.add_parser("newsletters")
    p = sp.add_parser("bills")
    p.add_argument("--since"); p.add_argument("--until"); p.add_argument("--congress", type=int)
    p.add_argument("--bill"); p.add_argument("--limit", type=int)
    p = sp.add_parser("committee"); p.add_argument("--since"); p.add_argument("--limit", type=int)
    p = sp.add_parser("hearings")
    p.add_argument("--since"); p.add_argument("--congress", type=int); p.add_argument("--package")
    p.add_argument("--limit", type=int)
    p = sp.add_parser("ytx")
    p.add_argument("--since"); p.add_argument("--limit", type=int, default=200)
    p.add_argument("--retry", action="store_true")
    sp.add_parser("all"); sp.add_parser("status")
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()
