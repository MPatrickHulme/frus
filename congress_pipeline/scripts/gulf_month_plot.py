"""Gulf War (CSUMF crisis 393, Aug 1990 - Apr 1991, plus the 90-day pre-crisis window): lawmaker CSS by month,
new media (Dec 8 full run, Luna and Gemini) vs the Congressional Record (CSUMF CR_crises_wide, same models),
plus presidential statements. Companion to vietnam_year_plot.py (same definitions, months instead of years).
CSS per month = mean over lawmakers of their ISS (mean tri_num over that month's relevant statements) - 0.5.
CR_MONTH_SPEAKER_CSV: month,icpsr,s,n,party,model (sum and count of tri_num per lawmaker-month, crisis 393).
Usage: python3 gulf_month_plot.py RESULTS_DIR FULL_DIR CR_MONTH_SPEAKER_CSV OUTDIR"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
sys.path.insert(0, str(Path(__file__).resolve().parent))
import full_prelim_css as F
CRISES = ['393']
MONTHS = [str(p) for p in pd.period_range('1990-05', '1991-04', freq='M')]
COL = {'luna': '#257de0', 'gemini': '#f47230', 'pres': '#00b894'}
NAME = {'luna': 'Luna', 'gemini': 'Gemini'}
MIN = 5


def main(res, full, crm, out):
    res, full, out = Path(res), Path(full), Path(out); out.mkdir(parents=True, exist_ok=True)
    W = pd.read_csv(full / 'all_csumf.csv', dtype=str, keep_default_na=False, usecols=['uid', 'crisis_id', 'icpsr', 'date'])
    W = W[W.crisis_id.isin(CRISES)].merge(pd.read_csv(full / 'all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'family', 'unit']), on='uid')
    W['unit'] = np.where(W.unit != '', W.unit, W.uid); W['month'] = W.date.str[:7]
    for m in NAME:
        L = {}
        for fam, tag in {**F.TAGS, 'pres': 'ap'}.items(): L.update({(fam, k): v for k, v in F.labels(res / f'{tag}_{m}_tri.jsonl').items()})
        W[m] = [L.get((f, u), '') for f, u in zip(W.family, W.unit)]
    C = pd.read_csv(crm, dtype={'icpsr': str, 'year': str}, keep_default_na=False).rename(columns={'year': 'month'})
    C = C[C.icpsr != '']
    rows = []
    law, pres = W[(W.family != 'pres') & (W.icpsr != '')], W[W.family == 'pres']
    for m in NAME:
        x = law.assign(v=law[m].map(F.NUM)).dropna(subset=['v'])
        s = x.groupby(['month', 'icpsr']).v.mean().groupby('month').agg(['mean', 'size'])
        for k, r in s.iterrows(): rows.append(dict(series='new', model=m, month=k, css=r['mean'] - .5, n=int(r['size'])))
        c = C[C.model == m].assign(iss=lambda d: d.s / d.n).groupby('month').iss.agg(['mean', 'size'])
        for k, r in c.iterrows(): rows.append(dict(series='CR', model=m, month=k, css=r['mean'] - .5, n=int(r['size'])))
        p = pres.assign(v=pres[m].map(F.NUM)).dropna(subset=['v']).groupby('month').v.agg(['mean', 'size'])
        for k, r in p.iterrows(): rows.append(dict(series='president', model=m, month=k, css=r['mean'] - .5, n=int(r['size'])))
        # whole-crisis pooled figures (lawmaker-level, all months together)
        for ser, d in (('new', x.groupby('icpsr').v.mean()), ('CR', C[C.model == m].groupby('icpsr')[['s', 'n']].sum().pipe(lambda g: g.s / g.n))):
            rows.append(dict(series=ser, model=m, month='all', css=d.mean() - .5, n=len(d)))
    D = pd.DataFrame(rows); D = D[D.month.isin(MONTHS + ['all'])]
    D.to_csv(out / 'gulf_css_by_month.csv', index=False)
    plot(D[D.month != 'all'], out / 'gulf_css_by_month.pdf')
    print(D.pivot_table(index='month', columns=['series', 'model'], values=['css', 'n']).round(2).to_string())


def xpos(date):   # month k is centred on k; a date falls inside [k-.5, k+.5)
    t = pd.Timestamp(date); k = MONTHS.index(str(t.to_period('M')))
    return k - 0.5 + (t.day - 1) / t.days_in_month


def plot(D, path):
    from matplotlib.lines import Line2D
    fig = plt.figure(figsize=(11, 7.6))
    ax = fig.add_axes([0.08, 0.31, 0.88, 0.50]); bx = fig.add_axes([0.08, 0.07, 0.88, 0.15], sharex=ax)
    for a in (ax, bx):
        for sp in ('top', 'right'): a.spines[sp].set_visible(False)
        a.spines['left'].set_color('#bbbbbb'); a.spines['bottom'].set_color('#bbbbbb')
        a.tick_params(colors='#666666', labelsize=9); a.grid(axis='y', color='#eeeeee', lw=0.8); a.set_axisbelow(True)
    ax.axhline(0, color='#999999', lw=0.9)
    X = range(len(MONTHS))
    def full(d):   # NaN for missing months, so lines break where there is no data
        return d.set_index('month').reindex(MONTHS).reset_index(drop=True)
    for m in NAME:
        for ser, ls, fill in (('new', '-', True), ('CR', '--', False)):
            d = D[(D.series == ser) & (D.model == m)].copy(); d.loc[d.n < MIN, 'css'] = np.nan
            d = full(d)
            ax.plot(X, d.css, ls=ls, lw=2, color=COL[m], marker='o', ms=7 if fill else 6,
                    mfc=COL[m] if fill else 'white', mec=COL[m], mew=1.6, zorder=3)
    p = D[(D.series == 'president') & (D.model == 'luna')].copy(); p.loc[p.n < MIN, 'css'] = np.nan; p = full(p)
    ax.plot(X, p.css, ls=':', lw=1.6, color=COL['pres'], marker='s', ms=5, zorder=2)
    a0, a1 = xpos('1990-10-28'), xpos('1991-01-03')   # Congress adjourned sine die: no Record in Nov-Dec 1990
    ax.axvspan(a0, a1, color='#f3f3f3', lw=0, zorder=0)
    ax.text((a0 + a1) / 2, -0.33, 'Congress adjourned\nOct 28 – Jan 3:\nno Record', fontsize=7.5, color='#888888', ha='center', va='center')
    EV = (('1990-08-02', 'Iraq invades Kuwait', 0, 'left'), ('1990-11-29', 'UN Res. 678', 0, 'left'), ('1991-01-12', 'Congress authorizes force', 1, 'right'),
          ('1991-01-17', 'Air war', 0, 'left'), ('1991-02-24', 'Ground war', 1, 'left'), ('1991-02-28', 'Ceasefire', 0, 'left'))
    for dte, t, lvl, ha in EV:
        x = xpos(dte); ax.axvline(x, color='#dddddd', lw=0.8, zorder=0)
        ax.text(x + (0.05 if ha == 'left' else -0.05), 0.66 - 0.07 * lvl, t, fontsize=7.5, color='#666666', ha=ha, va='center')
    ax.set_ylim(-0.42, 0.7); ax.set_yticks([-0.4, -0.2, 0, 0.2, 0.4, 0.6])
    ax.set_ylabel('CSS (support − oppose; 0 = balanced)', fontsize=9, color='#666666')
    ax.set_xlim(-0.6, len(MONTHS) - 0.4); plt.setp(ax.get_xticklabels(), visible=False)
    hs = [Line2D([], [], color=COL['luna'], lw=2, marker='o', ms=7, label='Luna, new media'),
          Line2D([], [], color=COL['luna'], lw=2, ls='--', marker='o', ms=6, mfc='white', mec=COL['luna'], mew=1.6, label='Luna, Congressional Record'),
          Line2D([], [], color=COL['gemini'], lw=2, marker='o', ms=7, label='Gemini, new media'),
          Line2D([], [], color=COL['gemini'], lw=2, ls='--', marker='o', ms=6, mfc='white', mec=COL['gemini'], mew=1.6, label='Gemini, Congressional Record'),
          Line2D([], [], color=COL['pres'], lw=1.6, ls=':', marker='s', ms=5, label='President’s statements (Luna)')]
    fig.legend(handles=hs, loc='upper left', bbox_to_anchor=(0.075, 0.875), ncol=3, frameon=False, fontsize=8.5, handlelength=3)
    w = 0.2
    for k, (m, ser) in enumerate((('luna', 'new'), ('luna', 'CR'), ('gemini', 'new'), ('gemini', 'CR'))):
        d = full(D[(D.series == ser) & (D.model == m)]).fillna({'n': 0})
        bx.bar(np.array(X) + (k - 1.5) * w, d.n, width=w * 0.9, color=COL[m] if ser == 'new' else 'white', edgecolor=COL[m], lw=1.2)
    bx.set_ylabel('lawmakers\nwith a position', fontsize=8.5, color='#666666'); bx.set_xticks(list(X))
    bx.set_xticklabels([pd.Period(s).strftime('%b\n%Y') if s.endswith(('-05', '-01')) else pd.Period(s).strftime('%b') for s in MONTHS])
    fig.text(0.08, 0.975, 'Congressional sentiment on the Gulf War by month: new media vs the Congressional Record', fontsize=13, color='#191919', va='top')
    fig.text(0.08, 0.94, 'CSS = mean lawmaker ISS − 0.5, CSUMF crisis 393 (Aug 2, 1990 – Apr 12, 1991, plus 90 days before). New media = hearings, CQ, bills, report views (no FRUS for 1990–91).\n'
             'Same model on both sides; Grok and the tiebreak still pending. Months with fewer than 5 lawmakers not plotted.\n'
             'Bars: lawmakers with a position each month (filled = new media, hollow = CR; blue Luna, orange Gemini).', fontsize=8, color='#666666', va='top')
    fig.savefig(path); fig.savefig(str(path).replace('.pdf', '.png'), dpi=150)


if __name__ == '__main__':
    main(*sys.argv[1:5])
