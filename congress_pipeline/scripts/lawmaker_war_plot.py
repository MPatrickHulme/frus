"""One lawmaker's position on a war by year: new media (Dec 8 full run, Luna and Gemini; crisis windows only) vs the
Congressional Record's continuous war file (CSUMF CR_wars_wide, same models, plus last summer's human codes).
Score per year = mean tri_num over that year's relevant statements - 0.5 (support 1, mixed .5, oppose 0), so +.5 =
always support, -.5 = always oppose. Years with fewer than MIN relevant statements are not plotted.
CR_CSV: year,sum,size,src,model,icpsr (made on the Mac from CR_wars_wide / CR_crises_wide).
NEW_CSV: uid,year,date,document_type,family,luna,gemini (the lawmaker's new-media units, one row per statement).
Usage: python3 lawmaker_war_plot.py NAME CR_CSV NEW_CSV OUT.pdf [WAR]     WAR = vietnam (default) | iraq (CFG below)"""
import sys
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
NUM = {'support': 1.0, 'mixed': 0.5, 'oppose': 0.0}
COL = {'luna': '#257de0', 'gemini': '#f47230', 'human': '#3d3d3d'}
MIN = 3
CFG = {
    'vietnam': dict(yrs=range(1961, 1976), label='the Vietnam War',
                    events=((1964.6, 'Tonkin'), (1966.1, 'Fulbright hearings'), (1968.1, 'Tet'), (1970.35, 'Cambodia'),
                            (1973.1, 'Paris accords'), (1975.3, 'Saigon falls')),
                    note="Record = CSUMF's continuous Vietnam War file (1954–75);\nnew media = hearings, executive sessions, unpublished "
                         "transcripts, CQ, FRUS in the 13 Vietnam crisis windows only."),
    'vietnam54': dict(yrs=range(1954, 1976), label='the Vietnam War',
                      events=((1954.3, 'Dien Bien Phu'), (1964.6, 'Tonkin'), (1968.1, 'Tet'),
                              (1970.35, 'Cambodia'), (1973.1, 'Paris accords')),
                      note="Record = CSUMF's continuous Vietnam War file (1954–75);\nnew media = hearings, executive sessions, unpublished "
                           "transcripts, CQ, FRUS in the 13 Vietnam crisis windows only."),
    'iraq': dict(yrs=range(2002, 2012), label='the Iraq War',
                 events=((2002.78, 'AUMF vote'), (2007.05, 'Surge'), (2008.9, 'SOFA'), (2010.9, 'Last troops out')),
                 note="Record = CSUMF's continuous Iraq War file (2002–11);\n"
                      "new media = hearings, CQ, bills in the Iraq 2003 and surge crisis windows only; Quorum floor statements (Record copies) left out."),
}
YRS, EVENTS = list(CFG['vietnam']['yrs']), CFG['vietnam']['events']


