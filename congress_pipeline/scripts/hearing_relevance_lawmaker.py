"""Per (crisno, icpsr) hearing counts restricted by relevance class (from hearing_relevance.py).

Usage: python3 scripts/hearing_relevance_lawmaker.py DATA_DIR OUT_CSV
  DATA_DIR holds hearing_relevance.csv and hearing_turns_lawmakers.csv[.gz]
"""
import sys, os
import pandas as pd

DATA, OUT = sys.argv[1], sys.argv[2]
rel = pd.read_csv(f'{DATA}/hearing_relevance.csv', usecols=['crisno', 'hearing_id', 'relevance'])
tf = f'{DATA}/hearing_turns_lawmakers.csv'
if not os.path.exists(tf):
    tf += '.gz'
T = pd.read_csv(tf, usecols=['hearing_id', 'icpsr', 'n_chars'], low_memory=False)
T = T[T.icpsr.notna()].copy()
T['icpsr'] = T.icpsr.astype(float).astype(int)
M = T.merge(rel, on='hearing_id', how='inner')
M['cr'] = M.relevance.isin(['core', 'related'])
out = []
for cls, sub in (('core', M[M.relevance == 'core']), ('core_related', M[M.cr])):
    g = sub.groupby(['crisno', 'icpsr'])
    t = pd.DataFrame({f'n_hearings_{cls}': g.hearing_id.nunique(), f'n_turns_{cls}': g.size(), f'n_chars_{cls}': g.n_chars.sum()})
    out.append(t)
R = pd.concat(out, axis=1).fillna(0).astype(int).reset_index()
R.to_csv(OUT, index=False)
print(len(R), 'lawmaker-crisis rows with a core or related hearing;', (R.n_hearings_core > 0).sum(), 'with a core hearing')
