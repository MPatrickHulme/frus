"""Congressional support for force (CSS, pre-force) vs level of U.S. escalation.
Three panels: human-coded CR, AI ensemble CR (released CSS_v2), AI ensemble all media (V2, final files Dec 9).
Input: css_vs_force_points_20261209.csv (made on the Mac with the replication notebook's Figure 9 recipe:
CR crises without a continuing war, 1945-2022, statements before U.S. force)."""
import sys, numpy as np, pandas as pd, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe

src = sys.argv[1] if len(sys.argv) > 1 else 'css_vs_force_points_20261209.csv'
out = sys.argv[2] if len(sys.argv) > 2 else 'css_vs_force_3panel_20261209'
P = pd.read_csv(src)

PANELS = [('human', 'Human-coded, Congressional Record'),
          ('ens_cr', 'AI ensemble, Congressional Record'),
          ('ens_all', 'AI ensemble, all media pooled')]
FOUR = 'ens_private_css' in P.columns   # 4th panel: private statements only (exec sessions, unpublished hearings, FRUS, tapes)
if FOUR: PANELS.append(('ens_private', 'AI ensemble, private statements only'))
LEVELS = {1: 'No response', 2: 'Aid or sanctions', 3: 'Threats', 4: 'Show of force',
          5: 'Military advisers', 6: 'Uncontested military action', 7: 'Combat, 0 US deaths',
          8: '1–5 US deaths', 9: '6–25 US deaths', 10: '26–50 US deaths', 11: '51–100 US deaths',
          12: '101–250 US deaths', 13: '251–500 US deaths', 14: '501–1,000 US deaths', 15: '1,000+ US deaths'}
MOVERS = {464: 'Libya 2011', 10113: 'Ukraine 2022', 470: 'Syria chem. weapons 2013'}
PRIVATE_LABELS = {196: 'Cuban missiles 1962', 168: 'Berlin 1958', 146: 'Taiwan Strait 1954', 258: 'N. Vietnam offensive 1974'}
OFFSETS = {146: (-4, 16, 'right'), 258: (34, -15, 'left')}
# Michael Dec 9: label the four highest observations (force level) in every panel with the episode name
SHORT = {132: 'Korea', 210: 'Vietnam', 434: 'Afghanistan', 440: 'Iraq 2003', 10104: 'Lebanon 1983', 259: 'Mayaguez 1975',
         393: 'Gulf War 1990'}
def short(cno, name):
    if cno in SHORT: return SHORT[cno]
    import re as _re
    m = _re.match(r'\s*(.*?)\s*\((\d{4})', name)
    return f"{m.group(1)} {m.group(2)}" if m else name
CHAR_W = 0.0175   # approximate label width per character, in CSS units, at 7.5 pt in these panels


def band_labels(ax, pts):
    """labels for points in the top row, laid out in the empty band below it (levels 13-14), in two rows,
    pushed apart so they never overlap; thin leaders to the points"""
    pts = sorted(pts, key=lambda p: p[0])
    rows = [13.55]   # one row in x order: leaders never cross each other or another label
    L = [dict(px=px, py=py, t=t, w=CHAR_W * len(t) + 0.02, x=px, y=rows[i % len(rows)]) for i, (px, py, t) in enumerate(pts)]
    lo, hi = -0.54, 0.54
    for _ in range(60):
        for r in rows:
            row = sorted([l for l in L if l['y'] == r], key=lambda l: l['x'])
            for a, b in zip(row, row[1:]):
                need = (a['w'] + b['w']) / 2 + 0.02 - (b['x'] - a['x'])
                if need > 0: a['x'] -= need / 2; b['x'] += need / 2
            for l in row: l['x'] = min(max(l['x'], lo + l['w'] / 2), hi - l['w'] / 2)
    for l in L:
        ax.annotate(l['t'], (l['px'], l['py']), xytext=(l['x'], l['y']), textcoords='data', ha='center', va='center',
                    fontsize=7.5, color=INK, path_effects=[pe.withStroke(linewidth=3, foreground='white')],
                    arrowprops=dict(arrowstyle='-', color='#9e9e9e', lw=0.6, shrinkA=4, shrinkB=4), zorder=6)   # (dx pt, dy pt, ha) where the default would sit on a cluster

