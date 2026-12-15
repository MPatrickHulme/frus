#!/bin/bash
# Test the two new collectors in a THROWAWAY copy (~/congress-corpus-test). The live ~/congress-corpus code, DB and
# crontab are not touched: the live DB is only read (members/terms copied out via a read-only URI).
# Usage: bash test_on_mac.sh <dir holding this kit>
set -euo pipefail
KIT="$1"; LIVE=~/congress-corpus; T=~/congress-corpus-test
rm -rf "$T"; mkdir -p "$T/data" "$T/logs"
rsync -a --exclude data --exclude logs --exclude .venv --exclude '.env' --exclude '*.bak*' "$LIVE/" "$T/"
ln -s "$LIVE/.venv" "$T/.venv"; ln -s "$LIVE/.env" "$T/.env"
cp "$KIT/congress-corpus/cc/"{apikeys,bills,hearings,health}.py "$T/cc/"
cp "$KIT/congress-corpus/"{collect.py,export.py,probe_committee_docs.py} "$T/"
cd "$T"
.venv/bin/python - <<'PY'
import sqlite3
src = sqlite3.connect("file:" + __import__("os").path.expanduser("~/congress-corpus/data/corpus.sqlite") + "?mode=ro", uri=True)
import sys; sys.path.insert(0, "."); from cc import db
c = db.connect()
for t in ("members", "terms"):
    rows = src.execute(f"SELECT * FROM {t}").fetchall()
    c.executemany(f"INSERT OR REPLACE INTO {t} VALUES({','.join('?'*len(rows[0]))})", rows)
c.commit(); print("copied roster:", c.execute("select count(*) from members").fetchone()[0], "members")
PY
echo "== bills: 60 most recently updated since 2026-12-08"
.venv/bin/python collect.py bills --since 2026-12-08T00:00:00Z --limit 60 2>&1 | tail -5
echo "== hearings: CHRG packages modified since 2026-11-15 (first 25)"
.venv/bin/python collect.py hearings --since 2026-11-15T00:00:00Z --limit 25 2>&1 | grep -E "CHRG|ERROR|Traceback" | tail -40
echo "== probe committee-meeting docs"
.venv/bin/python probe_committee_docs.py --since 2026-11-01T00:00:00Z --max 60 > logs/probe_committee.json 2>logs/probe.err || tail -5 logs/probe.err
echo "== QA tables"
.venv/bin/python - <<'PY'
import sqlite3, json, random
c = sqlite3.connect("data/corpus.sqlite"); c.row_factory = sqlite3.Row
print(dict(c.execute("select source, count(*) from documents group by 1").fetchall()))
print("bill_state:", c.execute("select count(*), sum(n_docs), sum(text_ver is not null), sum(summary_ver is not null) from bill_state").fetchone()[:])
for r in c.execute("select doc_type, count(*) from documents group by 1"): print(" ", r[0], r[1])
random.seed(1)
rows = c.execute("""select d.doc_id, d.bioguide, m.official_full, m.chamber, d.date, d.title, d.meta, substr(d.text,1,160) t
                    from documents d left join members m using(bioguide) where source='chrg'""").fetchall()
print("\nCHRG sample (marker -> member):")
for r in random.sample(rows, min(25, len(rows))):
    mk = json.loads(r["meta"])["marker"]
    print(f"  {r['doc_id']} | {mk} -> {r['official_full']} ({r['chamber']}) | {r['date']} | {r['title'][:60]} | {r['t'][:80]!r}")
pk = {}
for r in rows:
    m = json.loads(r["meta"]); pk[m["package"]] = (m["markers"], m["member_turns"], m["witness_turns"], m["unresolved"], m["chair"])
print("\nper package (markers, member turns, witness turns, unresolved, chair):")
for k, v in sorted(pk.items()): print(" ", k, v)
rows = c.execute("select doc_id, date, title, meta, length(text) n from documents where source='bills'").fetchall()
print("\nbills sample:")
for r in random.sample(rows, min(12, len(rows))):
    m = json.loads(r["meta"]); print(f"  {r['doc_id']} {r['date']} {m['role']} orig={m['original']} n_signers={m['n_signers']} textv={m['text_version']} len={r['n']} | {r['title'][:70]}")
hit = c.execute("select count(*), count(distinct json_extract(meta,'$.bill')) from documents where source='bills' and (title like '%Iran%' or text like '%Iran%')").fetchone()
print("bills mentioning Iran (rows, bills):", hit[:])
PY
echo "== export with --fetched-since"
.venv/bin/python export.py --since 2026-12-08 --fetched-since "$(date -u +%Y-%m-%d)" --out data/export/test.csv.gz | tail -2
echo DONE
