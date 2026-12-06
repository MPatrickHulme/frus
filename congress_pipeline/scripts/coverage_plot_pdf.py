"""Coverage timeline as a static PDF (same data as the artifact): one strip per medium, years on x.
Usage: python3 plot_cov_pdf.py coverage_by_year.csv coverage_summary.csv OUT.pdf
"""
import sys, math
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

cy, cs, out = sys.argv[1:4]
d = pd.read_csv(cy)
s = pd.read_csv(cs)
BLUE = '#1f5fbf'; TRACK = '#e6e9ef'; GRID = '#d5d9e0'; TXT = '#1a1a1a'; MUTED = '#5f6672'
X0, X1 = 1870, 2027
groups = [('CSUMF masters (crisis + war windows)', 'From the CSUMF masters (documents inside crisis and war windows only)'),
          ('Collected in this project', 'Collected in this project (items linked to a CSUMF crisis)')]
rows = []
for g, title in groups:
    rows.append(('header', title))
    for r in s[s.group == g].itertuples():
        rows.append(('row', r))
n = len(rows)
fig_h = 0.27 * n + 2.0
fig = plt.figure(figsize=(13, fig_h))
ax = fig.add_axes([0.25, 0.6 / fig_h, 0.56, 1 - 1.75 / fig_h])
ax.set_xlim(X0, X1); ax.set_ylim(n, 0)
for t in range(1880, 2027, 10):
    ax.axvline(t, color=GRID, lw=0.6, zorder=0)
ax.set_xticks(range(1880, 2027, 10))
ax.tick_params(axis='x', labelsize=8, colors=MUTED, length=0, labeltop=True)
ax.set_yticks([])
for sp in ax.spines.values(): sp.set_visible(False)
for i, (kind, r) in enumerate(rows):
    if kind == 'header':
        ax.text(-0.335, i + 0.62, r, transform=ax.get_yaxis_transform(), ha='left', va='center', fontsize=9.5, fontweight='bold', color=TXT)
        continue
    x = d[d.medium == r.medium]
    mx = x.n.max() if len(x) else 1
    ax.add_patch(Rectangle((r.first, i + 0.22), r.last + 1 - r.first, 0.56, color=TRACK, lw=0, zorder=1))
    for y, c in zip(x.year, x.n):
        a = 0.25 + 0.75 * (math.log(c) / math.log(mx)) if mx > 1 else 1
        ax.add_patch(Rectangle((y, i + 0.22), 0.92, 0.56, color=BLUE, alpha=a, lw=0, zorder=2))
    ax.text(-0.01, i + 0.5, r.medium, transform=ax.get_yaxis_transform(), ha='right', va='center', fontsize=8.5, color=TXT)
    ax.text(1.01, i + 0.5, f'{r.first}–{r.last}  ·  {r.total:,} {r.unit}', transform=ax.get_yaxis_transform(), ha='left', va='center', fontsize=7.5, color=MUTED)
fig.text(0.02, 1 - 0.32 / fig_h, 'Coverage of congressional sources by year', fontsize=14, color=TXT, va='top')
fig.text(0.02, 1 - 0.62 / fig_h, 'Shade = items that year on a log scale relative to that medium\'s busiest year; grey = inside the span, no items that year. '
         'Masters hold only documents inside CSUMF crisis/war windows, so gaps there are years with no window.', fontsize=8, color=MUTED, va='top')
fig.text(0.02, 0.18 / fig_h, 'Sources: CSUMF_WARS_RELEASE 01_masters (CR/Quorum crises + wars, by document_type); project files congress_pipeline/coverage/. '
         'CR masters end 2022; Quorum floor statements continue floor speech 1995–2026.', fontsize=7, color=MUTED)
fig.savefig(out)
fig.savefig(out.replace('.pdf', '.png'), dpi=110)
print(out)
