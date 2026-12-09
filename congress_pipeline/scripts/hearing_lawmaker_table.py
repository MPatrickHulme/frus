"""Collapse hearing speaking turns to one row per lawmaker per crisis (no stance coding).

Input : data/hearing_scan/hearing_statements_crisis.csv (turns joined to every crisis whose search returned the hearing)
        data/hearing_scan/queries.json + queries_pre1945.json (crisis search terms)
Output: data/hearing_scan/hearing_statements_crisis.csv rewritten with crisis_term_in_turn (1 if any crisis search
        word of 4+ letters appears in the turn, case-insensitive)
        data/hearing_scan/hearing_lawmaker_crisis.csv  crisno x icpsr: n_hearings, n_turns, n_chars, n_turns_term,
        n_hearings_term, first/last hearing date, name/party/state/chamber; stance left blank.
Only turns matched to a single ICPSR (match_method not none/ambiguous/chair_unresolved) are collapsed.
"""
import json, re, sys
from pathlib import Path
import pandas as pd

D = Path(__file__).resolve().parents[1] / 'data' / 'hearing_scan'

def terms():
    q = json.load(open(D / 'queries.json')) + json.load(open(D / 'queries_pre1945.json'))
    out = {}
    for x in q:
        ws = [w for w in re.findall(r"[A-Za-z][A-Za-z\-']+", x['q']) if len(w) >= 4]
        out[str(x['c'])] = re.compile(r'\b(' + '|'.join(map(re.escape, ws)) + r')', re.I) if ws else None
    return out

def main():
    T = terms()
    src = D / 'hearing_statements_crisis.csv'
    tmp = D / 'hearing_statements_crisis.tmp.csv'
    agg = []
    first = True
    for ch in pd.read_csv(src, dtype=str, chunksize=200_000, keep_default_na=False):
        ch['crisis_term_in_turn'] = [int(bool(T.get(c) and T[c].search(s))) for c, s in zip(ch.crisno, ch.statement)]
        ch.to_csv(tmp, mode='w' if first else 'a', header=first, index=False); first = False
        m = ch[(ch.icpsr != '') & ~ch.match_method.str.startswith(('none', 'ambiguous', 'chair_unresolved'))].copy()
        m['n_chars'] = m.n_chars.astype(int)
        agg.append(m[['crisno', 'crisname', 'icpsr', 'lawmaker_matched', 'party', 'state', 'chamber', 'hearing_id', 'published', 'n_chars', 'crisis_term_in_turn']])
    tmp.replace(src)
    a = pd.concat(agg)
    a['term_hearing'] = a.hearing_id.where(a.crisis_term_in_turn == 1)
    g = a.groupby(['crisno', 'icpsr']).agg(crisname=('crisname', 'first'), lawmaker=('lawmaker_matched', 'first'), party=('party', 'first'),
                                           state=('state', 'first'), chamber=('chamber', 'first'), n_hearings=('hearing_id', 'nunique'),
                                           n_turns=('hearing_id', 'size'), n_chars=('n_chars', 'sum'), n_turns_term=('crisis_term_in_turn', 'sum'),
                                           n_hearings_term=('term_hearing', 'nunique'), first_date=('published', 'min'), last_date=('published', 'max')).reset_index()
    g['stance'] = ''
    g.to_csv(D / 'hearing_lawmaker_crisis.csv', index=False)
    print('lawmaker-crisis rows', len(g), 'with crisis-term turns', int((g.n_turns_term > 0).sum()), 'crises', g.crisno.nunique(), 'lawmakers', g.icpsr.nunique())

if __name__ == '__main__':
    main()
