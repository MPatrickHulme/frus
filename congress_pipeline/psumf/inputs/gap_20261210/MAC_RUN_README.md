# PSUMF UCSB gap coding, Dec 10 2026: results

Two runs of UCSB Presidency Project documents that the Dec 8 build left out. Both use the same prompts as the UCSB `ap` run:
- prompt family `pres`
- `PROMPT_V=3`
- tri and 8item schemes
- the as-run `~/css-relabel/full_run/statements_pilot_batch.py` and `statements_pilot_prompts.py`, through `psumf_gap_batch.py`

| run | tag | corpus | units | crises | approval |
|---|---|---|---|---|---|
| gap_pres | apg | gap_corpus_pres_new.csv | 13,678 | 78 (no UCSB row before) | Michael, "OK PSUMF UCSB gap coding up to $110", Dec 10 15:33 UTC |
| gap_cov_pres | apc | gap_corpus_pres_cov.csv | 3,590 | 57 (already had UCSB rows) | Michael, "OK PSUMF UCSB extra coding up to $30", Dec 10 15:47 UTC |

**Prompt check (before any submission).** I downloaded the request file that OpenAI received for the `ap` run (batch chunk 0, tri and 8item). These all match what this wrapper builds:
- the system prompt
- the response format
- the max tokens
- the user prompt rebuilt for 200 `ap` units, with 200 of 200 identical

## Files

- `{apg,apc}_{luna,gemini,grok}_{tri,8item}.jsonl`: the three models' labels, keyed by speech_id, in the war_batch format.
- `{apg,apc}_opus_tri.jsonl`: the Opus tiebreak, `claude-opus-5-5`, effort low, `TB_ONE=1` (split3 + one_rel). The same system and user prompt as the tri pass.
- `tb_{apg,apc}.csv`: the final tiebreak selection, from `statements_tiebreak.py select` with complete Grok labels.
- `{apg,apc}_grok_missing.json`: the units with no Grok label (see the failures section).
- `ledger_psumf_gap_20261210.json` (apg, cap $110) and `ledger_psumf_gap_cov_20261210.json` (apc, cap $30), both in `tb_ledger.py` format.

## Models

| provider | requested | served |
|---|---|---|
| Luna | gpt-5.6-luna | not recorded in the outputs |
| Gemini | gemini-3.5-flash-lite | not recorded in the outputs |
| Grok | grok-4-fast-non-reasoning | `grok-4.3`, as xAI's results report. The Dec 8 `ap` batches also report `grok-4.3`, so this matches `ap`. |
| Opus | claude-opus-5-5 | claude-opus-5-5 for every result |

## Counts

**apg, 13,678 units**

| model / scheme | rows | errors | labels |
|---|---|---|---|
| luna tri | 13,678 | 0 | irrelevant 8,527, support 3,882, oppose 1,126, mixed 143 |
| gemini tri | 13,678 | 1 | irrelevant 10,833, support 2,528, oppose 222, mixed 94 |
| grok tri | 13,674 | 0 | irrelevant 10,838, support 2,324, oppose 401, mixed 111 |
| luna 8item | 13,678 | 0 | 5,859 relevant |
| gemini 8item | 13,678 | 0 | 2,982 relevant |
| grok 8item | 13,677 | 0 | 1,240 relevant |
| opus tri | 2,236 | 1 | irrelevant 1,170, oppose 647, support 286, mixed 132 |

The final tiebreak selection is 2,218 units: 148 split3 and 2,070 one_rel.

**apc, 3,590 units**

| model / scheme | rows | errors | labels |
|---|---|---|---|
| luna tri | 3,590 | 0 | irrelevant 1,782, support 1,517, oppose 253, mixed 38 |
| gemini tri | 3,590 | 2 | irrelevant 2,387, support 1,102, oppose 60, mixed 39 |
| grok tri | 3,589 | 0 | irrelevant 2,386, support 1,063, oppose 123, mixed 17 |
| luna 8item | 3,590 | 0 | 1,961 relevant |
| gemini 8item | 3,590 | 1 | 1,269 relevant |
| grok 8item | 3,590 | 0 | 767 relevant |
| opus tri | 522 | 0 | oppose 213, irrelevant 211, support 78, mixed 20 |

The tiebreak selection is 522 units: 32 split3 and 490 one_rel.

## Failures and deviations

1. **Grok.** All 48 batches waited in xAI's queue for about 90 minutes. Each then finished except for a stuck tail of 9 to 13 requests, and xAI cancelled 199 apg tri and 9 apg 8item requests without giving a reason.
   - war_batch only collects a Grok batch once it has a result for every request, so these batches would never have been collected.
   - I ran `gap_grok_fill.py` to harvest every finished result and resend only the missing units as one "fill" batch per run and scheme, with identical requests: apg 456 tri + 201 8item, apc 72 tri + 55 8item.
   - The fill batches had stuck tails too. I collected them with `gap_grok_fill_harvest.py`.
   - Six units have no Grok label: apg 4 tri and 1 8item, apc 1 tri. They are listed in the `*_grok_missing.json` files.
   - The account was never short of credit. The key and team are not blocked, and a test call succeeded.
2. **The mistaken fill batch (my error).** My first harvest of apg 8item stopped at a results page that had no results, so I resent 7,906 units, most of them already coded (batch_38bc6918…).
   - I cancelled that batch within minutes: 6,000 requests were cancelled and about 726 had already started.
   - I re-harvested with page retries and sent the correct 201-unit fill.
   - In the ledger this batch is costed at 726 units.
3. **apg Opus sent early (my error).** A retrieve loop I believed was stopped submitted the apg Opus batch at 18:05 UTC, while 456 units still had no Grok tri label. It sent 2,231 units and cost $6.82 measured.
   - After Grok was complete, I re-ran select. Only 5 more units needed Opus; `gap_opus_delta.py` sent them with the identical request build and appended them to `apg_opus_tri.jsonl` ($0.03).
   - 18 units in the first batch are no longer selected. Their Opus labels stay in the file but are not used: the tiebreak uses Opus only for units in `tb_apg.csv`.
4. **Parse errors.** Gemini tri has 1 apg and 2 apc; Opus has 1 apg (unparsed).

## Cost

The Opus figures are measured from token usage at batch prices ($2/$10 per million tokens, cache upper bound).

The three-model figures are **estimates**: the Dec 8 cost per 1,000 units scaled by mean prompt size (tri $1.03 at 8,401 characters, 8item $1.54 at 11,920), split by provider share. The outputs store no token usage.

| run | Luna | Gemini | Grok | Opus (measured) | total | cap |
|---|---|---|---|---|---|---|
| apg | ~$10.17 | ~$0.37 | ~$27.98 (fills included) | $6.85 | **~$45.37** | $110 |
| apc | ~$2.65 | ~$0.10 | ~$7.03 (fills included) | $1.49 | **~$11.26** | $30 |

Run folder: `~/css-relabel/psumf_gap_run/`. It holds the corpora, the wrapper, the loop, the fill and delta scripts, and the logs.
