"""Private vs public sentiment, one point per crisis, four coders.
x = private CSS of the crisis: mean over lawmakers of their ISS in private media (executive sessions, unpublished hearing
    transcripts, White House tapes, FRUS accounts, FRUS letters; Dec 8 full run) - 0.5.
y = public CSS: CSUMF crisis CSS from the Congressional Record (CSUMF_CSS_v2, same coder; Quorum where no CR row),
    or, with PUBLIC=new, from the public new media (published hearings, CQ, bills, report views).
Crises with fewer than MIN lawmakers on the private side are dropped. Usage: python3 private_public_crisis.py RESULTS_DIR FULL_DIR OUT.pdf"""
import os, sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
sys.path.insert(0, str(Path(__file__).resolve().parent))
import full_prelim_css as F
import plot4
PRIV = {'Executive sessions', 'Hearings (unpublished)', 'WH tapes', 'FRUS', 'FRUS letters'}
MIN = int(os.environ.get('MIN', 3))


def main(res, full, out):
    res, full = Path(res), Path(full)
    W = pd.read_csv(full / 'all_csumf.csv', dtype=str, keep_default_na=False, usecols=['uid', 'crisis_id', 'crisis_name', 'icpsr', 'date', 'document_type'])
    W = W.merge(pd.read_csv(full / 'all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'family', 'unit']), on='uid')
    W = W[(W.family != 'pres') & (W.icpsr != '')].copy(); W['unit'] = np.where(W.unit != '', W.unit, W.uid)
    W['medium'] = np.where(W.family == 'bill', 'Bills', np.where(W.family == 'report', 'Report views', W.document_type.map(F.MED).fillna(W.document_type)))
    W.loc[W.document_type.str.startswith('Letter or memorandum written'), 'medium'] = 'FRUS letters'
    W['side'] = np.where(W.medium.isin(PRIV), 'private', 'public')
    names = W.groupby('crisis_id').crisis_name.first(); year = W.groupby('crisis_id').date.min().str[:4]
    have = {}
    for m in plot4.MODELS:
        L = {}
        for fam, tag in F.TAGS.items():
            d = F.labels(res / f'{tag}_{m}_tri.jsonl'); L.update({(fam, k): v for k, v in d.items()})
            if d: have.setdefault(m, set()).add(fam)
        W[m] = [L.get((f, u), '') for f, u in zip(W.family, W.unit)]
    C = pd.read_csv('/mnt/project-files/csumf/CSUMF_CSS_v2.csv', dtype={'crisno': str}).sort_values('corpus').drop_duplicates('crisno').set_index('crisno')
    pub_new = os.environ.get('PUBLIC') == 'new'
    pool = None
    if os.environ.get('POOL'):   # crisis_speaker.csv from the Mac: src,slice,crisis_id,icpsr,party,model,document_type,s,n
        pool = pd.read_csv(os.environ['POOL'], dtype={'crisis_id': str, 'icpsr': str}, keep_default_na=False)
        pool = pool[(pool.slice == 'all') & (pool.icpsr != '')]
    fig = plt.figure(figsize=(13, 12.8)); rows = []
    for i, m in enumerate(plot4.MODELS):
        X = W[W.family.isin(have[m])].assign(v=lambda d: d[m].map(F.NUM)).dropna(subset=['v'])
        pr = X[X.side == 'private'].groupby(['crisis_id', 'icpsr']).v.mean().groupby('crisis_id').agg(['mean', 'size'])
        pr = pr[pr['size'] >= MIN]
        if pool is not None:   # public = Record + Quorum + public new media, pooled per lawmaker
            nw = X[X.side == 'public'].groupby(['crisis_id', 'icpsr']).v.agg(s='sum', n='size').reset_index()
            cr = pool[pool.model == m].groupby(['crisis_id', 'icpsr'])[['s', 'n']].sum().reset_index()
            A = pd.concat([nw, cr]).groupby(['crisis_id', 'icpsr'])[['s', 'n']].sum()
            pu = (A.s / A.n).groupby('crisis_id').agg(['mean', 'size'])
            P = pd.DataFrame({'private': pr['mean'] - .5, 'n_private': pr['size']}).join(pd.DataFrame({'public': pu['mean'] - .5, 'n_public': pu['size']}), how='inner')
            P = P[P.n_public >= 5]
        elif pub_new:
            pu = X[X.side == 'public'].groupby(['crisis_id', 'icpsr']).v.mean().groupby('crisis_id').agg(['mean', 'size'])
            P = pd.DataFrame({'private': pr['mean'] - .5, 'n_private': pr['size']}).join(pd.DataFrame({'public': pu['mean'] - .5, 'n_public': pu['size']}), how='inner')
        else:
            P = pd.DataFrame({'private': pr['mean'] - .5, 'n_private': pr['size']})
            P['public'] = [C.loc[c, f'{m}_tri_css_all'] if c in C.index else np.nan for c in P.index]
            P['n_public'] = [C.loc[c, f'{m}_tri_n_all'] if c in C.index else np.nan for c in P.index]
            P['public_corpus'] = [C.loc[c, 'corpus'] if c in C.index else '' for c in P.index]
            P = P.dropna(subset=['public']); P = P[P.n_public >= 5]
        P['crisis_name'] = P.index.map(names); P['year'] = P.index.map(year); P['model'] = m; rows.append(P.reset_index())
        r, c_ = divmod(i, 2)
        ax = fig.add_axes([0.07 + c_ * 0.48, 0.065 + (1 - r) * 0.425, 0.40, 0.345])
        plot4.style(ax); ax.grid(axis='x', color='#eeeeee', lw=0.8)
        yr = P.year.astype(int)
        sc = ax.scatter(P.private, P.public, s=18 + 9 * np.sqrt(P.n_private), c=yr, cmap='viridis', vmin=1945, vmax=2022, alpha=0.85,
                        edgecolors='white', linewidths=0.7, zorder=3)
        ax.plot([-.55, .55], [-.55, .55], color='#999999', lw=1, ls='--', zorder=1)
        ax.axhline(0, color='#cccccc', lw=0.8, zorder=1); ax.axvline(0, color='#cccccc', lw=0.8, zorder=1)
        lab = P.sort_values('n_private', ascending=False).head(5).sort_values('public', ascending=False)
        placed = []
        for j, (cid, row) in enumerate(lab.iterrows()):
            ty = min(row.public + 0.06, 0.48)
            while any(abs(ty - q) < 0.045 for q in placed): ty -= 0.05
            placed.append(ty)
            ax.annotate(row.crisis_name, (row.private, row.public), xytext=(-0.56, ty), textcoords='data', fontsize=6.5, color='#444444',
                        ha='left', va='center', zorder=4, arrowprops=dict(arrowstyle='-', color='#cccccc', lw=0.6, shrinkA=2, shrinkB=3))
        ax.set_xlim(-.58, .58); ax.set_ylim(-.58, .58); ax.set_aspect('equal')
        t = [-.5, -.25, 0, .25, .5]; ax.set_xticks(t); ax.set_yticks(t)
        ax.set_xticklabels(['−.5\noppose', '−.25', '0', '+.25', '+.5\nsupport']); ax.set_yticklabels(['−.5 oppose', '−.25', '0', '+.25', '+.5 support'])
        ax.set_xlabel('private CSS (executive sessions, unpublished hearings, WH tapes, FRUS)', fontsize=8, color='#666666')
        ax.set_ylabel('public CSS (' + ('Record + Quorum + published hearings, CQ, bills, views' if pool is not None else 'published hearings, CQ, bills, report views' if pub_new else 'Congressional Record, CSUMF') + ')', fontsize=8, color='#666666')
        d = P.public - P.private; rr = np.corrcoef(P.private, P.public)[0, 1] if len(P) > 2 else np.nan
        ax.set_title(plot4.NAME[m], loc='left', fontsize=10.5, color=plot4.COL[m], fontweight='bold', pad=4)
        ax.text(.55, -.12, f'{len(P)} crises; r = {rr:.2f}\nmean public − private = {d.mean():+.2f} (median {d.median():+.2f})\n'
                f'public higher in {(d > 0).mean():.0%} of crises', fontsize=8, color='#191919', va='top', ha='right')
        ax.text(.55, -.53, '↓ more supportive in private', fontsize=7.5, color='#888888', ha='right', va='bottom')
        ax.text(-.05, .56, 'more supportive in public ↑', fontsize=7.5, color='#888888', ha='right', va='center')
    cax = fig.add_axes([0.70, 0.905, 0.25, 0.012]); cb = fig.colorbar(sc, cax=cax, orientation='horizontal')
    cb.set_label('crisis year', fontsize=8, color='#666666'); cb.ax.tick_params(labelsize=7, colors='#666666'); cb.outline.set_visible(False)
    A = pd.concat(rows); A.to_csv(str(out).replace('.pdf', '.csv'), index=False)
    fig.text(0.07, 0.985, 'Private vs public congressional sentiment on the use of force: one point per crisis', fontsize=14, color='#191919', va='top')
    fig.text(0.07, 0.957, f'CSS = mean lawmaker ISS − 0.5 (support 1, mixed .5, oppose 0). Private = lawmakers\' executive-session and unpublished hearing remarks, White House tapes, '
             f'FRUS accounts and letters (Dec 8 run).\nPublic = ' + ('each lawmaker\'s Congressional Record and Quorum statements (CSUMF, same coder) pooled with their published hearings, CQ, bills and report views.\n' if pool is not None else 'published hearings, CQ, bills and report views (Dec 8 run). ' if pub_new else
             'the crisis\'s CSUMF Congressional Record CSS, same coder (Quorum where the Record has none). ') +
             f'Crises with at least {MIN} lawmakers on the private side' + ('' if pub_new else ' and 5 on the public side') + '.\nDot size = private lawmakers; labels = the 5 crises with the most private lawmakers.\n'
             'Grok and the ensemble lack the ~2% of new-media answers still stuck at xAI; ensemble = CSUMF rule, no Opus tiebreak yet.',
             fontsize=8, color='#666666', va='top')
    fig.savefig(out); fig.savefig(str(out).replace('.pdf', '.png'), dpi=150); plt.close(fig)
    for m, P in A.groupby('model', sort=False):
        d = P.public - P.private
        print(m, len(P), 'r=%.2f' % np.corrcoef(P.private, P.public)[0, 1], 'diff mean %+.3f median %+.3f' % (d.mean(), d.median()), 'pub>priv %.2f' % (d > 0).mean(),
              'priv %+.3f pub %+.3f' % (P.private.mean(), P.public.mean()))


if __name__ == '__main__':
    main(*sys.argv[1:4])
