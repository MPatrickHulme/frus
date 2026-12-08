"""Shared small-multiples layout for the Dec 8 plots: one panel per coder (Ensemble, Luna, Gemini, Grok), each with
new media (solid, filled) vs the Congressional Record (dashed, hollow), optional president / human-coder overlays, and a
thin count strip under each panel. D columns: series ('new' | 'CR' | 'president' | 'human'), model, key, css, n."""
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker
from matplotlib.lines import Line2D

MODELS = ['ensemble', 'luna', 'gemini', 'grok']
COL = {'ensemble': '#191919', 'luna': '#257de0', 'gemini': '#f47230', 'grok': '#6a4ce2', 'pres': '#00b894', 'human': '#f2a600'}
NAME = {'ensemble': 'Ensemble (2 of 3 models)', 'luna': 'Luna', 'gemini': 'Gemini', 'grok': 'Grok'}


def style(a):
    for sp in ('top', 'right'): a.spines[sp].set_visible(False)
    a.spines['left'].set_color('#bbbbbb'); a.spines['bottom'].set_color('#bbbbbb')
    a.tick_params(colors='#666666', labelsize=8); a.grid(axis='y', color='#eeeeee', lw=0.8); a.set_axisbelow(True)


def draw(D, keys, X, ticklabels, title, sub, path, MIN=5, events=(), shades=(), ylim=(-0.45, 0.7), yticks=(-0.4, -0.2, 0, 0.2, 0.4, 0.6),
         yticklabels=None, ylabel='CSS (support − oppose; 0 = balanced)', countlabel='lawmakers\nwith a position', ev_y=None, sh_y=None,
         new_label='new media', minlabel='lawmakers', ref_record=False, cr_label=None, models=None,
         pending_text='new media: Grok results for this part still pending', pending_y=0.15):
    """keys: list of x keys (months/years); X: their numeric positions; events: (x, text, level, ha); shades: (x0, x1, text)."""
    models = models or MODELS; nrow = (len(models) + 1) // 2
    fig = plt.figure(figsize=(14, 10 if nrow == 2 else 6.4))
    L, R, T, B, HG, VG = 0.07, 0.985, (0.80 if nrow == 2 else 0.70), (0.05 if nrow == 2 else 0.08), 0.06, 0.075
    pw, ph = (R - L - HG) / 2, (T - B - VG * (nrow - 1)) / nrow
    ev_y = ylim[1] - 0.04 if ev_y is None else ev_y
    sh_y = ylim[0] + 0.08 if sh_y is None else sh_y
    xmin, xmax = min(X) - 0.6, max(X) + 0.6
    def full(d):
        return d.set_index('key').reindex(keys)
    for i, m in enumerate(models):
        r, c = divmod(i, 2)
        x0, y0 = L + c * (pw + HG), B + (nrow - 1 - r) * (ph + VG)
        ax = fig.add_axes([x0, y0 + ph * 0.27, pw, ph * 0.73]); bx = fig.add_axes([x0, y0, pw, ph * 0.2], sharex=ax)
        style(ax); style(bx); ax.axhline(0, color='#999999', lw=0.9)
        for a0, a1, t in shades:
            ax.axvspan(a0, a1, color='#f3f3f3', lw=0, zorder=0)
            if r == 0 and t: ax.text((a0 + a1) / 2, sh_y, t, fontsize=6.5, color='#888888', ha='center', va='center')
        for xe, t, lvl, ha in events:
            ax.axvline(xe, color='#dddddd', lw=0.8, zorder=0)
            if r == 0: ax.text(xe + (0.05 if ha == 'left' else -0.05), ev_y - 0.06 * lvl, t, fontsize=6.5, color='#666666', ha=ha, va='center')
        for ser, ls, fill in ((('CR', '--', False), ('new', '-', True)) if ref_record else (('new', '-', True), ('CR', '--', False))):
            d = D[(D.series == ser) & (D.model == m)].copy()
            if not len(d): continue
            d.loc[d.n < MIN, 'css'] = np.nan; d = full(d)
            faint = ref_record and ser == 'CR'   # combined plot: Record-only line is a faint reference under the combined line
            ax.plot(X, d.css.values, ls=ls, lw=1.2 if faint else 1.8, color=COL[m], marker='o', ms=4 if faint else 5.5, mfc=COL[m] if fill else 'white',
                    mec=COL[m], mew=1.0 if faint else 1.4, alpha=0.45 if faint else 1, zorder=2 if faint else 3)
        p = D[(D.series == 'president') & (D.model == m)].copy()
        if len(p):
            p.loc[p.n < MIN, 'css'] = np.nan; p = full(p)
            ax.plot(X, p.css.values, ls=':', lw=1.4, color=COL['pres'], marker='s', ms=4, zorder=2)
        h = D[(D.series == 'human') & (D.model == m)].copy()
        if len(h):
            h.loc[h.n < MIN, 'css'] = np.nan; h = full(h)
            ax.plot(X, h.css.values, ls='none', marker='D', ms=6, mfc=COL['human'], mec='#191919', mew=0.8, zorder=4)
        nn = D[(D.series == 'new') & (D.model == m)]
        if not len(nn):
            ax.text((xmin + xmax) / 2, pending_y, pending_text, fontsize=8, color='#888888', ha='center')
        ax.set_ylim(*ylim); ax.set_yticks(list(yticks))
        if yticklabels: ax.set_yticklabels(yticklabels)
        if c == 0: ax.set_ylabel(ylabel, fontsize=8, color='#666666')
        ax.set_xlim(xmin, xmax); plt.setp(ax.get_xticklabels(), visible=False)
        ax.set_title(NAME[m], loc='left', fontsize=10.5, color=COL[m], fontweight='bold', pad=4)
        w = 0.36
        for k, ser in enumerate(('new', 'CR')):
            d = D[(D.series == ser) & (D.model == m)]
            d = full(d).fillna({'n': 0}) if len(d) else pd.DataFrame({'n': np.zeros(len(keys))}, index=keys)
            bx.bar(np.array(X) + (k - 0.5) * w, d.n.values, width=w * 0.9, color=COL[m] if ser == 'new' else 'white', edgecolor=COL[m], lw=1)
        bx.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(nbins=3, integer=True))
        if c == 0: bx.set_ylabel(countlabel, fontsize=7, color='#666666')
        bx.set_xticks(list(X)); bx.set_xticklabels(ticklabels, fontsize=7.5)
    hs = [Line2D([], [], color='#555555', lw=1.8, marker='o', ms=5.5, label=f'{new_label} (solid, filled)'),
          Line2D([], [], color='#555555', lw=1.8, ls='--', marker='o', ms=5, mfc='white', mec='#555555', mew=1.4, label=cr_label or ('Record only, for reference (faint dashed)' if ref_record else 'Congressional Record (dashed, hollow)'), alpha=0.45 if ref_record else 1)]
    if (D.series == 'president').any():
        hs.append(Line2D([], [], color=COL['pres'], lw=1.4, ls=':', marker='s', ms=4, label='President’s statements (same coder)'))
    if (D.series == 'human').any():
        hs.append(Line2D([], [], ls='none', marker='D', ms=6, mfc=COL['human'], mec='#191919', mew=0.8, label='Human coders, Record'))
    fig.legend(handles=hs, loc='upper left', bbox_to_anchor=(L - 0.005, 0.875 if nrow == 2 else 0.80), ncol=4, frameon=False, fontsize=8.5, handlelength=3)
    fig.text(L, 0.985, title, fontsize=13.5, color='#191919', va='top')
    fig.text(L, 0.955 if nrow == 2 else 0.935, sub, fontsize=8, color='#666666', va='top')
    fig.savefig(path); fig.savefig(str(path).replace('.pdf', '.png'), dpi=150)
    plt.close(fig)
