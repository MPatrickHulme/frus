"""Republicans vs Democrats by month for one CSUMF crisis, all statements combined (Record + new media), four coders.

Each lawmaker-month pools the lawmaker's Record statements (CSUMF CR_crises_wide, same coder) and new-media statements
(Dec 8 full run): ISS = sum tri_num / count; CSS(party, month) = mean ISS over that party's lawmakers - 0.5.
Grok and the ensemble use only the new-media families Grok has finished (as in crisis_combined_plot.py).
Usage: python3 crisis_party_plot.py KEY RESULTS_DIR FULL_DIR CR_MONTH_SPEAKER_CSV OUTDIR
  CR_MONTH_SPEAKER_CSV columns: month (or year), icpsr, s, n, party, model [, crisis_id]
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
sys.path.insert(0, str(Path(__file__).resolve().parent))
import full_prelim_css as F
import crisis_month_plot as M

MODELS = ['ensemble', 'luna', 'gemini', 'grok']
NAME = {'ensemble': 'Ensemble (2 of 3 models)', 'luna': 'Luna (OpenAI)', 'gemini': 'Gemini', 'grok': 'Grok'}
PC = {'R': '#c62828', 'D': '#1f5fbf'}


def main(key, res, full, crm, out):
    C0 = M.CFG[key]; MONTHS = C0['months']; MIN = int(C0.get('min', 3))
    res, full, out = Path(res), Path(full), Path(out); out.mkdir(parents=True, exist_ok=True)
    W = pd.read_csv(full / 'all_csumf.csv', dtype=str, keep_default_na=False, usecols=['uid', 'crisis_id', 'icpsr', 'party', 'date'])
    W = W[W.crisis_id.isin(C0['crises'])].merge(pd.read_csv(full / 'all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'family', 'unit']), on='uid')
    W['unit'] = np.where(W.unit != '', W.unit, W.uid); W['month'] = W.date.str[:7]
    W = W[(W.family != 'pres') & (W.icpsr != '')]
    have = {}
    for m in MODELS:
        L = {}
        for fam, tag in F.TAGS.items():
            d = F.labels(res / f'{tag}_{m}_tri.jsonl'); L.update({(fam, k): v for k, v in d.items()})
            if d: have.setdefault(m, set()).add(fam)
        W[m] = [L.get((f, u), '') for f, u in zip(W.family, W.unit)]
    C = pd.read_csv(crm, dtype={'icpsr': str, 'crisis_id': str}, keep_default_na=False)
    if 'month' not in C: C = C.rename(columns={'year': 'month'})
    if 'crisis_id' in C: C = C[C.crisis_id.isin(C0.get('cr', C0['crises']))]
    C = C[C.icpsr != '']
    rows, tot = [], []
    for m in MODELS:
        cr = C[C.model == m].groupby(['month', 'icpsr']).agg(s=('s', 'sum'), n=('n', 'sum'), party=('party', 'first')).reset_index()
        x = W[W.family.isin(have.get(m, set()))].assign(v=lambda d: d[m].map(F.NUM)).dropna(subset=['v'])
        nw = x.groupby(['month', 'icpsr']).agg(s=('v', 'sum'), n=('v', 'size'), party=('party', 'first')).reset_index()
        A = pd.concat([cr, nw]).groupby(['month', 'icpsr']).agg(s=('s', 'sum'), n=('n', 'sum'), party=('party', lambda z: next((p for p in z if p), ''))).reset_index()
        A = A[A.month.isin(MONTHS)]
        for (k, p), g in A[A.party.isin(['R', 'D'])].groupby(['month', 'party']):
            rows.append(dict(model=m, month=k, party=p, css=(g.s / g.n).mean() - .5, n=len(g), statements=int(g.n.sum())))
        Lw = A.groupby('icpsr').agg(s=('s', 'sum'), n=('n', 'sum'), party=('party', lambda z: next((p for p in z if p), ''))).reset_index()
        t = dict(model=m)
        for p in ('R', 'D'):
            g = Lw[Lw.party == p]; t[f'{p}_css'] = (g.s / g.n).mean() - .5; t[f'{p}_lawmakers'] = len(g)
        t['R_minus_D'] = t['R_css'] - t['D_css']; tot.append(t)
    D = pd.DataFrame(rows); D.to_csv(out / f'{key}_party_by_month.csv', index=False)
    T = pd.DataFrame(tot); T.to_csv(out / f'{key}_party_summary.csv', index=False)
    print(T.round(3).to_string())
    print(D.pivot_table(index='month', columns=['model', 'party'], values='css').round(2).to_string())

    def xpos(date):
        t = pd.Timestamp(date); k = MONTHS.index(str(t.to_period('M'))); return k - 0.5 + (t.day - 1) / t.days_in_month
    X = np.arange(len(MONTHS))
    lab, prev = [], None
    for s in MONTHS:
        p_ = pd.Period(s); lab.append(p_.strftime('%b\n%Y') if p_.year != prev else p_.strftime('%b')); prev = p_.year
    fig = plt.figure(figsize=(13, 10.5))
    gs = fig.add_gridspec(4, 2, height_ratios=[3.2, 0.8, 3.2, 0.8], hspace=0.16, wspace=0.12, left=0.06, right=0.985, top=0.83, bottom=0.07)
    for i, m in enumerate(MODELS):
        r, c = divmod(i, 2)
        ax = fig.add_subplot(gs[2 * r, c]); bx = fig.add_subplot(gs[2 * r + 1, c], sharex=ax)
        for a0, a1, tx in C0.get('recess', []):
            ax.axvspan(xpos(a0), len(MONTHS) - 0.5 if a1 > MONTHS[-1] else xpos(a1), color='#eeeeee', zorder=0)
            if i < 2: ax.text(xpos(a0) + 0.1, 0.62, tx, fontsize=7, color='#777', va='top')
        ax.axhline(0, color='#999', lw=0.8, zorder=1)
        for d, tx, lvl, ha in C0['events']:
            xe = xpos(d); ax.axvline(xe, color='#bbb', lw=0.8, ls='--', zorder=1)
            if i < 2: ax.text(xe + (0.06 if ha == 'left' else -0.06), -0.40 + 0.07 * lvl, tx, fontsize=7.2, color='#555', ha=ha)
        w = 0.38
        for k, p in enumerate(('R', 'D')):
            d = D[(D.model == m) & (D.party == p)].set_index('month').reindex(MONTHS)
            y = np.where(d.n >= MIN, d.css, np.nan)
            ax.plot(X, y, color=PC[p], lw=1.9, marker='o', ms=5, zorder=3)
            bx.bar(X + (k - 0.5) * w, d.n.fillna(0).values, width=w * 0.9, color=PC[p], alpha=0.85)
        t = T[T.model == m].iloc[0]
        ax.set_title(f"whole crisis: R {t.R_css:+.2f} ({t.R_lawmakers} lawmakers), D {t.D_css:+.2f} ({t.D_lawmakers}), R−D {t.R_minus_D:+.2f}",
                     loc='right', fontsize=8.5, color='#333', pad=4)
        ax.set_ylim(-0.45, 0.7); ax.set_yticks([-0.4, -0.2, 0, 0.2, 0.4, 0.6])
        ax.set_title(NAME[m], loc='left', fontsize=10.5, fontweight='bold', pad=4)
        ax.tick_params(labelbottom=False); ax.grid(axis='y', color='#eee', lw=0.6)
        if c == 0: ax.set_ylabel('CSS (support − 0.5)'); bx.set_ylabel('lawmakers', fontsize=8)
        bx.set_xticks(X); bx.set_xticklabels(lab if r == 1 else [''] * len(X), fontsize=7.5); bx.tick_params(axis='y', labelsize=7)
        bx.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(nbins=3, integer=True))
        for s in ('top', 'right'): ax.spines[s].set_visible(False); bx.spines[s].set_visible(False)
    fig.suptitle(f'Congressional sentiment on {C0["title"]} by party, all statements combined (Record + new media)', x=0.06, ha='left', y=0.975, fontsize=13.5, fontweight='bold')
    fig.text(0.06, 0.905, f'CSS = mean lawmaker ISS − 0.5 (support 1, mixed .5, oppose 0), {C0["window"]}. Each lawmaker-month pools Record speeches and new-media statements\n'
             '(hearings, executive sessions, CQ, bills, report views). Grok and the ensemble use only the new-media families Grok has finished. Ensemble = CSUMF rule\n'
             f'(2 of 3 agree, else irrelevant). Months with fewer than {MIN} lawmakers of a party are not plotted; bars = lawmakers with a position that month.',
             fontsize=8.6, color='#444', va='top')
    fig.legend(handles=[Line2D([], [], color=PC['R'], lw=2, marker='o', label='Republicans'), Line2D([], [], color=PC['D'], lw=2, marker='o', label='Democrats')],
               loc='upper right', bbox_to_anchor=(0.985, 0.985), ncol=2, frameon=False, fontsize=9.5)
    for ext in ('png', 'pdf'): fig.savefig(out / f'{key}_party_by_month.{ext}', dpi=200 if ext == 'png' else None)


if __name__ == '__main__':
    main(*sys.argv[1:6])
