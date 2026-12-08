#!/usr/bin/env bash
# Recreate, from the frozen project files, the paths the statement-build scripts read (Dec 8 2026), so that every
# command in the replication README runs unchanged on a fresh machine.
#   PF    project files root        (default /mnt/project-files)
#   SB    scratch / build root      (default /home/user/sb; the scripts' defaults point here)
#   REPO  clone of MPatrickHulme/frus, branch claude/project-thread-pgbkdc (default /home/user/frus)
# FRUS volumes are the repo's volumes/*.xml; pilot_build.py reads /home/user/frus/volumes, so clone the repo there or
# symlink it. Needs ~6 GB free.
set -euo pipefail
PF=${PF:-/mnt/project-files}
SB=${SB:-/home/user/sb}
REPO=${REPO:-/home/user/frus}
S=$PF/congress_pipeline/statements_csumf
mkdir -p "$SB" "$REPO/congress_pipeline/data"

echo "repo data/ (exec 1951-52/1967-68, congress.gov cache, bill texts, voteview, pilot inputs, raw pilot texts)"
tar xzf "$PF/congress_pipeline/inputs_frozen/container_data_inputs.tgz" -C "$REPO/congress_pipeline/data"
# report and bill inputs the scripts read from data/ are the project-file copies
mkdir -p "$REPO/congress_pipeline/data/pq_reports" "$REPO/congress_pipeline/data/pq_bills"
cp -n "$PF"/congress_pipeline/reports_all/*.csv "$PF"/congress_pipeline/reports_all/report_text.jsonl.gz "$REPO/congress_pipeline/data/pq_reports/" 2>/dev/null || true

echo "Kennedy tapes, OCR of Michael's hearing PDFs -> /home/user/cmc_full/txt"
tar xzf "$S/inputs_local/cmc_full_txt.tgz" -C /home/user

echo "CSUMF inputs copy -> $SB/in"
tar xzf "$S/intermediates/csumf_inputs_copy.tgz" -C "$SB"

echo "CSUMF 06_code (base prompts, war prompts, war_batch.py) -> $SB/code06x/06_code   (export CSUMF_CODE=$SB/code06x/06_code)"
tar xzf "$S/intermediates/csumf_06_code.tgz" -C "$SB"

echo "hearing parse + build v2.4 -> $SB/h24, $SB/final24, $SB/ids_core_related.txt"
tar xzf "$S/intermediates/hearing_build_v24.tgz" -C "$SB"

echo "war re-parse -> $SB/war"
tar xzf "$S/intermediates/war_parse.tgz" -C "$SB"

echo "hearing build v2.3 (Dec 7 pilots) -> $SB/final23"
mkdir -p "$SB/final23"
for f in "$PF"/congress_pipeline/statements_csumf/hearings_core_related_v23/*.csv.gz; do
  b=$(basename "$f" .gz); case "$b" in *sidecar*) cp "$f" "$SB/final23/";; *) gunzip -c "$f" > "$SB/final23/$b";; esac
done

echo "full-run merged folder -> $SB/full24 (statement file + coded corpora)"
mkdir -p "$SB/full24"
for f in "$S"/full_run/data/*.csv.gz; do gunzip -c "$f" > "$SB/full24/$(basename "$f" .gz)"; done
cp "$S/full_run/data/all_merge_log.json" "$SB/full24/"
for f in "$S"/full_run/kit/all_corpus_*.csv.gz; do gunzip -c "$f" > "$SB/full24/$(basename "$f" .gz)"; done

echo "war merged folder -> $SB/war_all"
mkdir -p "$SB/war_all"
for f in "$S"/war_run/data/*.csv.gz; do gunzip -c "$f" > "$SB/war_all/$(basename "$f" .gz)"; done
cp "$S"/war_run/data/*.json "$S"/war_run/data/war_csumf_outside_window.csv "$SB/war_all/" 2>/dev/null || true
for f in "$S"/war_run/kit/war_corpus_*.csv.gz; do gunzip -c "$f" > "$SB/war_all/$(basename "$f" .gz)"; done

echo "model labels -> $SB/res_full, $SB/res_full_g, $SB/res_war"
tar xzf "$S/full_run/results/res_full_luna_gemini.tgz" -C "$SB"
tar xzf "$S/full_run/results/res_full_grok_partial_ensemble.tgz" -C "$SB"
tar xzf "$S/war_run/results/res_war_luna_gemini.tgz" -C "$SB"

[ -d /home/user/frus/volumes ] || echo "NOTE: /home/user/frus/volumes missing: clone the repo to /home/user/frus or symlink it"
echo "done"
