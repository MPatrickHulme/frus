"""Vietnam War (13 CSUMF crises flagged Vietnam_War, 1964-75): lawmaker CSS by calendar year, new media (Dec 8 full run,
Luna and Gemini) vs the Congressional Record (CSUMF CR_crises_wide, same models), plus presidential statements.
CSS per year = mean over lawmakers of their ISS (mean tri_num over that year's relevant statements) - 0.5.
Usage: python3 vietnam_year_plot.py RESULTS_DIR FULL_DIR CR_YEAR_SPEAKER_CSV OUTDIR"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
sys.path.insert(0, str(Path(__file__).resolve().parent))
import full_prelim_css as F
VN = ['210', '213', '10121', '10122', '225', '230', '237', '241', '246', '249', '10123', '258', '259']
COL = {'luna': '#257de0', 'gemini': '#f47230', 'pres': '#00b894'}
NAME = {'luna': 'Luna', 'gemini': 'Gemini'}


def main(res, full, cry, out):
    """Four coders (Ensemble, Luna, Gemini, Grok) as small multiples; new media = families all three models have finished."""
    import plot4
    res, full, out = Path(res), Path(full), Path(out); out.mkdir(parents=True, exist_ok=True)
    W = pd.read_csv(full / 'all_csumf.csv', dtype=str, keep_default_na=False, usecols=['uid', 'crisis_id', 'icpsr', 'date', 'document_type'])
    W = W[W.crisis_id.isin(VN)].merge(pd.read_csv(full / 'all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'family', 'unit']), on='uid')
    W['unit'] = np.where(W.unit != '', W.unit, W.uid); W['year'] = pd.to_numeric(W.date.str[:4], errors='coerce')
    have = {}
    for m in plot4.MODELS:
        L = {}
        for fam, tag in {**F.TAGS, 'pres': 'ap'}.items():
            d = F.labels(res / f'{tag}_{m}_tri.jsonl'); L.update({(fam, k): v for k, v in d.items()})
            if d: have.setdefault(m, set()).add(fam)
        W[m] = [L.get((f, u), '') for f, u in zip(W.family, W.unit)]
    FAMS = set.intersection(*[have.get(m, set()) for m in plot4.MODELS]) - {'pres'}
    C = pd.read_csv(cry, dtype={'icpsr': str}, keep_default_na=False); C = C[C.icpsr != '']
    C['year'] = pd.to_numeric(C.year, errors='coerce'); C['s'] = C.s.astype(float); C['n'] = C.n.astype(float)
    rows = []
    law, pres = W[W.family.isin(FAMS) & (W.icpsr != '')], W[W.family == 'pres']
    media = sorted({medium(d) for d in law.document_type})
    for m in plot4.MODELS + ['human']:
        ser = 'human' if m == 'human' else 'CR'; mm = 'ensemble' if m == 'human' else m
        c = C[C.model == m].groupby(['year', 'icpsr'])[['s', 'n']].sum().assign(iss=lambda d: d.s / d.n).groupby('year').iss.agg(['mean', 'size'])
        for y, r in c.iterrows(): rows.append(dict(series=ser, model=mm, year=int(y), css=r['mean'] - .5, n=int(r['size'])))
        if m == 'human': continue
        x = law.assign(v=law[m].map(F.NUM)).dropna(subset=['v'])
        s = x.groupby(['year', 'icpsr']).v.mean().groupby('year').agg(['mean', 'size'])
        for y, r in s.iterrows(): rows.append(dict(series='new', model=m, year=int(y), css=r['mean'] - .5, n=int(r['size'])))
        if 'pres' in have.get(m, ()):
            p = pres.assign(v=pres[m].map(F.NUM)).dropna(subset=['v']).groupby('year').v.agg(['mean', 'size'])
            for y, r in p.iterrows(): rows.append(dict(series='president', model=m, year=int(y), css=r['mean'] - .5, n=int(r['size'])))
    D = pd.DataFrame(rows); D = D[D.year.between(1964, 1975)]
    D.to_csv(out / 'vietnam_css_by_year_4coders.csv', index=False)
    YRS = list(range(1964, 1976))
    ev = [(1964.6, 'Tonkin', 0, 'left'), (1968.1, 'Tet', 0, 'left'), (1970.35, 'Cambodia', 0, 'left'), (1973.1, 'Paris accords', 1, 'left'), (1975.3, 'Saigon falls', 0, 'right')]
    pres_m = [plot4.NAME[m] for m in plot4.MODELS if 'pres' in have.get(m, ())]
    sub = ('CSS = mean lawmaker ISS − 0.5, 13 CSUMF Vietnam War crises (1964–75); Record = the same crises in CSUMF CR_crises_wide.\n'
           f'New media = {", ".join(media)} (the parts all three models have finished; CQ, FRUS third-person, bills and report views wait for Grok\'s last batches).\n'
           'Ensemble = CSUMF rule (2 of 3 models agree, else irrelevant), Opus split tiebreak not yet applied; on the Record side it is CSUMF\'s own ensemble column. '
           f'President\'s statements: {", ".join(pres_m) or "pending"} only so far.\n'
           'Years with fewer than 5 lawmakers not plotted; no crisis window covers 1966. Strips: lawmakers with a position each year (filled = new media, hollow = Record).')
    plot4.draw(D.rename(columns={'year': 'key'}), YRS, YRS, [str(y) for y in YRS],
               'Congressional sentiment on the Vietnam War by year, four coders: new media vs the Congressional Record', sub,
               out / 'vietnam_css_by_year_4coders.pdf', MIN=5, events=ev, ylim=(-0.5, 0.62), yticks=(-0.4, -0.2, 0, 0.2, 0.4))
    print(D[D.series.isin(['new', 'CR'])].pivot_table(index='year', columns=['series', 'model'], values='css').round(2).to_string())


def medium(dt):
    import crisis_month_plot as M
    return M.medium(dt)


if __name__ == '__main__':
    main(*sys.argv[1:5])
