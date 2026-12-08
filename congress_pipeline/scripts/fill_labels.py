#!/usr/bin/env python3
"""Fill the CSUMF label columns of a new-media master from unit-level label exports.

Usage:
  fill_labels.py CSUMF.csv[.gz] SIDECAR.csv[.gz] OUT_PREFIX LABELS.csv[.gz] [LABELS2 ...]

  CSUMF     102-column new-media file (all_csumf.csv.gz for crises, war_csumf_all.csv.gz for wars)
  SIDECAR   its sidecar (uid, unit, family, source ...). A row's unit is `unit` when set
            (bills and report views: one unit -> every sponsor / cosponsor / signer row), else uid.
  LABELS    unit-level exports from the coding runs, keyed by speech_id, with the CSUMF label
            column names (grok/luna/gemini _tri_* and _8_*, ensemble_*, *_Model, *_run_date) plus
            extras tb_tri_class, ens_tb_class, ens_tb_num, split_kind, grok_pending. Later files
            override earlier ones for the same speech_id (e.g. a final war-year patch).
env EXCLUDE=flags.csv (service_check.py, speech_id column): rows listed are left out and written
  to OUT_PREFIX_excluded_service.csv.gz.
Rows whose unit is in no label export (never sent to the models) go to OUT_PREFIX_not_coded.csv.gz.
Writes OUT_PREFIX.csv.gz (the 102 columns, labels filled), OUT_PREFIX_labels_sidecar.csv.gz
(uid, unit, family, source, extras, has_tri, has_8) and OUT_PREFIX_fill_log.json.
"""
import json, os, sys
import pandas as pd

EXTRAS = ['tb_tri_class', 'ens_tb_class', 'ens_tb_num', 'split_kind', 'grok_pending']
MODELS = ['grok', 'luna', 'gemini']


def rd(p, **kw):
    return pd.read_csv(p, dtype=str, keep_default_na=False, low_memory=False, **kw)


def main(csumf, side, out, *labels):
    W, S = rd(csumf), rd(side)
    cols = list(W.columns)
    S = S[S.uid.isin(set(W.uid))].drop_duplicates('uid').set_index('uid').reindex(W.uid).reset_index()
    unit = S['unit'].where(S['unit'] != '', S['uid']) if 'unit' in S else S['uid']
    L = pd.concat([rd(p) for p in labels], ignore_index=True).drop_duplicates('speech_id', keep='last')
    L = L.set_index('speech_id')
    lab_cols = [c for c in cols if c in L.columns]
    missing_cols = [c for c in cols if (c.startswith(tuple(m + '_' for m in MODELS)) or c.startswith('ensemble_')
                                        or c.endswith(('_Model', '_run_date'))) and c not in L.columns]
    hit = unit.isin(L.index)
    for c in lab_cols:
        W[c] = unit.map(L[c]).fillna('').values
    side_out = pd.DataFrame({'uid': W.uid, 'unit': unit.values,
                             'family': S.get('family', ''), 'source': S.get('source', '')})
    for c in EXTRAS:
        side_out[c] = unit.map(L[c]).fillna('').values if c in L.columns else ''
    has_tri = pd.concat([W[f'{m}_tri_class'] != '' for m in MODELS], axis=1)
    has_8 = pd.concat([W[f'{m}_8_GenSupp'] != '' for m in MODELS], axis=1)
    side_out['has_tri'] = has_tri.sum(axis=1).values
    side_out['has_8'] = has_8.sum(axis=1).values

    excl = 0
    if os.environ.get('EXCLUDE'):
        X = set(rd(os.environ['EXCLUDE'], usecols=['speech_id']).speech_id)
        drop = (W.uid.isin(X) | pd.Series(unit.values).isin(X)).values
        W[drop][cols].to_csv(f'{out}_excluded_service.csv.gz', index=False)
        W, side_out = W[~drop], side_out[~drop]
        excl = int(drop.sum())

    # rows never sent to the models (no unit in any label export; e.g. hearing turns whose
    # garbled speaker tag matched no lawmaker) go to a separate file, so every master row is coded
    coded = pd.Series(side_out.unit.values).isin(L.index).values
    W[~coded][cols].to_csv(f'{out}_not_coded.csv.gz', index=False)
    not_coded = int((~coded).sum())
    not_coded_no_icpsr = int(((~coded) & (W.icpsr.values == '')).sum())
    W, side_out = W[coded], side_out[coded]
    W[cols].to_csv(f'{out}.csv.gz', index=False)
    side_out.to_csv(f'{out}_labels_sidecar.csv.gz', index=False)
    fam = side_out.family.replace('', 'unknown')
    log = dict(csumf=csumf, labels=list(labels), rows=len(W), excluded_service=excl,
               not_coded=not_coded, not_coded_without_icpsr=not_coded_no_icpsr,
               units_in_labels=int(len(L)),
               label_cols_filled=len(lab_cols), label_cols_missing_in_export=missing_cols,
               rows_all3_tri=int((side_out.has_tri == 3).sum()), rows_all3_8=int((side_out.has_8 == 3).sum()),
               rows_no_tri=int((side_out.has_tri == 0).sum()),
               no_tri_by_family=fam[side_out.has_tri == 0].value_counts().to_dict(),
               grok_pending=int((side_out.grok_pending == '1').sum()),
               ensemble_tri=W.ensemble_tri_class.replace('', '(empty)').value_counts().to_dict(),
               ens_tb=side_out.ens_tb_class.replace('', '(empty)').value_counts().to_dict())
    json.dump(log, open(f'{out}_fill_log.json', 'w'), indent=1)
    print(json.dumps(log, indent=1))


if __name__ == '__main__':
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    main(*sys.argv[1:])
