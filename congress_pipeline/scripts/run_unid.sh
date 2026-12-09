#!/bin/bash
# Unidentified hearing turns (Dec 9 2026). Michael typed "OK code unidentified hearing turns $15" (08:50 UTC).
# 4,272 hearing / executive-session turns whose speaker the parser could not tie to one lawmaker (unid_build.py; 194
# tied to a member through committee rosters, the rest keep blank member columns as the CR masters do):
#   crises  unid_first        tag uf    1,817 units  (statements_pilot_batch, 'first' family, prompt v3)
#   wars    warn_<war>_first  tags z<W>f 2,455 units (statements_war_batch, '<war>:first'; Vietnam 1,909)
# Three-way AND 8-item on Luna, Gemini, Grok; Opus tiebreak on three-way splits only (tri, TB_ONE=0), as in the full run
# and the war runs. Same prompts as all_first and war_<war>_first: 'check' must show identical fingerprints.
# Estimate ~$13 (crises ~$4.7, wars ~$8.1, Opus tiebreak under $0.5); cap $15: stop and report instead of going over.
# Run on the Mac from ~/css-relabel (.env, war_batch.py, <war>_war_prompt*.py modules, data/, out/):
#   cd ~/css-relabel && caffeinate -i bash "$SRC/run_unid.sh" setup
#   ... check | submit | status | retrieve | tb_select | tb_submit | tb_status | tb_retrieve | collect
set -u
SRC="$HOME/Dropbox/My Mac (MacBook-Air.attlocal.net)/Downloads/claude_unid_run"
CR="$HOME/css-relabel"
PY="$CR/.venv/bin/python"
K=unid_run
OLD="$CR/war2_run"     # prompt modules of the Dec 8 runs (statements_pilot_prompts.py identical to full_run's)
CRUNS="unid_first"
WRUNS="warn_wwi_first warn_wwii_first warn_korea_first warn_vietnam_first warn_gulf_first warn_afghanistan_first warn_iraq_first"
TAGS="uf z1f z2f zkf zvf zgf zaf zif"
export SCHEMES="${SCHEMES:-tri,8item}"
cd "$CR" || exit 1
cmd="${1:-}"
case "$cmd" in
  setup)
    for t in $TAGS; do ls out/${t}_* 2>/dev/null && { echo "tag $t already used in out/, stop"; exit 3; }; done
    mkdir -p "$CR/$K" && cp "$SRC"/*.py "$CR/$K/" && \
      for f in "$SRC"/*.csv.gz; do b=$(basename "$f" .gz); gunzip -c "$f" > "$CR/$K/$b"; done && \
      wc -l "$CR/$K"/*.csv | tail -1 && ls "$CR/$K" ;;
  check)
    SCRIPTS="$CR/$K" CSUMF_CODE="$CR" "$PY" "$K/unid_check.py" "$CR/$K" > "$CR/$K/unid_check_new.csv" && \
    SCRIPTS="$OLD" CSUMF_CODE="$CR" "$PY" "$K/unid_check.py" "$CR/$K" > "$CR/$K/unid_check_old.csv" && \
      diff "$CR/$K/unid_check_new.csv" "$CR/$K/unid_check_old.csv" && cat "$CR/$K/unid_check_new.csv" && \
      echo "prompts identical to the Dec 8 runs (8 runs x tri, 8item)" ;;
  submit|status|retrieve)
    CSUMF_CODE="$CR" PILOT_DIR="$CR/$K" PROMPT_V=3 "$PY" "$K/statements_pilot_batch.py" "$cmd" $CRUNS
    CSUMF_CODE="$CR" PILOT_DIR="$CR/$K" "$PY" "$K/statements_war_batch.py" "$cmd" $WRUNS ;;
  tb_select|tb_submit|tb_status|tb_retrieve)
    SCHEMES=tri CSUMF_CODE="$CR" PILOT_DIR="$CR/$K" PROMPT_V=3 TB_MODEL=claude-opus-5-5 TB_ONE=0 \
      "$PY" "$K/statements_tiebreak.py" "${cmd#tb_}" $CRUNS
    SCHEMES=tri CSUMF_CODE="$CR" PILOT_DIR="$CR/$K" TB_BATCH=statements_war_batch TB_MODEL=claude-opus-5-5 TB_ONE=0 \
      "$PY" "$K/statements_tiebreak.py" "${cmd#tb_}" $WRUNS ;;
  collect)
    mkdir -p "$SRC/results"
    for t in $TAGS; do
      for f in out/${t}_luna_tri.jsonl out/${t}_gemini_tri.jsonl out/${t}_grok_tri.jsonl out/${t}_opus_tri.jsonl \
               out/${t}_luna_8item.jsonl out/${t}_gemini_8item.jsonl out/${t}_grok_8item.jsonl; do
        [ -f "$f" ] && cp "$f" "$SRC/results/" && echo "copied $f"
      done
    done ;;
  *) echo "usage: run_unid.sh setup|check|submit|status|retrieve|tb_select|tb_submit|tb_status|tb_retrieve|collect"; exit 2 ;;
esac
