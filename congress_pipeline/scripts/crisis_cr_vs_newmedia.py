"""Per-crisis CSS: Congressional Record vs the new (non-Record) media, one point per crisis, four coders (Dec 8 2026).

Record: CSUMF CR_crises labels summed per lawmaker on the Mac (crisis_speaker.csv, src CR). New media: the labeled
NewMedia_crises_wide master (hearings, executive sessions, unpublished transcripts, White House tapes, CQ, FRUS, bills,
report views, letters), lawmakers only (presidential statements and rows without an ICPSR id dropped).
Michael's rules: pre-force slice (where the U.S. used force, only statements dated before CSUMF US_force_init; the
Record's 'pre' slice), lawmaker-weighted: ISS = sum tri_num / n per lawmaker, CSS = mean ISS - 0.5.
QUORUM=1 adds Quorum's non-floor material (social media, press releases, newsletters, letters, hearing statements;
Quorum floor statements are Record copies and stay out) to the non-Record side.
NOBILLS=1 drops bills and committee report views (one label copied to every cosponsor/signer, so a single measure can
decide a crisis's non-Record CSS) and keeps only what lawmakers said or were recorded saying.
Usage: python3 crisis_cr_vs_newmedia.py CRISIS_SPEAKER_CSV NEWMEDIA_CRISES_WIDE OUTDIR [MIN_LAWMAKERS]
"""
import os, sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt

MODELS = [('ensemble', 'Ensemble (2 of 3 models)'), ('luna', 'Luna'), ('gemini', 'Gemini'), ('grok', 'Grok')]


