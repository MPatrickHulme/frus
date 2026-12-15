"""Self-healing coverage check — the corpus's own redundancy as an error signal.

A member active on one platform but silent on another where they have a known
account is evidence the collector for the silent platform broke for them, not
evidence of silence. Flags: (1) members with tweets in the last WINDOW days but
zero press docs despite a working site record -> site re-queued for discovery
(template probably changed); (2) sites whose last_error is set -> re-queued;
(3) sources whose trailing-week volume fell >80% vs the prior 3-week mean ->
collector failure flag. Re-queue = clearing the sites row so press discovery
retries it on the next run; everything else is log/report only.
"""
import datetime

from . import db
from .util import log

WINDOW = 30


def run(fix=True):
    c = db.connect()
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=WINDOW)).isoformat()
    flags, requeue = [], []

    active_x = {r[0] for r in c.execute(
        "SELECT DISTINCT bioguide FROM documents WHERE source='x' AND date>=?", (since,))}
    has_press = {r[0] for r in c.execute(
        "SELECT DISTINCT bioguide FROM documents WHERE source='press' AND date>=?", (since,))}
    known_site = {r[0] for r in c.execute(
        "SELECT bioguide FROM sites WHERE feed_url IS NOT NULL OR listing_url IS NOT NULL")}
    silent = sorted((active_x & known_site) - has_press)
    if silent:
        flags.append(f"HEALTH press-silent: {len(silent)} members tweet but have no press "
                     f"docs in {WINDOW}d despite a known site -> re-discovering their sites")
        requeue += silent

    err_sites = [r[0] for r in c.execute("SELECT bioguide FROM sites WHERE last_error IS NOT NULL")]
    if err_sites:
        flags.append(f"HEALTH site-errors: {len(err_sites)} sites carry last_error -> re-discovering")
        requeue += err_sites

    for (src,) in c.execute("SELECT DISTINCT source FROM documents"):
        if src in ("chrg", "bills"):
            # dated by hearing held date / signing date, which arrive in bursts months late: a
            # dated-volume drop says nothing about the collector. Check their runs instead (below).
            continue
        wk = lambda i: ((today - datetime.timedelta(days=7 * (i + 1))).isoformat(),
                        (today - datetime.timedelta(days=7 * i)).isoformat())
        n = lambda a, b: c.execute("SELECT COUNT(*) FROM documents WHERE source=? AND date>=? AND date<?",
                                   (src, a, b)).fetchone()[0]
        last = n(*wk(0))
        prior = [n(*wk(i)) for i in (1, 2, 3)]
        mean = sum(prior) / 3
        if mean >= 20 and last < 0.2 * mean:
            flags.append(f"HEALTH volume-drop {src}: {last} docs last 7d vs {mean:.0f} mean "
                         f"prior 3wk -> collector may be broken")

    for task in ("bills", "chrg"):
        r = c.execute("SELECT max(started) FROM runs WHERE task=?", (task,)).fetchone()[0]
        if r and r < (today - datetime.timedelta(days=3)).isoformat():
            flags.append(f"HEALTH stale {task}: last run {r[:10]} -> collector not running")

    if fix and requeue:
        c.executemany("DELETE FROM sites WHERE bioguide=?", [(b,) for b in set(requeue)])
        c.commit()
        log.info("health: cleared %d site rows for re-discovery", len(set(requeue)))
    for f in flags:
        log.warning("health: %s", f)
    if not flags:
        log.info("health: all sources look structurally healthy")
    return flags