def ols(x, y):
    X = np.column_stack([np.ones_like(x), x]); b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b; s2 = e @ e / (len(y) - 2); V = s2 * np.linalg.inv(X.T @ X)
    return b, V

# Paper recipe (Figure 9): every crisis with a non-missing CSS. The released CSS_v2 stores CSS = 0 with n = 0 for
# five CR crises (380, 458, 10112, 10126, 10131); Figure 9 plots them, so they are kept here. DROP_N0=1 drops them.
import os
DROP_N0 = os.environ.get('DROP_N0') == '1'
def sample(k):
    keep = P[f'{k}_css'].notna() & ((P[f'{k}_n'] > 0) if DROP_N0 else True)
    d = P[keep][['crisno', 'crisis', 'force_level', f'{k}_css']]
    return d.rename(columns={f'{k}_css': 'x', 'force_level': 'y'})

stats = {}
for k, _ in PANELS + [('ens_public', 'public')] * ('ens_public_css' in P.columns):
    d = sample(k); b, V = ols(d.x.values, d.y.values.astype(float))
    stats[k] = dict(N=len(d), r=np.corrcoef(d.x, d.y)[0, 1], slope=b[1], se=np.sqrt(V[1, 1]))
common = set.intersection(*[set(sample(k).crisno) for k, _ in PANELS[:3]])
for k, _ in PANELS[:3]:
    d = sample(k); d = d[d.crisno.isin(common)]; b, V = ols(d.x.values, d.y.values.astype(float))
    stats[k].update(N_common=len(d), r_common=np.corrcoef(d.x, d.y)[0, 1], slope_common=b[1], se_common=np.sqrt(V[1, 1]))
S = pd.DataFrame(stats).T
print(S.round(3).to_string())

INK, INK2, GRID, BLUE = '#191919', '#666666', '#e6e6e6', '#257de0'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9, 'axes.edgecolor': '#bdbdbd',
                     'axes.labelcolor': INK, 'xtick.color': INK2, 'ytick.color': INK2, 'text.color': INK})
