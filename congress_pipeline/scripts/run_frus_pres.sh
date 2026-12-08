#!/bin/bash
# The President's PRIVATE record from FRUS (Michael, Dec 8 2026: "lets also get PRIVATe. SO use FRUS. And just note
# whenever the president notes what theyd like to do"). Built by frus_president.py: his letters and messages, his own
# turns in meetings and calls, and government records of what he said, decided, ordered or wanted.
#   crises: 5,546 units over 135 CSUMF crises  (run frus_pres_crises, family pres_private, tag fq)
#   wars:   3,794 units, WWI 283, WWII 1,263, Korea 172, Vietnam 2,076  (runs war_<war>_pres_private, tags x1q x2q xkq xvq;
#           CSUMF war instrument + timeline, as in the other war files; FRUS has no Gulf/Afghanistan/Iraq volumes)
# Coded three-way (tri) AND 8-point in one pass by Luna, Gemini, Grok; Opus tiebreak on three-way splits only (TB_ONE=0).
# Estimate ~$50-55 (Grok ~$34, Gemini ~$11, Luna ~$4, Opus ~$3-5). SUBMIT NEEDS MICHAEL'S TYPED OK naming it and the amount.
# Run on the Mac from ~/css-relabel (.env, war_batch.py, <war>_war_prompt*.py modules, data/, out/):
#   cd ~/css-relabel && caffeinate -i bash "$SRC/run_frus_pres.sh" setup
#   ... check | submit | status | retrieve | tb_select | tb_submit | tb_status | tb_retrieve | collect
set -u
SRC="$HOME/Dropbox/My Mac (MacBook-Air.attlocal.net)/Downloads/claude_frus_pres_run"
CR="$HOME/css-relabel"
PY="$CR/.venv/bin/python"
K=frus_pres_run
CRUNS="frus_pres_crises"
WRUNS="war_wwi_pres_private war_wwii_pres_private war_korea_pres_private war_vietnam_pres_private"
TAGS="fq x1q x2q xkq xvq"
cd "$CR" || exit 1
cmd="${1:-}"
case "$cmd" in
  setup)
    for t in $TAGS; do ls out/${t}_* 2>/dev/null && { echo "tag $t already used in out/, stop"; exit 3; }; done
    mkdir -p "$CR/$K" && cp "$SRC"/*.py "$CR/$K/" && \
      for f in "$SRC"/*.csv.gz; do b=$(basename "$f" .gz); gunzip -c "$f" > "$CR/$K/$b"; done && \
      wc -l "$CR/$K"/*.csv && ls "$CR/$K" | wc -l ;;
  check)
    CSUMF_CODE="$CR" PROMPT_V=3 "$PY" "$K/frus_pres_check.py" "$CR/$K" > "$CR/$K/frus_pres_check_mac.csv" && \
      diff "$CR/$K/frus_pres_check_mac.csv" "$SRC/frus_pres_prompts_sha256.csv" && echo "fingerprints match (5 runs x 2 schemes)" ;;
  submit|status|retrieve)
    CSUMF_CODE="$CR" PILOT_DIR="$CR/$K" PROMPT_V=3 "$PY" "$K/statements_pilot_batch.py" "$cmd" $CRUNS
    SCHEMES=tri,8item CSUMF_CODE="$CR" PILOT_DIR="$CR/$K" PROMPT_V=3 "$PY" "$K/statements_war_batch.py" "$cmd" $WRUNS ;;
  tb_select|tb_submit|tb_status|tb_retrieve)
    CSUMF_CODE="$CR" PILOT_DIR="$CR/$K" PROMPT_V=3 TB_MODEL=claude-opus-5-5 TB_ONE=0 "$PY" "$K/statements_tiebreak.py" "${cmd#tb_}" $CRUNS
    SCHEMES=tri CSUMF_CODE="$CR" PILOT_DIR="$CR/$K" PROMPT_V=3 TB_BATCH=statements_war_batch TB_MODEL=claude-opus-5-5 TB_ONE=0 "$PY" "$K/statements_tiebreak.py" "${cmd#tb_}" $WRUNS ;;
  collect)
    mkdir -p "$SRC/results"
    for t in $TAGS; do
      for f in out/${t}_luna_tri.jsonl out/${t}_gemini_tri.jsonl out/${t}_grok_tri.jsonl out/${t}_opus_tri.jsonl \
               out/${t}_luna_8item.jsonl out/${t}_gemini_8item.jsonl out/${t}_grok_8item.jsonl; do
        [ -f "$f" ] && cp "$f" "$SRC/results/" && echo "copied $f"
      done
    done
    (cd "$SRC" && zip -qr "$HOME/Downloads/claude_frus_pres_results.zip" results && echo "-> ~/Downloads/claude_frus_pres_results.zip") ;;
  *) echo "usage: run_frus_pres.sh setup|check|submit|status|retrieve|tb_select|tb_submit|tb_status|tb_retrieve|collect"; exit 2 ;;
esac
