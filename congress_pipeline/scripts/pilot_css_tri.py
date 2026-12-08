"""Tripartite CSS by medium for one all-sources pilot run (Dec 8 runs), with and without the Opus tiebreaker.

  python3 pilot_css_tri.py RESULTS_DIR KIT_DIR OUTDIR PILOT        PILOT = cmc2 | vn2 | leb | gulf | dbp
  env EXTRA="tag:family:corpus_dir:results_dir,..." adds runs from another folder (e.g. the first-run bill labels
  that the CMC/Vietnam re-code reuses: EXTRA=cmb:bill:<cmc v1 dir>:<cmc v1 results>).

Per unit: luna, gemini, grok labels; ens = 2-of-3 majority else irrelevant (CSUMF); ens_tb = ens except three-way
splits and one-of-three relevance calls take Opus's label (statements_tiebreak.py). Speaker ISS = mean tri_num
(support 1, mixed 0.5, oppose 0) over relevant statements; CSS = mean ISS - 0.5; css_pr = CSS x min(1, n/25).
The *_first_v2 runs (wording-fight lines) are reported separately against *_first.
Writes OUTDIR/<pilot>_units_tri.csv, <pilot>_css_by_media.csv, <pilot>_css_summary.md.
"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from statements_tiebreak import ens, ens_tb, kind, norm

RUNS = {'cmc2': [('c2f', 'first'), ('c2t', 'third'), ('c2p', 'pres')],
        'vn2': [('v2f', 'first'), ('v2t', 'third'), ('v2l', 'letter'), ('v2p', 'pres')],
        'leb': [('lbf', 'first'), ('lbt', 'third'), ('lbp', 'pres'), ('lbb', 'bill'), ('lbr', 'report')],
        'gulf': [('gff', 'first'), ('gft', 'third'), ('gfp', 'pres'), ('gfb', 'bill'), ('gfr', 'report')],
        'dbp': [('dbf', 'first'), ('dbt', 'third'), ('dbpp', 'pres'), ('dbb', 'bill')]}
V2 = {'cmc2': 'c2f2', 'vn2': 'v2f2', 'leb': 'lbf2', 'gulf': 'gff2', 'dbp': 'dbf2'}
PREFIX = {'cmc2': 'cmc', 'vn2': 'vn', 'leb': 'leb', 'gulf': 'gulf', 'dbp': 'dbp'}
SHORT = {'Committee hearing remarks (transcript)': 'Hearings (published)',
         'Committee hearing remarks (unpublished transcript)': 'Hearings (unpublished)',
         'Committee executive session remarks (transcript)': 'Executive sessions',
         'White House meeting remarks (recording transcript)': 'White House tapes',
         'Government record of a lawmaker (FRUS, third person)': 'FRUS (third person)',
         'Letter or memorandum sent to a lawmaker (FRUS)': 'FRUS (third person)',
         'Letter or memorandum written by a lawmaker (FRUS)': 'FRUS letters by lawmakers',
         'CQ Almanac account of a lawmaker (third person)': 'CQ Almanac (third person)',
         'Presidential public statement': 'Presidential statements'}
NUM = {'support': 1.0, 'mixed': 0.5, 'oppose': 0.0}
MODELS = ('luna', 'gemini', 'grok')


def labels(path):
    d = {}
    if os.path.exists(path):
        for line in open(path):
            try: j = json.loads(line)
            except ValueError: continue
            c = norm(j.get('classification'))
            if c and not j.get('error'): d[str(j['speech_id'])] = c
    return d


def units(res, kit, prefix, tag, fam):
    c = pd.read_csv(f'{kit}/{prefix}_corpus_{fam}.csv', dtype=str, keep_default_na=False)
    if fam in ('bill', 'report'):
        c['medium'] = 'Bills (sponsor+cosponsors)' if fam == 'bill' else 'Report views (signers)'
    else:
        c['medium'] = c.document_type.map(SHORT).fillna(c.document_type)
    L = {m: labels(f'{res}/{tag}_{m}_tri.jsonl') for m in MODELS}
    O = labels(f'{res}/{tag}_opus_tri.jsonl')
    for m in MODELS: c[m] = c.speech_id.map(L[m]).fillna('')
    c['opus'] = c.speech_id.map(O).fillna('')
    have = c[list(MODELS)].ne('').all(axis=1)
    c = c[have].copy()
    v = c[list(MODELS)].values.tolist()
    c['kind'] = [kind(x) for x in v]
    c['ens'] = [ens(x) for x in v]
    c['ens_tb'] = [ens_tb(x, o or None) for x, o in zip(v, c.opus)]
    c['tag'] = tag; c['family'] = fam
    return c


def css(g, col):
    x = g.assign(num=g[col].map(NUM)).dropna(subset=['num'])
    v = x.groupby('spk').num.mean(); n = len(v)
    if n == 0: return dict(css=np.nan, css_pr=np.nan, n_spk=0, n_rel=0, n_units=len(g))
    raw = v.mean() - 0.5
    return dict(css=raw, css_pr=raw * min(1, n / 25), n_spk=n, n_rel=len(x), n_units=len(g))


def main(res, kit, out, pilot):
    os.makedirs(out, exist_ok=True)
    parts = [units(res, kit, PREFIX[pilot], t, f) for t, f in RUNS[pilot]
             if os.path.exists(f'{kit}/{PREFIX[pilot]}_corpus_{f}.csv')]
    for spec in filter(None, os.environ.get('EXTRA', '').split(',')):
        t, f, k2, r2 = spec.split(':')
        parts.append(units(r2, k2, PREFIX[pilot], t, f))
    u = pd.concat(parts, ignore_index=True)
    rows_dir = os.environ.get('ROWS')   # pilot build dir: bill/report labels go to every sponsor/cosponsor/signer row
    if rows_dir:
        pre = PREFIX[pilot]
        sc = pd.read_csv(f'{rows_dir}/{pre}_pilot_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'unit'])
        rw = pd.read_csv(f'{rows_dir}/{pre}_pilot_csumf.csv', dtype=str, keep_default_na=False,
                         usecols=['uid', 'icpsr', 'lawmaker', 'party', 'chamber']).rename(columns={'icpsr': 'speakerid'})
        mp = sc[sc.unit != ''].merge(rw, on='uid')
        multi = u[u.family.isin(['bill', 'report'])]
        ex = multi.drop(columns=['speakerid', 'lawmaker', 'party', 'chamber'], errors='ignore').merge(
            mp.rename(columns={'unit': 'speech_id'}).drop(columns=['uid']), on='speech_id', how='left')
        ex['speakerid'] = ex.speakerid.fillna(''); ex['lawmaker'] = ex.lawmaker.fillna('')
        u = pd.concat([u[~u.family.isin(['bill', 'report'])], ex], ignore_index=True)
        print('bill/report units', len(multi), '-> lawmaker rows', len(ex))
    u['spk'] = u.speakerid.where(u.speakerid != '', u.lawmaker)
    u.drop(columns=['text', 'prev_context'], errors='ignore').to_csv(f'{out}/{pilot}_units_tri.csv', index=False)
    law = u[u.family != 'pres']
    rows = []
    scopes = [('pooled', u)] + ([(c, u[u.crisis_id == c]) for c in sorted(u.crisis_id.unique())] if u.crisis_id.nunique() > 1 else [])
    for scope, sub in scopes:
        groups = list(sub.groupby('medium')) + [('ALL lawmaker media', sub[sub.family != 'pres'])]
        for med, g in groups:
            for party in ('all', 'D', 'R'):
                h = g if party == 'all' else g[g.party == party]
                for col in MODELS + ('ens', 'ens_tb'):
                    rows.append(dict(scope=scope, medium=med, party=party, coder=col, **css(h, col)))
    o = pd.DataFrame(rows); o.to_csv(f'{out}/{pilot}_css_by_media.csv', index=False)
    P = o[(o.scope == 'pooled') & (o.party == 'all')]
    t = P.pivot_table(index='medium', columns='coder', values='css').round(2)[list(MODELS) + ['ens', 'ens_tb']]
    e = P[P.coder == 'ens_tb'].set_index('medium')
    t['lawmakers'] = e.n_spk; t['units'] = e.n_units; t['relevant_tb'] = e.n_rel
    t['relevant_ens'] = P[P.coder == 'ens'].set_index('medium').n_rel
    pr = o[(o.scope == 'pooled') & (o.coder == 'ens_tb') & (o.party != 'all')].pivot_table(index='medium', columns='party', values='css').round(2)
    k = u.groupby('medium').kind.value_counts().unstack(fill_value=0)
    ch = u[u.ens != u.ens_tb]
    lines = [f'# {pilot}: tripartite CSS by medium (Dec 8 run)', '',
             f'{len(u):,} units; three-way splits {int((u.kind == "split3").sum())}, one-of-three {int((u.kind == "one_rel").sum())}; '
             f'Opus answered {int((u.opus != "").sum())}; tiebreak changed {len(ch)} labels '
             f'({ch.groupby(["ens", "ens_tb"]).size().to_dict()})', '',
             '## CSS by medium (pooled; ens = CSUMF rule, ens_tb = with tiebreaker)', '', t.to_string(), '',
             '## ens_tb by party', '', pr.to_string(), '', '## disagreement kinds by medium', '', k.to_string(), '']
    if u.crisis_id.nunique() > 1:
        q = o[(o.medium == 'ALL lawmaker media') & (o.party == 'all') & (o.coder.isin(['ens', 'ens_tb']))].pivot_table(index='scope', columns='coder', values='css').round(2)
        lines += ['## all lawmaker media by crisis', '', q.to_string(), '']
    v2 = V2.get(pilot)
    if v2 and os.path.exists(f'{res}/{v2}_luna_tri.jsonl'):
        w = units(res, kit, PREFIX[pilot], v2, 'first')
        m = u[u.tag == RUNS[pilot][0][0]][['speech_id', 'ens']].merge(w[['speech_id', 'ens']], on='speech_id', suffixes=('', '_v2'))
        lines += ['## wording-fight variant (first_v2) vs first, ensemble labels', '',
                  f'{len(m):,} units; changed {int((m.ens != m.ens_v2).sum())}: '
                  f'{m[m.ens != m.ens_v2].groupby(["ens", "ens_v2"]).size().to_dict()}', '']
    open(f'{out}/{pilot}_css_summary.md', 'w').write('\n'.join(lines))
    print('\n'.join(lines))


if __name__ == '__main__':
    main(*sys.argv[1:5])