fig, axes = plt.subplots(1, len(PANELS), figsize=(4.5 * len(PANELS), 5.6), sharey=True)
rng = np.random.default_rng(20261209)
xs = np.linspace(-0.55, 0.55, 200)
for ax, (k, title) in zip(axes, PANELS):
    d = sample(k).copy(); d['yj'] = d.y + rng.uniform(-0.18, 0.18, len(d))
    ax.axhline(6.5, color=INK2, lw=0.9, ls=(0, (4, 3)), zorder=1)
    ax.axvline(0, color=GRID, lw=0.8, zorder=0)
    for yv in range(1, 16): ax.axhline(yv, color=GRID, lw=0.5, zorder=0)
    b, V = ols(d.x.values, d.y.values.astype(float))
    xr = np.linspace(d.x.min(), d.x.max(), 200)   # fit drawn over the observed range only
    X = np.column_stack([np.ones_like(xr), xr]); fit = X @ b
    se = np.sqrt(np.einsum('ij,jk,ik->i', X, V, X))
    ax.fill_between(xr, fit - 1.96 * se, fit + 1.96 * se, color=INK, alpha=0.07, lw=0, zorder=2)
    ax.plot(xr, fit, color=INK, lw=1.6, zorder=4)
    ax.scatter(d.x, d.yj, s=34, color=BLUE, alpha=0.62, edgecolor='white', linewidth=0.9, zorder=3)
    for cno, lab in (PRIVATE_LABELS if k == 'ens_private' else MOVERS).items():
        r = d[d.crisno == cno]
        if len(r):
            x0, y0 = float(r.x.iloc[0]), float(r.yj.iloc[0])
            dx, dy, ha = OFFSETS.get(cno, (6, 11, 'left')) if k == 'ens_private' else (6, 11, 'left')
            if k != 'ens_private' or cno not in OFFSETS:
                dx, ha = (6, 'left') if x0 < 0.3 else (-6, 'right')
            ax.annotate(lab, (x0, y0), xytext=(dx, dy), textcoords='offset points',
                        ha=ha, va='bottom', fontsize=7.5, color=INK2,
                        path_effects=[pe.withStroke(linewidth=3, foreground='white')],
                        arrowprops=dict(arrowstyle='-', color='#9e9e9e', lw=0.6, shrinkA=0, shrinkB=3))
    top = d.assign(nn=0).sort_values(['y', 'x'], ascending=[False, True]).head(4)
    band = [(float(r.x), float(r.yj), short(int(r.crisno), r.crisis)) for r in top.itertuples() if r.y >= 14.5]
    if band: band_labels(ax, band)
    for r in top.itertuples():
        if r.y >= 14.5: continue
        ax.annotate(short(int(r.crisno), r.crisis), (float(r.x), float(r.yj)), xytext=(7, 6), textcoords='offset points',
                    ha='left', va='bottom', fontsize=7.5, color=INK,
                    path_effects=[pe.withStroke(linewidth=3, foreground='white')],
                    arrowprops=dict(arrowstyle='-', color='#9e9e9e', lw=0.6, shrinkA=0, shrinkB=3), zorder=6)
    st = stats[k]
    ax.set_title(f"{title}\n", loc='left', fontsize=10.5, fontweight='bold', pad=2)
    ax.text(0, 1.012, f"N = {st['N']} crises   r = {st['r']:.2f}   slope {st['slope']:.2f} (SE {st['se']:.2f})",
            transform=ax.transAxes, fontsize=8.8, color=INK2, va='bottom')
    ax.set_xlim(-0.56, 0.56); ax.set_ylim(0.4, 15.6)
    ax.set_xticks([-0.5, -0.25, 0, 0.25, 0.5]); ax.set_xticklabels(['−0.5', '−0.25', '0', '0.25', '0.5'])
    ax.set_xlabel('Congressional support for force (CSS)')
    for s in ['top', 'right']: ax.spines[s].set_visible(False)
    ax.tick_params(length=0)
axes[0].set_yticks(range(1, 16)); axes[0].set_yticklabels([f"{k}  {v}" for k, v in LEVELS.items()], fontsize=8)
axes[0].set_ylabel('Level of U.S. escalation')
axes[0].text(-0.545, 6.6, 'kinetic action', ha='left', va='bottom', fontsize=7.5, color=INK2)
axes[0].text(-0.545, 6.4, 'short of conflict', ha='left', va='top', fontsize=7.5, color=INK2)
fig.suptitle('Congressional support for force before U.S. action vs. level of U.S. escalation, 1945–2022',
             x=0.012, ha='left', va='top', fontsize=12.5, fontweight='bold', y=0.985)
fig.text(0.012, 0.01, "CSUMF crises without a continuing war; statements made before the U.S. used force. Record panels use the released CSS file, as in the paper's Figure 9. "
         "All-media CSS pools each lawmaker's statements across every source in the Dec 9 final files.\n"
         + ("Private = executive sessions, unpublished hearings, FRUS and White House tapes (1947–1983). As in the paper, CSS is shrunk toward 0 when few lawmakers speak (25-speaker proration; median 3 private speakers). " if FOUR else "")
         + "Points jittered vertically (±0.18); line is the OLS fit of escalation on CSS with its 95% band.",
         fontsize=7.8, color=INK2, ha='left', va='bottom', linespacing=1.5)
fig.subplots_adjust(left=0.155 if not FOUR else 0.118, right=0.99, top=0.865, bottom=0.145, wspace=0.07)
fig.savefig(out + '.png', dpi=200); fig.savefig(out + '.pdf')
S.to_csv(out + '_stats.csv')
print('wrote', out)