def main(cs, nm, out, mn='5'):
    out = Path(out); out.mkdir(parents=True, exist_ok=True); mn = int(mn)
    Q = os.environ.get('QUORUM') == '1'; NB = os.environ.get('NOBILLS') == '1'
    tag = ('_plus_quorum' if Q else '') + ('_nobills' if NB else '') + ('' if mn == 5 else f'_min{mn}')
    S = pd.read_csv(cs, dtype=str, keep_default_na=False)
    S = S[(S.slice == 'pre') & (S.icpsr != '')].copy(); S['s'] = S.s.astype(float); S['n'] = S.n.astype(float)
    cols = ['crisis_id', 'crisis_name', 'date', 'us_force_init', 'icpsr', 'corpus', 'start_date'] + [f'{m}_tri_num' for m, _ in MODELS]
    W = pd.read_csv(nm, dtype=str, keep_default_na=False, usecols=cols)
    W = W[(W.corpus != 'Presidency') & (W.icpsr != '')]
    if NB: W = W[~W.corpus.isin(['Bills', 'Reports'])]
    W = W[(W.us_force_init == '') | (W.date < W.us_force_init)]
    names = W.drop_duplicates('crisis_id').set_index('crisis_id')[['crisis_name', 'start_date']]
    kf = os.environ.get('CRISES', '/mnt/project-files/csumf/CSUMF_Crises_v2.csv')   # names for crises with no new-media rows
    if os.path.exists(kf):
        K = pd.read_csv(kf, dtype=str, keep_default_na=False).drop_duplicates('crisno').set_index('crisno')
        K = K.rename(columns={'crisname': 'crisis_name'})[['crisis_name', 'start_date']]
        names = pd.concat([names, K[~K.index.isin(names.index)]])
    rows = []
    for m, _ in MODELS:
        x = W[W[f'{m}_tri_num'] != ''].copy(); x['v'] = x[f'{m}_tri_num'].astype(float)
        nw = x.groupby(['crisis_id', 'icpsr']).agg(s=('v', 'sum'), n=('v', 'size')).reset_index()
        if Q:
            q = S[(S.src == 'Quorum') & (S.model == m) & (S.document_type != 'Floor Statement')]
            q = q.groupby(['crisis_id', 'icpsr']).agg(s=('s', 'sum'), n=('n', 'sum')).reset_index()
            nw = pd.concat([nw, q]).groupby(['crisis_id', 'icpsr']).sum().reset_index()
        cr = S[(S.src == 'CR') & (S.model == m)].groupby(['crisis_id', 'icpsr']).agg(s=('s', 'sum'), n=('n', 'sum')).reset_index()
        for side, d in (('cr', cr), ('new', nw)):
            d = d[d.n > 0].assign(iss=lambda z: z.s / z.n)
            g = d.groupby('crisis_id').agg(css=('iss', lambda z: z.mean() - .5), lawmakers=('iss', 'size'), statements=('n', 'sum'))
            rows.append(g.add_prefix(f'{side}_').assign(model=m).reset_index())
    T = pd.concat(rows).groupby(['crisis_id', 'model']).first().reset_index()
    T = T.merge(names, left_on='crisis_id', right_index=True, how='left')
    T.to_csv(out / f'crisis_cr_vs_newmedia{tag}_all.csv', index=False)

    fig, axs = plt.subplots(2, 2, figsize=(11.5, 11.2), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.08, right=0.98, top=0.85 if Q else 0.86, bottom=0.07, hspace=0.16, wspace=0.08)
    summ = []
    for ax, (m, lab) in zip(axs.flat, MODELS):
        d = T[(T.model == m) & (T.cr_lawmakers >= mn) & (T.new_lawmakers >= mn)].copy()
        r = d[['cr_css', 'new_css']].corr().iloc[0, 1]
        diff = (d.new_css - d.cr_css); same = (np.sign(d.new_css) == np.sign(d.cr_css)).mean()
        summ.append(dict(model=m, crises=len(d), r=r, mean_cr=d.cr_css.mean(), mean_new=d.new_css.mean(), mean_diff=diff.mean(),
                         median_abs_diff=diff.abs().median(), same_sign=same))
        sz = 8 + 120 * np.sqrt(np.minimum(d.cr_lawmakers, d.new_lawmakers) / 300)
        ax.plot([-.5, .5], [-.5, .5], color='#9e9e9e', lw=1, ls='--', zorder=1)
        ax.axhline(0, color='#e0e0e0', lw=.8, zorder=0); ax.axvline(0, color='#e0e0e0', lw=.8, zorder=0)
        ax.scatter(d.cr_css, d.new_css, s=sz, color='#3f6fb5', alpha=.55, edgecolor='white', lw=.6, zorder=3)
        big = d[(np.minimum(d.cr_lawmakers, d.new_lawmakers) >= 40)].assign(ad=diff.abs()).sort_values('ad', ascending=False).head(6)
        if m == 'ensemble':
            placed = []
            for rr in big.sort_values('new_css', ascending=False).itertuples():
                nm_ = str(rr.crisis_name).strip()
                if '(' not in nm_: nm_ += f" ({str(rr.start_date)[:4]})"
                nm_ = nm_ if len(nm_) <= 30 else nm_[:28] + '…'
                dy = 3
                for (px, py, pdy) in placed:
                    if abs(px - rr.cr_css) < .2 and abs(py - rr.new_css) < .04: dy = pdy - 11
                placed.append((rr.cr_css, rr.new_css, dy))
                ha = 'right' if rr.cr_css > .3 else 'left'
                ax.annotate(nm_, (rr.cr_css, rr.new_css), xytext=(-5 if ha == 'right' else 5, dy), textcoords='offset points',
                            fontsize=7.4, color='#333', ha=ha)
        ax.set_title(f"{lab}:  {len(d)} crises, r = {r:.2f}, mean gap {diff.mean():+.2f}, same sign {same:.0%}", fontsize=10, loc='left')
        ax.set_xlim(-.52, .52); ax.set_ylim(-.52, .52); ax.set_aspect('equal')
        ax.grid(color='#f2f2f2', lw=.6)
        for s_ in ('top', 'right'): ax.spines[s_].set_visible(False)
    for ax in axs[1]: ax.set_xlabel('CSS from the Congressional Record (CSUMF)', fontsize=10)
    for ax in axs[:, 0]: ax.set_ylabel('CSS from non-Record material only' + (' (+ Quorum non-floor)' if Q else ''), fontsize=10)
    for k in (40, 150, 400):
        axs[0, 0].scatter([], [], s=8 + 120 * np.sqrt(k / 300), color='#3f6fb5', alpha=.55, label=f'{k} lawmakers')
    axs[0, 0].legend(loc='upper left', frameon=False, fontsize=8, title='point size = lawmakers\n(smaller side)', title_fontsize=8)
    fig.suptitle('Congressional sentiment on the use of force, crisis by crisis: Congressional Record vs non-Record material' + (', bills left out' if NB else ''), x=0.02, ha='left', y=0.975, fontsize=13.5, fontweight='bold')
    src = ('hearings, executive sessions, unpublished transcripts, White House tapes, CQ Almanac, FRUS' + ('' if NB else ', bills, report views')
           + (';\nplus Quorum social media, press releases, newsletters, letters and hearing statements (Quorum floor statements left out: they copy the Record)' if Q else ''))
    fig.text(0.02, 0.945, f'One point per CSUMF crisis with at least {mn} lawmakers taking a position on each side. CSS = mean lawmaker support score − 0.5 (−0.5 all oppose force, +0.5 all support).\n'
             f'Non-Record = {src}. Lawmakers only (presidential statements left out).\n'
             'Where the U.S. used force, only statements dated before the first use of force count. Dashed line = equal CSS. Labels: biggest gaps among crises with 40+ lawmakers on each side.',
             fontsize=8.4, color='#444', va='top')
    for ext in ('png', 'pdf'): fig.savefig(out / f'crisis_cr_vs_newmedia{tag}.{ext}', dpi=200 if ext == 'png' else None)
    Sm = pd.DataFrame(summ); Sm.to_csv(out / f'crisis_cr_vs_newmedia{tag}_summary.csv', index=False)
    print(Sm.round(3).to_string())
    # same comparison at higher thresholds (ensemble)
    for k in (10, 20, 40):
        d = T[(T.model == 'ensemble') & (T.cr_lawmakers >= k) & (T.new_lawmakers >= k)]
        print(f'ensemble >= {k} lawmakers: {len(d)} crises, r = {d.cr_css.corr(d.new_css):.2f}, mean gap {(d.new_css - d.cr_css).mean():+.3f}')


if __name__ == '__main__':
    main(*sys.argv[1:])
