"""Assemble the v2 hearing turns (scripts/hearing_v2_run.py batches in data/hearing_v2/) into the hearing tables.

Steps:
1. Concatenate data/hearing_v2/*.csv.gz -> data/hearing_scan/hearing_turns_lawmakers.csv (one row per speaking turn).
2. Join turns to every crisis whose search returned the hearing (hearing_crisis_links.csv) and add empty stance /
   position_category columns -> data/hearing_scan/hearing_statements_crisis.csv.
3. Run hearing_lawmaker_table.py (crisis_term_in_turn flag + one row per crisis x ICPSR).
Prints the share of turns matched to one ICPSR.
"""
import glob, subprocess, sys
from pathlib import Path
import pandas as pd

R = Path(__file__).resolve().parents[1]
D = R / 'data' / 'hearing_scan'
BAD = ('none', 'ambiguous', 'chair_unresolved')

def main():
    fs = sorted(glob.glob(str(R / 'data' / 'hearing_v2' / '*.csv.gz')))
    links = pd.read_csv(D / 'hearing_crisis_links.csv', dtype=str, usecols=['crisno', 'crisname', 'hearing_id']).drop_duplicates()
    out_t, out_s = D / 'hearing_turns_lawmakers.csv', D / 'hearing_statements_crisis.csv'
    n = bad = 0
    for i, f in enumerate(fs):
        t = pd.read_csv(f, dtype=str, keep_default_na=False)
        n += len(t); bad += int(t.match_method.str.startswith(BAD).sum())
        t.to_csv(out_t, mode='w' if i == 0 else 'a', header=i == 0, index=False)
        s = links.merge(t, on='hearing_id')
        s['stance'] = ''; s['position_category'] = ''
        s.to_csv(out_s, mode='w' if i == 0 else 'a', header=i == 0, index=False)
    print(f'batches {len(fs)} turns {n} matched {1 - bad / n:.4f}')
    subprocess.run([sys.executable, str(R / 'scripts' / 'hearing_lawmaker_table.py')], check=True)

if __name__ == '__main__':
    main()
