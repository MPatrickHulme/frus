"""Compare tiebreaker models (Opus 5.5 vs Sonnet 5.5 vs Haiku 5.5) on the same tiebreak units (Dec 8 pilots).

  python3 tiebreak_compare.py RESULTS_DIR OUTDIR KIT_ROOT
  RESULTS_DIR holds <tag>_{luna,gemini,grok,opus,sonnet,haiku}_tri.jsonl; KIT_ROOT holds the five kit folders
  (cmc_pilot_v2, vn_pilot_v2, leb_pilot, gulf_pilot, dbp_pilot) with their corpora.
Reports, per tiebreaker vs Opus: exact label agreement, agreement on relevance (position vs irrelevant), direction
agreement where both give a position, by unit kind (split3 / one_rel) and by family; and the all-lawmaker-media CSS
per pilot under each tiebreaker (and the CSUMF ensemble without one).
"""
import json, os, sys
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from statements_tiebreak import ens, ens_tb, kind
from pilot_css_tri import RUNS, PREFIX, labels, css

KITS = {'cmc2': 'cmc_pilot_v2', 'vn2': 'vn_pilot_v2', 'leb': 'leb_pilot', 'gulf': 'gulf_pilot', 'dbp': 'dbp_pilot'}
TB = ('opus', 'sonnet', 'haiku')


def main(res, out, root):
    os.makedirs(out, exist_ok=True)
    rows = []
    for pilot, runs in RUNS.items():
        for tag, fam in runs:
            f = f'{root}/{KITS[pilot]}/{PREFIX[pilot]}_corpus_{fam}.csv'
            if not os.path.exists(f): continue
            c = pd.read_csv(f, dtype=str, keep_default_na=False,
                            usecols=lambda x: x in ('speech_id', 'speakerid', 'lawmaker', 'party', 'crisis_id', 'document_type'))
            L = {m: labels(f'{res}/{tag}_{m}_tri.jsonl') for m in ('luna', 'gemini', 'grok') + TB}
            if not all(L[m] for m in ('luna', 'gemini', 'grok')): continue
            for r in c.itertuples():
                v = [L[m].get(r.speech_id, '') for m in ('luna', 'gemini', 'grok')]
                if '' in v: continue
                d = dict(pilot=pilot, tag=tag, family=fam, speech_id=r.speech_id, spk=r.speakerid or r.lawmaker,
                         party=r.party, kind=kind(v), ens=ens(v))
                for m in TB:
                    d[m] = L[m].get(r.speech_id, '')
                    d[f'tb_{m}'] = ens_tb(v, d[m] or None)
                rows.append(d)
    u = pd.DataFrame(rows)
    u.to_csv(f'{out}/tiebreak_units.csv', index=False)
    k = u[u.kind != '']
    lines = ['# Tiebreaker models compared (same units)', '',
             f"{len(u):,} units coded by all three models; {len(k):,} sent to the tiebreaker "
             f"(split3 {int((k.kind == 'split3').sum())}, one_rel {int((k.kind == 'one_rel').sum())}).", '',
             'Answered: ' + ', '.join(f"{m} {int((k[m] != '').sum())}" for m in TB), '']
    for m in ('sonnet', 'haiku'):
        x = k[(k[m] != '') & (k.opus != '')]
        if x.empty: continue
        rel_o, rel_m = x.opus != 'irrelevant', x[m] != 'irrelevant'
        both = x[rel_o & rel_m]
        lines += [f'## {m} vs opus ({len(x):,} units)', '',
                  f"- exact label agreement: {(x[m] == x.opus).mean():.1%}",
                  f"- relevance agreement (position vs irrelevant): {(rel_o == rel_m).mean():.1%}; "
                  f"opus finds a position in {rel_o.mean():.1%}, {m} in {rel_m.mean():.1%}",
                  f"- direction agreement where both give a position ({len(both)}): {(both[m] == both.opus).mean():.1%}; "
                  f"opposite (support vs oppose): {int(((both[m] == 'support') & (both.opus == 'oppose') | (both[m] == 'oppose') & (both.opus == 'support')).sum())}",
                  '- by kind: ' + ', '.join(f"{kk} {(g[m] == g.opus).mean():.1%} (n={len(g)})" for kk, g in x.groupby('kind')),
                  '- by family: ' + ', '.join(f"{ff} {(g[m] == g.opus).mean():.1%} (n={len(g)})" for ff, g in x.groupby('family')),
                  '', 'crosstab (rows opus, columns ' + m + '):', '',
                  pd.crosstab(x.opus, x[m]).to_string(), '']
    cs = []
    for pilot, g in u[u.family != 'pres'].groupby('pilot'):
        d = {'pilot': pilot, 'ens (CSUMF)': css(g, 'ens')['css']}
        for m in TB:
            if (g[m] != '').any(): d[f'tb_{m}'] = css(g, f'tb_{m}')['css']
        cs.append(d)
    lines += ['## all lawmaker media CSS by tiebreaker', '', pd.DataFrame(cs).set_index('pilot').round(3).to_string(), '']
    open(f'{out}/tiebreak_compare.md', 'w').write('\n'.join(lines))
    print('\n'.join(lines))


if __name__ == '__main__':
    main(*sys.argv[1:4])
