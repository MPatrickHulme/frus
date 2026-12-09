# Per-crisis congressional sentiment pipeline

For each crisis in CSUMF v2 (`CSUMF_Crises_v2.csv`, deduped on `crisno`), gathers
evidence of lawmakers' positions on using force and of discussion about those
positions, from five source families, into two tables that stack with the
FRUS pilot:

* `<crisno>_lawmaker_positions.csv`: one row per lawmaker per piece of evidence.
  Keys: `crisno`, `icpsr`, `bioguide_id`. `stance` is hawk / supports_admin /
  dove / unclear; `position_category` keeps the fine-grained code.
* `<crisno>_sentiment_log.csv`: passages discussing lawmakers' anticipated or
  actual attitudes (`anticipated_or_actual`, `direction`).

`source_family` is one of `rollcall`, `bill`, `hearing`, `newspaper`, `cq`, `frus`.
Congressional Record floor speech is deliberately excluded (already in CSUMF).

## Modules

| family | module | how |
|---|---|---|
| rollcall | `csp/votes.py` | Reuses Michael's verified tagged votes (`07_aux/vote_data_v3.csv`, F/A coding) plus hand-coded additions in `keywords/added_votes.csv` (status `proposed`). Expands each roll call to member rows from Voteview. Stance: with the president's recorded Voteview position = supports_admin; against it on the pro-force side = hawk; anti-force = dove. With no presidential position, pro-force is guessed supports_admin and flagged. `candidate_votes()` keyword-searches every roll call in the crisis window for votes to add. |
| cq / hearing / newspaper | `csp/records.py` | Source text is read through the browser (subscriptions via UF), saved under `data/raw/<family>/<id>.txt` (not committed), and extracted to `extracts/<crisno>_<family>_<id>.json`. `records.build` resolves names to ICPSR/bioguide for the sitting Congress and checks every quote verbatim against the saved text (`quote_verified`). |
| bill | not built yet | congress.gov API (1973+) needs network access. |
| frus | `csp/run.py --merge-frus` | Pulls in the pilot tables. |

`csp/ids.py` does name matching (`match_method`: exact, surname+state,
surname_unique, ambiguous, none).

## Run

```
export CSUMF_DIR=/path/to/CSUMF_WARS_RELEASE
python -m csp.run 10104
python -m csp.run 196 --merge-frus cmc_frus_lawmaker_positions.csv cmc_frus_sentiment_log.csv
```

## Network note (2026-12-05)

voteview.com, api.congress.gov and govinfo.gov were blocked from both the
cloud container and the Mac sandbox. `csp/voteview.py` falls back to
`data/voteview/*_votes_partial.csv`, which were pulled through Chrome on
voteview.com (fetch the CSV in-page, filter to the needed roll calls, render
as page text). Once the hosts are allowlisted, the full files download
automatically and the partials are ignored.

## Known limits

* Vote-based stance misreads members who voted against a measure because it
  was too weak (e.g. Prouty on S.J.Res. 230 is coded dove from his vote; CQ
  shows him as a hawk). Reconcile with text evidence per lawmaker.
* Window = crisis start minus 60 days to end plus 60 days (a guess, in
  `config.py`).
* Position categories added beyond the pilot: `opposes_force_favors_withdrawal`,
  `favors_limits_on_force`, `procedural_war_powers`.
