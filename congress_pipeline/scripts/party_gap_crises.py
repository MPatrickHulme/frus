"""Republican vs Democratic sentiment, crisis by crisis, 1990 on: the 25 crises with the most lawmakers taking a position.

Per crisis and coder, each lawmaker pools all his or her statements: Congressional Record and Quorum (CSUMF crises files,
summed on the Mac into crisis_speaker.csv, slice 'all') and the new media (Dec 8 full run; Grok and the ensemble only on
the families Grok has finished). ISS = sum tri_num / count; CSS(party) = mean ISS over the party's lawmakers - 0.5.
Attention = lawmakers with at least one position under the ensemble (all sources pooled).
Usage: python3 party_gap_crises.py CRISIS_SPEAKER_CSV RESULTS_DIR FULL_DIR CRISES_CSV OUTDIR [FROM_YEAR] [TOP]
"""
import os, sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
sys.path.insert(0, str(Path(__file__).resolve().parent))
import full_prelim_css as F

MODELS = ['ensemble', 'luna', 'gemini', 'grok']
PC = {'R': '#c62828', 'D': '#1f5fbf'}


def main(cs, res, full, crises, out, y0='1990', top='25'):
    res, full, out = Path(res), Path(full), Path(out); out.mkdir(parents=True, exist_ok=True)
    K = pd.read_csv(crises, dtype=str, keep_default_na=False).drop_duplicates('crisno')
    K = K[K.start_date >= f'{y0}-01-01'][['crisno', 'crisname', 'start_date', 'end_date', 'US_force_init']]
    PRE = os.environ.get('PRE') == '1'   # where force was used, only statements dated before US_force_init (codebook 'pre' slice)
    sl = 'pre' if PRE else 'all'; tagp = '_preforce' if PRE else ''
    ids = set(K.crisno)
    S = pd.read_csv(cs, dtype=str, keep_default_na=False)
    S = S[(S.slice == sl) & S.crisis_id.isin(ids) & (S.icpsr != '')].copy()
    S['s'] = S.s.astype(float); S['n'] = S.n.astype(float)
    W = pd.read_csv(full / 'all_csumf.csv', dtype=str, keep_default_na=False, usecols=['uid', 'crisis_id', 'icpsr', 'party', 'date'])
    W = W[W.crisis_id.isin(ids) & (W.icpsr != '')].merge(
        pd.read_csv(full / 'all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'family', 'unit']), on='uid')
    W = W[W.family != 'pres']; W['unit'] = np.where(W.unit != '', W.unit, W.uid)
    if PRE:
        fi = W.crisis_id.map(K.set_index('crisno').US_force_init).fillna('')
        W = W[(fi == '') | (W.date < fi)]
    rows = []
    for m in MODELS:
        L, fams = {}, set()
        for fam, tag in F.TAGS.items():
            d = F.labels(res / f'{tag}_{m}_tri.jsonl'); L.update({(fam, k): v for k, v in d.items()})
            if d: fams.add(fam)
        x = W[W.family.isin(fams)].copy(); x['v'] = [F.NUM.get(L.get((f, u), ''), np.nan) for f, u in zip(x.family, x.unit)]
        x = x.dropna(subset=['v'])
        nw = x.groupby(['crisis_id', 'icpsr']).agg(s=('v', 'sum'), n=('v', 'size'), party=('party', 'first')).reset_index().assign(src='new')
        cr = S[S.model == m].groupby(['crisis_id', 'icpsr', 'src']).agg(s=('s', 'sum'), n=('n', 'sum'), party=('party', 'first')).reset_index()
        A = pd.concat([cr, nw])
        A = A.groupby(['crisis_id', 'icpsr']).agg(s=('s', 'sum'), n=('n', 'sum'), party=('party', lambda z: next((p for p in z if p), '')),
                                                  srcs=('src', lambda z: '+'.join(sorted(set(z))))).reset_index()
        A['iss'] = A.s / A.n
        for c, g in A.groupby('crisis_id'):
            r = dict(crisis_id=c, model=m, lawmakers=len(g), statements=int(g.n.sum()),
                     n_record=int((g.srcs.str.contains('CR')).sum()), n_quorum=int(g.srcs.str.contains('Quorum').sum()),
                     n_new=int(g.srcs.str.contains('new').sum()), all_css=g.iss.mean() - .5)
            for p in ('R', 'D'):
                h = g[g.party == p]; r[f'{p}_css'] = h.iss.mean() - .5 if len(h) else np.nan; r[f'{p}_n'] = len(h)
            r['R_minus_D'] = r['R_css'] - r['D_css']; rows.append(r)
    T = pd.DataFrame(rows).merge(K.rename(columns={'crisno': 'crisis_id'}), on='crisis_id')
    T.to_csv(out / f'party_gap_crises_{y0}on{tagp}_all.csv', index=False)
    e = T[T.model == 'ensemble'].sort_values('lawmakers', ascending=False)
    keep = e[(e.R_n >= 5) & (e.D_n >= 5)].head(int(top)).crisis_id.tolist()
    E = T[T.crisis_id.isin(keep)]
    Ens = E[E.model == 'ensemble'].sort_values('start_date').reset_index(drop=True)
    wide = E.pivot_table(index='crisis_id', columns='model', values='R_minus_D')
    Ens.merge(wide, left_on='crisis_id', right_index=True).to_csv(out / f'party_gap_top{top}_{y0}on{tagp}.csv', index=False)
    print(Ens[['crisis_id', 'crisname', 'start_date', 'lawmakers', 'R_css', 'D_css', 'R_minus_D']].round(2).to_string())

    n = len(Ens)
    fig, ax = plt.subplots(figsize=(13, 0.42 * n + 2.6))
    fig.subplots_adjust(left=0.37, right=0.72, top=1 - 1.75 / (0.42 * n + 2.6), bottom=0.9 / (0.42 * n + 2.6))
    y = np.arange(n)[::-1]
    for i, r in Ens.iterrows():
        yy = y[i]
        ax.plot([r.D_css, r.R_css], [yy, yy], color='#bdbdbd', lw=2.2, zorder=1)
        ax.scatter([r.R_css], [yy], s=58, color=PC['R'], zorder=3, edgecolor='white', lw=1)
        ax.scatter([r.D_css], [yy], s=58, color=PC['D'], zorder=3, edgecolor='white', lw=1)
    ax.axvline(0, color='#888', lw=0.8, zorder=0)
    ax.set_yticks(y)
    ax.set_yticklabels([f"{(r.crisname if len(r.crisname) <= 44 else r.crisname[:42] + '…')}  ({r.start_date[:7]}" + (f"; force {r.US_force_init[:7]})" if PRE and r.US_force_init else ')') for r in Ens.itertuples()], fontsize=9)
    ax.set_xlim(-0.53, 0.53); ax.set_xticks([-0.4, -0.2, 0, 0.2, 0.4])
    ax.set_xlabel('CSS (support − 0.5): −0.5 every lawmaker opposes force, +0.5 every lawmaker supports it', fontsize=9)
    ax.grid(axis='x', color='#eee', lw=0.6); ax.set_ylim(-0.7, n - 0.3)
    for s in ('top', 'right', 'left'): ax.spines[s].set_visible(False)
    ax.tick_params(axis='y', length=0)
    # gap columns
    cols = [('ensemble', 'R−D\nensemble'), ('luna', 'Luna'), ('gemini', 'Gemini'), ('grok', 'Grok'), (None, 'lawmakers\n(R / D)')]
    for k, (m, h) in enumerate(cols):
        xt = 1.08 + 0.095 * k + (0.03 if m is None else 0)
        ax.text(xt, n - 0.3, h, transform=ax.get_yaxis_transform(), ha='center', va='bottom', fontsize=8.5, fontweight='bold' if k == 0 else None, color='#333')
        for i, r in Ens.iterrows():
            if m is None:
                t = f"{int(r.R_n)} / {int(r.D_n)}"
            else:
                v = wide.loc[r.crisis_id].get(m, np.nan); t = '' if pd.isna(v) else f"{v:+.2f}"
            ax.text(xt, y[i], t, transform=ax.get_yaxis_transform(), ha='center', va='center', fontsize=8.6,
                    color='#191919' if k == 0 else '#555', fontweight='bold' if k == 0 else None)
    fig.suptitle(f'Republicans vs Democrats on the use of force, {top} most-discussed crises since {y0}' + (', before force was used' if PRE else ''), x=0.02, ha='left', y=1 - 0.35 / (0.42 * n + 2.6), fontsize=13.5, fontweight='bold')
    fig.text(0.02, 1 - 0.75 / (0.42 * n + 2.6),
             'Each lawmaker pools all statements on the crisis: Congressional Record, Quorum (press releases, social media, floor and hearing statements) and the new media\n'
             '(hearings, CQ, bills, report views). Dots = ensemble (CSUMF rule, 2 of 3 models). Crises ranked by lawmakers taking a position, shown in chronological order.\n'
             'Right columns: R − D gap under each coder (Grok and the ensemble use only the new-media families Grok has finished). CSUMF crisis windows.' +
             ('\nWhere the U.S. used force, only statements dated before the first use of force (CSUMF US_force_init) count; date after the crisis name = first use of force.' if PRE else ''),
             fontsize=8.6, color='#444', va='top')
    ax.legend(handles=[Line2D([], [], ls='none', marker='o', ms=8, color=PC['R'], label='Republicans'),
                       Line2D([], [], ls='none', marker='o', ms=8, color=PC['D'], label='Democrats')],
              loc='lower left', bbox_to_anchor=(0, 1.0), ncol=2, frameon=False, fontsize=9)
    for ext in ('png', 'pdf'): fig.savefig(out / f'party_gap_top{top}_{y0}on{tagp}.{ext}', dpi=200 if ext == 'png' else None)


if __name__ == '__main__':
    main(*sys.argv[1:])
