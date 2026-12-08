#!/bin/bash
# STEP 2 of the new-media WAR files: hearings found by the new war-year ProQuest searches (Dec 8 2026), first-person
# statements only, crisis hearing screen applied (core/related hearings only, war_hearing_relevance.py). 118,156 units in 7 runs warh_<war>_first (tags y<W>f), coded three-way (tri) AND 8-item in one pass,
# Opus tiebreak on three-way splits (tri only, TB_ONE=0). Same prompts as war_<war>_first (system sha256 identical; see
# warh8_prompts_sha256.csv). Estimated ~$400 (Grok ~$242, Gemini ~$128, Luna ~$24, Opus ~$5); Michael approved up to $585 (Dec 8 18:03 UTC). Submit needs Michael's typed OK.
# Run on the Mac from ~/css-relabel (.env, war_batch.py, <war>_war_prompt*.py modules, data/, out/):
#   cd ~/css-relabel && caffeinate -i bash "$SRC/run_war2.sh" setup
#   ... check | submit | status | retrieve | tb_select | tb_submit | tb_status | tb_retrieve | collect
set -u
SRC="$HOME/Dropbox/My Mac (MacBook-Air.attlocal.net)/Downloads/claude_war2_run"
CR="$HOME/css-relabel"
PY="$CR/.venv/bin/python"
K=war2_run
RUNS="warh_wwi_first warh_wwii_first warh_korea_first warh_vietnam_first warh_gulf_first warh_afghanistan_first warh_iraq_first"
TAGS="y1f y2f ykf yvf ygf yaf yif"
export SCHEMES="${SCHEMES:-tri,8item}"
cd "$CR" || exit 1
cmd="${1:-}"
case "$cmd" in
  setup)
    for t in $TAGS; do ls out/${t}_* 2>/dev/null && { echo "tag $t already used in out/, stop"; exit 3; }; done
    mkdir -p "$CR/$K" && cp "$SRC"/*.py "$CR/$K/" && \
      for f in "$SRC"/*.csv.gz; do b=$(basename "$f" .gz); gunzip -c "$f" > "$CR/$K/$b"; done && \
      wc -l "$CR/$K"/*.csv | tail -1 && ls "$CR/$K" | wc -l ;;
  check)
    CSUMF_CODE="$CR" PREFIX=warh "$PY" "$K/war8_check.py" "$CR/$K" > "$CR/$K/warh8_check_mac.csv" && \
      diff "$CR/$K/warh8_check_mac.csv" "$SRC/warh8_prompts_sha256.csv" && echo "8-item fingerprints match (7 runs)" ;;
  submit|status|retrieve)
    CSUMF_CODE="$CR" PILOT_DIR="$CR/$K" "$PY" "$K/statements_war_batch.py" "$cmd" $RUNS ;;
  tb_select|tb_submit|tb_status|tb_retrieve)
    SCHEMES=tri CSUMF_CODE="$CR" PILOT_DIR="$CR/$K" TB_BATCH=statements_war_batch TB_MODEL=claude-opus-5-5 TB_ONE=0 "$PY" "$K/statements_tiebreak.py" "${cmd#tb_}" $RUNS ;;
  collect)
    mkdir -p "$SRC/results"
    for t in $TAGS; do
      for f in out/${t}_luna_tri.jsonl out/${t}_gemini_tri.jsonl out/${t}_grok_tri.jsonl out/${t}_opus_tri.jsonl \
               out/${t}_luna_8item.jsonl out/${t}_gemini_8item.jsonl out/${t}_grok_8item.jsonl; do
        [ -f "$f" ] && cp "$f" "$SRC/results/" && echo "copied $f"
      done
    done ;;
  *) echo "usage: run_war2.sh setup|check|submit|status|retrieve|tb_select|tb_submit|tb_status|tb_retrieve|collect"; exit 2 ;;
esac
