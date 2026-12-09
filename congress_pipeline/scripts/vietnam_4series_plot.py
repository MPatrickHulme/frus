"""Vietnam War by year, ensemble only: Congressional Record vs public hearings vs closed sessions (executive sessions +
unpublished transcripts) vs FRUS (Dec 8 2026). Input = the Mac's vietnam_ens_4series.csv (year,series,css,n_lawmakers,
n_units; series CR, public_hearings, private_hearings, private_sfrc, frus), CSS per lawmaker-year pooled within series.
Usage: python3 vietnam_4series_plot.py IN.csv OUT.pdf [Y0 Y1] (MIN lawmakers env, default 5)"""
import os, sys
import numpy as np, pandas as pd
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
inp, out = sys.argv[1], sys.argv[2]
Y0, Y1 = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (1961, 1975)
MIN = int(os.environ.get('MIN', 5))
D = pd.read_csv(inp); D = D[D.year.astype(str).str.isdigit()].copy(); D['year'] = D.year.astype(int)
D = D[D.year.between(Y0, Y1)]
SER = [('CR', 'Congressional Record (floor)', '#191919', '--'), ('public_hearings', 'Public hearings', '#257de0', '-'),
       ('private_hearings', 'Closed sessions (executive + unpublished)', '#f47230', '-'), ('frus', 'FRUS (State Dept. records)', '#6a4ce2', '-')]
YRS = list(range(Y0, Y1 + 1))
fig = plt.figure(figsize=(13, 8.2))
ax = fig.add_axes([0.07, 0.36, 0.9, 0.44]); bx = fig.add_axes([0.07, 0.07, 0.9, 0.22], sharex=ax)
for a in (ax, bx):
    for sp in ('top', 'right'): a.spines[sp].set_visible(False)
    a.spines['left'].set_color('#bbbbbb'); a.spines['bottom'].set_color('#bbbbbb')
    a.tick_params(colors='#666666', labelsize=8.5); a.grid(axis='y', color='#eeeeee', lw=0.8); a.set_axisbelow(True)
ax.axhline(0, color='#999999', lw=0.9)
for xe, t, lvl in [(1964.6, 'Tonkin', 0), (1965.2, 'Rolling Thunder', 1), (1968.1, 'Tet', 0), (1970.35, 'Cambodia', 1), (1973.1, 'Paris accords', 0), (1975.3, 'Saigon falls', 1)]:
    if Y0 <= xe <= Y1 + .5:
        ax.axvline(xe, color='#e2e2e2', lw=0.8, zorder=0)
        right = xe > Y1 - 0.2
        ax.text(xe + (-0.05 if right else 0.05), 0.57 - 0.06 * lvl, t, fontsize=7, color='#666666', va='center', ha='right' if right else 'left')
w = 0.2
for k, (s, lab, col, ls) in enumerate(SER):
    d = D[D.series == s].set_index('year').reindex(YRS)
    y = d.css.where(d.n_lawmakers >= MIN)
    ax.plot(YRS, y.values, ls=ls, lw=2, color=col, marker='o', ms=6, mfc='white' if s == 'CR' else col, mec=col, mew=1.5, zorder=3)
    bx.bar(np.array(YRS) + (k - 1.5) * w, d.n_lawmakers.fillna(0).values, width=w * 0.9, color='white' if s == 'CR' else col, edgecolor=col, lw=1)
ax.set_ylim(-0.55, 0.62); ax.set_yticks([-0.4, -0.2, 0, 0.2, 0.4]); ax.set_xlim(Y0 - 0.6, Y1 + 0.6)
ax.set_ylabel('CSS (support − oppose; 0 = balanced)', fontsize=8.5, color='#666666'); plt.setp(ax.get_xticklabels(), visible=False)
bx.set_yscale('symlog', linthresh=10); bx.set_yticks([0, 10, 50, 100, 300]); bx.set_yticklabels(['0', '10', '50', '100', '300'])
bx.set_ylabel('lawmakers with a position\n(log scale)', fontsize=8, color='#666666'); bx.set_xticks(YRS); bx.set_xticklabels([str(y) for y in YRS], fontsize=8.5)
hs = [Line2D([], [], color=c, lw=2, ls=ls, marker='o', ms=6, mfc='white' if s == 'CR' else c, mec=c, mew=1.5, label=l) for s, l, c, ls in SER]
fig.legend(handles=hs, loc='upper left', bbox_to_anchor=(0.065, 0.875), ncol=4, frameon=False, fontsize=9, handlelength=3)
fig.text(0.07, 0.975, f'The Vietnam War, {Y0}–{Y1}: the Record vs public hearings vs closed sessions vs FRUS (ensemble)', fontsize=13.5, color='#191919', va='top')
fig.text(0.07, 0.94, 'Ensemble = CSUMF rule (2 of 3 models agree, else irrelevant), no tiebreak yet; Grok answers finished so far. CSS = mean lawmaker ISS − 0.5 (support 1, mixed .5, oppose 0),\n'
         'each lawmaker-year pooled within a series. Closed sessions = SFRC and other executive sessions + unpublished hearing transcripts. FRUS = State Department records of lawmakers\n'
         f'and their letters. War-file statements (Vietnam context); whole-war series, not cut at the first use of force. Points with fewer than {MIN} lawmakers not plotted.',
         fontsize=8, color='#666666', va='top')
fig.savefig(out); fig.savefig(out.replace('.pdf', '.png'), dpi=150); D.to_csv(out.replace('.pdf', '.csv'), index=False)
