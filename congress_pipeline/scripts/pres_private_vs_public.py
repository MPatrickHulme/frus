#!/usr/bin/env python3
"""President's private (FRUS) vs public (UCSB Presidency Project) stance per crisis and per war-year (2026-12-09).
Usage: python3 pres_private_vs_public.py MASTERS_DIR OUTDIR [MIN]
Labels: ens_tb (2-of-3 ensemble, Opus on three-way splits) from the *_labels_sidecar files; support 1, mixed .5, oppose 0.
Pre-force (Michael Dec 8): where us_force_init is set, only statements dated before it.
Per president within a crisis: ISS = sum/n; CSS = mean ISS over presidents - 0.5 (speaker-weighted, as for Congress).
Writes OUTDIR/pres_private_vs_public_{crises,wars}.csv and a JSON summary; MIN = relevant statements needed on each side (default 5)."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
D, O = Path(sys.argv[1]), Path(sys.argv[2]); O.mkdir(parents=True, exist_ok=True)
MIN = int(sys.argv[3]) if len(sys.argv) > 3 else 5
NUM = {'support': 1.0, 'mixed': 0.5, 'oppose': 0.0}


def load(kind, name):
    m = pd.read_csv(D / f'Presidents_{kind}_{name}_wide.csv.gz', dtype=str, keep_default_na=False, low_memory=False)
    s = pd.read_csv(D / f'Presidents_{kind}_{name}_wide_labels_sidecar.csv.gz', dtype=str, keep_default_na=False)
    m = m.merge(s[['uid', 'ens_tb_class']], on='uid', how='left')
    m['v'] = m.ens_tb_class.map(NUM)
    pre = (m.us_force_init == '') | (m.date < m.us_force_init)
    m = m[pre & m.v.notna()].copy()
    m['key'] = m.crisis_id if name == 'crises' else m.crisis_name + ' ' + m.date.str[:4]
    g = m.groupby(['key', 'speaker_id']).v.agg(['sum', 'count']).reset_index()
    g['iss'] = g['sum'] / g['count']
    out = g.groupby('key').agg(css=('iss', 'mean'), n=('count', 'sum'), presidents=('speaker_id', lambda x: ';'.join(sorted(x))))
    out['css'] -= 0.5
    names = m.groupby('key').crisis_name.first()
    return out.join(names)


res = {}
for name in ('crises', 'wars'):
    pv, pb = load('private', name), load('public', name)
    J = pv.join(pb, lsuffix='_private', rsuffix='_public', how='outer')
    J['crisis_name'] = J.crisis_name_private.fillna(J.crisis_name_public)
    J = J.drop(columns=['crisis_name_private', 'crisis_name_public'])
    J['gap_private_minus_public'] = J.css_private - J.css_public
    J.to_csv(O / f'pres_private_vs_public_{name}.csv')
    b = J[(J.n_private >= MIN) & (J.n_public >= MIN)]
    res[name] = dict(units_private=int(J.css_private.notna().sum()), units_public=int(J.css_public.notna().sum()),
                     both_min=int(len(b)), r=round(float(b.css_private.corr(b.css_public)), 3) if len(b) > 2 else None,
                     mean_private=round(float(b.css_private.mean()), 3), mean_public=round(float(b.css_public.mean()), 3),
                     mean_gap=round(float(b.gap_private_minus_public.mean()), 3),
                     share_private_more_hawkish=round(float((b.gap_private_minus_public > 0).mean()), 3),
                     biggest_gaps=b.reindex(b.gap_private_minus_public.abs().sort_values(ascending=False).index)
                     .head(8)[['crisis_name', 'css_private', 'css_public', 'n_private', 'n_public']].round(2).reset_index().to_dict('records'))
json.dump(res, open(O / 'pres_private_vs_public_summary.json', 'w'), indent=1, default=str)
print(json.dumps(res, indent=1, default=str))
