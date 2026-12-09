"""One row per lawmaker per crisis from cq_statements_crisis.csv (counts only; stance not coded yet)."""
import pandas as pd, sys
base = sys.argv[1] if len(sys.argv) > 1 else 'data/cq_scan'
c = pd.read_csv(f'{base}/cq_statements_crisis.csv').dropna(subset=['icpsr'])
c['icpsr'] = c.icpsr.astype(int)
g = c.groupby(['crisno', 'crisname', 'icpsr'])
t = g.agg(lawmaker=('lawmaker_matched', 'first'), party=('party_text', 'first'), state=('state', 'first'),
          chamber=('chamber', 'first'), n_statements=('statement', 'size'),
          n_statements_crisis_para=('crisis_term_in_para', 'sum'), n_docs=('doc_id', 'nunique'),
          n_with_quote=('has_quote', 'sum')).reset_index()
t['stance'] = ''
t.sort_values(['crisno', 'n_statements_crisis_para'], ascending=[True, False]).to_csv(f'{base}/cq_lawmaker_crisis.csv', index=False)
print(len(t), 'lawmaker-crisis rows;', (t.n_statements_crisis_para > 0).sum(), 'with >=1 statement in a crisis-term paragraph')
