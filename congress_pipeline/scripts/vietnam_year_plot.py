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
    res, full, out = Path(res), Path(full), Path(out); out.mkdir(parents=True, exist_ok=True)
    W = pd.read_csv(full / 'all_csumf.csv', dtype=str, keep_default_na=False, usecols=['uid', 'crisis_id', 'icpsr', 'date'])
    W = W[W.crisis_id.isin(VN)].merge(pd.read_csv(full / 'all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'family', 'unit']), on='uid')
    W['unit'] = np.where(W.unit != '', W.unit, W.uid); W['year'] = pd.to_numeric(W.date.str[:4], errors='coerce')
    for m in NAME:
        L = {}
        for fam, tag in {**F.TAGS, 'pres': 'ap'}.items(): L.update({(fam, k): v for k, v in F.labels(res / f'{tag}_{m}_tri.jsonl').items()})
        W[m] = [L.get((f, u), '') for f, u in zip(W.family, W.unit)]
    C = pd.read_csv(cry, dtype={'icpsr': str}); C['year'] = pd.to_numeric(C.year, errors='coerce')
    rows = []
    law, pres = W[(W.family != 'pres') & (W.icpsr != '')], W[W.family == 'pres']
    for m in NAME:
        x = law.assign(v=law[m].map(F.NUM)).dropna(subset=['v'])
        s = x.groupby(['year', 'icpsr']).v.mean().groupby('year').agg(['mean', 'size'])
        for y, r in s.iterrows(): rows.append(dict(series='new', model=m, year=int(y), css=r['mean'] - .5, n=int(r['size'])))
        c = C[C.model == m].assign(iss=lambda d: d.s / d.n).groupby('year').iss.agg(['mean', 'size'])
        for y, r in c.iterrows(): rows.append(dict(series='CR', model=m, year=int(y), css=r['mean'] - .5, n=int(r['size'])))
        p = pres.assign(v=pres[m].map(F.NUM)).dropna(subset=['v']).groupby('year').v.agg(['mean', 'size'])
        for y, r in p.iterrows(): rows.append(dict(series='president', model=m, year=int(y), css=r['mean'] - .5, n=int(r['size'])))
    D = pd.DataFrame(rows); D = D[D.year.between(1964, 1975)]
    D.to_csv(out / 'vietnam_css_by_year.csv', index=False)
    plot(D, out / 'vietnam_css_by_year.pdf')
    print(D.pivot_table(index='year', columns=['series', 'model'], values=['css', 'n']).round(2).to_string())


def plot(D, path):
    from matplotlib.lines import Line2D
    fig = plt.figure(figsize=(11, 7.6))
    ax = fig.add_axes([0.08, 0.31, 0.88, 0.50]); bx = fig.add_axes([0.08, 0.07, 0.88, 0.15], sharex=ax)
    for a in (ax, bx):
        for sp in ('top', 'right'): a.spines[sp].set_visible(False)
        a.spines['left'].set_color('#bbbbbb'); a.spines['bottom'].set_color('#bbbbbb')
        a.tick_params(colors='#666666', labelsize=9); a.grid(axis='y', color='#eeeeee', lw=0.8); a.set_axisbelow(True)
    ax.axhline(0, color='#999999', lw=0.9)
    YRS = range(1964, 1976)
    def full(d):   # NaN for missing years, so the line breaks where there is no data (1966: no Vietnam crisis window)
        return d.set_index('year').reindex(YRS)
    MIN = 5
    for m in NAME:
        for ser, ls, fill in (('new', '-', True), ('CR', '--', False)):
            d = D[(D.series == ser) & (D.model == m)].copy(); d.loc[d.n < MIN, 'css'] = np.nan
            d = full(d)
            ax.plot(d.index, d.css, ls=ls, lw=2, color=COL[m], marker='o', ms=7 if fill else 6,
                    mfc=COL[m] if fill else 'white', mec=COL[m], mew=1.6, zorder=3)
    p = D[(D.series == 'president') & (D.model == 'luna')].copy(); p.loc[p.n < MIN, 'css'] = np.nan; p = full(p)
    ax.plot(p.index, p.css, ls=':', lw=1.6, color=COL['pres'], marker='s', ms=5, zorder=2)
    for y, t in ((1964.6, 'Tonkin'), (1968.1, 'Tet'), (1970.35, 'Cambodia'), (1973.1, 'Paris accords'), (1975.3, 'Saigon falls')):
        ax.axvline(y, color='#dddddd', lw=0.8, zorder=0); ax.text(y + 0.06, 0.56, t, fontsize=7.5, color='#666666', ha='left', va='center')
    ax.set_ylim(-0.5, 0.6); ax.set_yticks([-0.4, -0.2, 0, 0.2, 0.4])
    ax.set_ylabel('CSS (support − oppose; 0 = balanced)', fontsize=9, color='#666666')
    ax.set_xlim(1963.6, 1975.6); plt.setp(ax.get_xticklabels(), visible=False)
    hs = [Line2D([], [], color=COL['luna'], lw=2, marker='o', ms=7, label='Luna, new media'),
          Line2D([], [], color=COL['luna'], lw=2, ls='--', marker='o', ms=6, mfc='white', mec=COL['luna'], mew=1.6, label='Luna, Congressional Record'),
          Line2D([], [], color=COL['gemini'], lw=2, marker='o', ms=7, label='Gemini, new media'),
          Line2D([], [], color=COL['gemini'], lw=2, ls='--', marker='o', ms=6, mfc='white', mec=COL['gemini'], mew=1.6, label='Gemini, Congressional Record'),
          Line2D([], [], color=COL['pres'], lw=1.6, ls=':', marker='s', ms=5, label='President’s statements (Luna)')]
    fig.legend(handles=hs, loc='upper left', bbox_to_anchor=(0.075, 0.875), ncol=3, frameon=False, fontsize=8.5, handlelength=3)
    w = 0.2
    for k, (m, ser) in enumerate((('luna', 'new'), ('luna', 'CR'), ('gemini', 'new'), ('gemini', 'CR'))):
        d = D[(D.series == ser) & (D.model == m)]
        bx.bar(d.year + (k - 1.5) * w, d.n, width=w * 0.9, color=COL[m] if ser == 'new' else 'white', edgecolor=COL[m], lw=1.2)
    bx.set_ylabel('lawmakers\nwith a position', fontsize=8.5, color='#666666'); bx.set_xticks(list(YRS))
    fig.text(0.08, 0.975, 'Congressional sentiment on the Vietnam War by year: new media vs the Congressional Record', fontsize=13, color='#191919', va='top')
    fig.text(0.08, 0.94, 'CSS = mean lawmaker ISS − 0.5, 13 CSUMF Vietnam War crises (1964–75). New media = hearings, executive sessions, CQ, FRUS, bills, report views.\n'
             'Same model on both sides; Grok and the tiebreak still pending. Years with fewer than 5 lawmakers not plotted; no crisis window covers 1966.\n'
             'Bars: lawmakers with a position each year (filled = new media, hollow = CR; blue Luna, orange Gemini).', fontsize=8, color='#666666', va='top')
    fig.savefig(path); fig.savefig(str(path).replace('.pdf', '.png'), dpi=150)


if __name__ == '__main__':
    main(*sys.argv[1:5])
