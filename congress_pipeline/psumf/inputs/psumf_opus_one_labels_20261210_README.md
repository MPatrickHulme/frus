# PSUMF Opus tiebreak, one-model-relevant rows (2026-12-10)

`psumf_opus_one_labels.csv` holds one row for each of the 2,515 uids in `psumf_one_rel_uids.csv`. Columns: uid, opus_tri_class (support/oppose/mixed/irrelevant, blank if unparsed), source, model, batch_id, plus tag, set and setting.
Rule, as in CSUMF: `ensemble_tb` takes Opus's label on split3 AND one_rel rows, and falls back to the 2-of-3 ensemble label where Opus has no parsed answer.

## Sources
| set / setting | rows | source | where |
|---|---|---|---|
| crises public (UCSB app-) | 1,146 | existing_round2 | Dec 9 new-media one_rel pass (nm_one.sh), out/ap_opus_one_tri.jsonl |
| wars public (UCSB app-) | 401 | existing_round2 | out/x{2,k,v,g,a,i}p_opus_one_tri.jsonl |
| crises private (FRUS) | 593 | new_20261210 | out/fq_opus_one_tri.jsonl |
| wars private (FRUS) | 375 | new_20261210 | out/x1q (38), x2q (134), xkq (17), xvq (186) _opus_one_tri.jsonl |

The model labels in the input list match the three model files in ~/css-relabel/out for all 2,515 uids. Selecting with statements_tiebreak_one.py (TB_ONLY=one_rel, TB_ROUND=one) on the frus_pres kit gave exactly the 968 private uids in the list.

## Labels
- crises private: 67 support, 134 oppose, 21 mixed, 370 irrelevant, 1 unparsed
- crises public: 153 support, 291 oppose, 39 mixed, 662 irrelevant, 1 unparsed
- wars private: 15 support, 26 oppose, 7 mixed, 327 irrelevant
- wars public: 16 support, 8 oppose, 1 mixed, 376 irrelevant

Unparsed (2 rows; they fall back to the ensemble label, as in CSUMF): 168:frus1958-60v09-d8_pres (new batch) and 10120:app-254054 (Dec 9 round 2).

## New batches (claude-opus-5-5, effort low, Message Batches API; served model checked: claude-opus-5-5)
| run | tag | n | batch | measured $ |
|---|---|---|---|---|
| frus_pres_crises | fq | 593 | msgbatch_01EoCTvkVYTcBLxfzqd13j5P | 1.60 |
| war_wwi_pres_private | x1q | 38 | msgbatch_01QwoVMpT56fT9vW7ikbDFXn | 0.18 |
| war_wwii_pres_private | x2q | 134 | msgbatch_01QSm8DFjKe7qQqBxqw2zzxp | 0.65 |
| war_korea_pres_private | xkq | 17 | msgbatch_019iGaCWABNqF5CdKpqXZedX | 0.09 |
| war_vietnam_pres_private | xvq | 186 | msgbatch_01PVHi1CqYx7o9xwUQXgdfNq | 0.96 |
Total measured spend **$3.48** for 968 answers ($3.60 per 1k). Ledger: ~/css-relabel/tb_ledger_psumf_20261210.json. Cap set: $15 (approved: up to $25).

## Prompts
The prompts are the same as in the original coding (statements_pilot_prompts / statements_war_prompts, PROMPT_V=3, family pres_private, tri system prompt), and the same as in the Dec 8 Opus split3 pass. I re-ran frus_pres_check.py before submitting, and its output matches frus_pres_prompts_sha256.csv from the Dec 8 kit byte for byte. The tri system-prompt sha256 values:
- fq ee34bd08334f164eaab40f528cdcac5b34e195ec2168f92f1bb5950b58d7529a
- x1q e78d4819deec8a470416c961ebd169a33f9fa8efc765815c6bb3e71d1f85bc1d
- x2q c43aa6caf32c042003f2e0179dd2717fab8fd781184df30a420c0af7a1eed5b6
- xkq 292437c29fceb3d8396c99920f78398e17ec12a33d39961049b87cc889606e18
- xvq 8ef9ed2258092b216c2f086d6efa01966e9d6253806e7a52ab7489b2ba95a494
The UCSB rows reuse the Dec 9 round-2 labels, which were made with the original new-media prompts through nm_one.sh.

## Run
I added two files to ~/css-relabel/frus_pres_run: statements_tiebreak_one.py and tb_ledger.py, copied unchanged from full_run. Nothing in 01_masters was touched.