def main(name, cr, new, out, war='vietnam'):
    global YRS, EVENTS
    cf = CFG[war]; YRS, EVENTS = list(cf['yrs']), cf['events']
    C = pd.read_csv(cr, dtype={'year': int}); C = C[C.src == 'CR_war']
    N = pd.read_csv(new, dtype=str, keep_default_na=False); N['year'] = N.year.astype(int)
    rows = []
    for m in ('luna', 'gemini', 'human'):
        c = C[C.model == m]
        for r in c.itertuples(): rows.append(dict(series='CR', model=m, year=r.year, score=r.sum / r.size - .5, n=r.size))
        if m in N:
            x = N.assign(v=N[m].map(NUM)).dropna(subset=['v']).groupby('year').v.agg(['mean', 'size'])
            for y, r in x.iterrows(): rows.append(dict(series='new', model=m, year=y, score=r['mean'] - .5, n=int(r['size'])))
    D = pd.DataFrame(rows); D = D[D.year.isin(YRS)]
    D.to_csv(out.replace('.pdf', '.csv'), index=False)
    fig = plt.figure(figsize=(11, 7.4))
    ax = fig.add_axes([0.12, 0.32, 0.84, 0.47]); bx = fig.add_axes([0.12, 0.07, 0.84, 0.16], sharex=ax)
    for a in (ax, bx):
        for sp in ('top', 'right'): a.spines[sp].set_visible(False)
        a.spines['left'].set_color('#bbbbbb'); a.spines['bottom'].set_color('#bbbbbb')
        a.tick_params(colors='#666666', labelsize=9); a.grid(axis='y', color='#eeeeee', lw=0.8); a.set_axisbelow(True)
    ax.axhline(0, color='#999999', lw=0.9)
    full = lambda d: d.set_index('year').reindex(YRS)
    for m in ('luna', 'gemini'):
        for ser, ls, fill in (('new', '-', True), ('CR', '--', False)):
            d = D[(D.series == ser) & (D.model == m)].copy(); d.loc[d.n < MIN, 'score'] = np.nan; d = full(d)
            ax.plot(d.index, d.score, ls=ls, lw=2, color=COL[m], marker='o', ms=7 if fill else 6, mfc=COL[m] if fill else 'white',
                    mec=COL[m], mew=1.6, zorder=3)
    h = D[(D.series == 'CR') & (D.model == 'human')].copy(); h.loc[h.n < MIN, 'score'] = np.nan; h = full(h)
    ax.plot(h.index, h.score, ls='none', marker='D', ms=7, mfc=COL['human'], mec='white', mew=1.2, zorder=4)
    for x, t in EVENTS:
        ax.axvline(x, color='#dddddd', lw=0.8, zorder=0); ax.text(x + 0.06, 0.57, t, fontsize=7.5, color='#666666', va='center')
    ax.set_ylim(-0.56, 0.62); ax.set_yticks([-0.5, -0.25, 0, 0.25, 0.5])
    ax.set_yticklabels(['−.5\nalways oppose', '−.25', '0', '+.25', '+.5\nalways support'])
    ax.set_ylabel('position score (support − oppose)', fontsize=9, color='#666666')
    ax.set_xlim(YRS[0] - 0.4, YRS[-1] + 0.6); plt.setp(ax.get_xticklabels(), visible=False)
    hs = [Line2D([], [], color=COL['luna'], lw=2, marker='o', ms=7, label='Luna, new media'),
          Line2D([], [], color=COL['luna'], lw=2, ls='--', marker='o', ms=6, mfc='white', mec=COL['luna'], mew=1.6, label='Luna, Congressional Record'),
          Line2D([], [], color=COL['gemini'], lw=2, marker='o', ms=7, label='Gemini, new media'),
          Line2D([], [], color=COL['gemini'], lw=2, ls='--', marker='o', ms=6, mfc='white', mec=COL['gemini'], mew=1.6, label='Gemini, Congressional Record'),
          Line2D([], [], ls='none', marker='D', ms=7, mfc=COL['human'], mec='white', label='Human coders, Congressional Record')]
    fig.legend(handles=hs, loc='upper left', bbox_to_anchor=(0.075, 0.875), ncol=3, frameon=False, fontsize=8.5, handlelength=3)
    w = 0.2
    for k, (m, ser) in enumerate((('luna', 'new'), ('luna', 'CR'), ('gemini', 'new'), ('gemini', 'CR'))):
        d = full(D[(D.series == ser) & (D.model == m)]).fillna({'n': 0})
        bx.bar(np.array(YRS) + (k - 1.5) * w, d.n, width=w * 0.9, color=COL[m] if ser == 'new' else 'white', edgecolor=COL[m], lw=1.2)
    bx.set_ylabel('statements\nwith a position', fontsize=8.5, color='#666666'); bx.set_xticks(YRS)
    fig.text(0.08, 0.975, f'{name} on {cf["label"]} by year: new media vs the Congressional Record', fontsize=13, color='#191919', va='top')
    fig.text(0.08, 0.94, 'Score = mean of the lawmaker\'s relevant statements that year (support 1, mixed .5, oppose 0) − 0.5. ' + cf['note'] +
             f' Years with fewer than {MIN} relevant statements not plotted.\nGrok and the tiebreak still pending. Bars: statements with a position (filled = new media, hollow = Record).',
             fontsize=8, color='#666666', va='top')
    fig.savefig(out); fig.savefig(out.replace('.pdf', '.png'), dpi=150)
    print(D.pivot_table(index='year', columns=['series', 'model'], values=['score', 'n']).round(2).to_string())


if __name__ == '__main__':
    main(*sys.argv[1:6])
