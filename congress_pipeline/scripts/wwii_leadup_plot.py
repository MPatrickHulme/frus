"""Run-up to Pearl Harbor, Jan 1939 - Dec 6 1941, by quarter: Congressional Record vs committee hearings, ensemble,
all lawmakers and by party (Dec 8 2026). Input = the Mac's wwii_leadup_quarter.csv (quarter like 1939Q1, series CR /
hearings, party all / D / R, css, n_lawmakers[, n_units]); CSS per lawmaker-quarter pooled within a series.
Usage: python3 wwii_leadup_plot.py IN.csv OUT.pdf   (MIN lawmakers env, default 5)"""
import os, sys, datetime as dt
import numpy as np, pandas as pd
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

inp, out = sys.argv[1], sys.argv[2]
MIN = int(os.environ.get('MIN', 5))
D = pd.read_csv(inp, dtype={'quarter': str})
D['party'] = D.party.fillna('all').astype(str).str.strip()
D['series'] = D.series.astype(str).str.strip()
Q = [f'{y}Q{q}' for y in (1939, 1940, 1941) for q in (1, 2, 3, 4)]
X = np.arange(len(Q))
D = D[D.quarter.isin(Q)]


def xpos(d):   # quarter i is centred on i and spans [i-0.5, i+0.5]
    d = dt.date.fromisoformat(d); q0 = dt.date(d.year, 3 * ((d.month - 1) // 3) + 1, 1)
    q1 = dt.date(d.year + (q0.month == 10), (q0.month + 3 - 1) % 12 + 1, 1)
    return (d.year - 1939) * 4 + (q0.month - 1) // 3 - 0.5 + (d - q0).days / (q1 - q0).days


EV = [('1939-11-04', 'Neutrality Act\n(cash and carry)'), ('1940-06-22', 'Fall of France'),
      ('1940-09-16', 'Draft'), ('1941-03-11', 'Lend-Lease'), ('1941-06-22', 'Barbarossa'), ('1941-09-04', 'Greer')]
CRC, HC, DC, RC = '#191919', '#257de0', '#1f5fbf', '#c62828'
fig = plt.figure(figsize=(13, 10))
ax = fig.add_axes([0.07, 0.56, 0.9, 0.27]); px = fig.add_axes([0.07, 0.25, 0.9, 0.27], sharex=ax)
bx = fig.add_axes([0.07, 0.06, 0.9, 0.14], sharex=ax)
for a in (ax, px, bx):
    for sp in ('top', 'right'): a.spines[sp].set_visible(False)
    a.spines['left'].set_color('#bbbbbb'); a.spines['bottom'].set_color('#bbbbbb')
    a.tick_params(colors='#666666', labelsize=8.5); a.grid(axis='y', color='#eeeeee', lw=0.8); a.set_axisbelow(True)
for a in (ax, px):
    a.axhline(0, color='#999999', lw=0.9); a.set_ylim(-0.6, 0.62); a.set_yticks([-0.4, -0.2, 0, 0.2, 0.4])
    a.set_ylabel('CSS (support − oppose)', fontsize=8.5, color='#666666'); plt.setp(a.get_xticklabels(), visible=False)
    for k, (d, t) in enumerate(EV):
        a.axvline(xpos(d), color='#e2e2e2', lw=0.8, zorder=0)
        if a is ax: a.text(xpos(d) + 0.05, -0.3 - 0.13 * (k % 2), t, fontsize=7, color='#666666', va='top')


def line(a, s, p, col, cr):
    d = D[(D.series == s) & (D.party == p)].set_index('quarter').reindex(Q)
    y = d.css.where(d.n_lawmakers >= MIN)
    a.plot(X, y.values, ls='--' if cr else '-', lw=2, color=col, marker='o', ms=6, mfc='white' if cr else col,
           mec=col, mew=1.5, zorder=3)
    return d


dcr = line(ax, 'CR', 'all', CRC, True); dh = line(ax, 'hearings', 'all', HC, False)
for p, col in (('D', DC), ('R', RC)):
    line(px, 'CR', p, col, True); line(px, 'hearings', p, col, False)
ax.text(-0.45, -0.55, 'All lawmakers', fontsize=9, color='#191919', fontweight='bold')
px.text(-0.45, -0.55, 'By party', fontsize=9, color='#191919', fontweight='bold')
if os.environ.get('POOLED'):   # e.g. "Pooled 1939–41 (each lawmaker once): ..."
    px.text(len(Q) - 0.45, -0.55, os.environ['POOLED'], fontsize=8, color='#444444', ha='right', va='bottom',
            bbox=dict(boxstyle='round,pad=0.4', fc='white', ec='#dddddd'))
w = 0.36
bx.bar(X - w / 2, dcr.n_lawmakers.fillna(0).values, width=w * 0.9, color='white', edgecolor=CRC, lw=1)
bx.bar(X + w / 2, dh.n_lawmakers.fillna(0).values, width=w * 0.9, color=HC, edgecolor=HC, lw=1)
bx.set_yscale('symlog', linthresh=10); bx.set_yticks([0, 10, 50, 100, 300]); bx.set_yticklabels(['0', '10', '50', '100', '300'])
bx.set_ylabel('lawmakers with\na position (log)', fontsize=8, color='#666666')
bx.set_xticks(X); bx.set_xticklabels([q.replace('Q', ' Q') for q in Q], fontsize=8.5); ax.set_xlim(-0.6, len(Q) - 0.4)
hs = [Line2D([], [], color=CRC, lw=2, ls='--', marker='o', ms=6, mfc='white', mec=CRC, mew=1.5, label='Congressional Record (floor)'),
      Line2D([], [], color=HC, lw=2, marker='o', ms=6, label='Committee hearings'),
      Line2D([], [], color=DC, lw=2, marker='o', ms=6, label='Democrats (dashed = Record, solid = hearings)'),
      Line2D([], [], color=RC, lw=2, marker='o', ms=6, label='Republicans')]
fig.legend(handles=hs, loc='upper left', bbox_to_anchor=(0.065, 0.885), ncol=4, frameon=False, fontsize=9, handlelength=3)
fig.text(0.07, 0.975, 'Run-up to Pearl Harbor, 1939–41: the Congressional Record vs committee hearings (ensemble)',
         fontsize=13.5, color='#191919', va='top')
fig.text(0.07, 0.945, 'Ensemble = CSUMF rule (2 of 3 models agree, else irrelevant). CSS = mean lawmaker ISS − 0.5 (support 1, mixed .5, oppose 0); support = favours U.S. '
         'aid, arming\nor intervention against the Axis. Each lawmaker-quarter pooled within a series. January 1939 to December 6, 1941; statements by people not in Congress on '
         f'that date excluded.\nPoints with fewer than {MIN} lawmakers not plotted. Hearings are thin outside the neutrality, draft and Lend-Lease quarters.',
         fontsize=8, color='#666666', va='top')
fig.savefig(out); fig.savefig(out.replace('.pdf', '.png'), dpi=150); D.to_csv(out.replace('.pdf', '.csv'), index=False)
