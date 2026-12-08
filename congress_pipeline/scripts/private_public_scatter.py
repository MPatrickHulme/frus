"""Private vs public sentiment, one point per lawmaker x crisis (Dec 8 full run, four coders).
Private = executive sessions, unpublished hearing transcripts, White House tapes, FRUS accounts and FRUS letters.
Public  = published hearings, CQ Almanac, bills, report views (+ the Congressional Record when CR_ISS is given:
          crisis_id,icpsr,s,n,model = sum/count of tri_num per lawmaker-crisis in CSUMF CR_crises_wide).
Score = mean tri_num over the lawmaker's relevant statements of that kind in the crisis - 0.5.
Grok and the ensemble only have first-person transcripts and letters so far (no FRUS accounts, CQ, bills, views).
Usage: python3 private_public_scatter.py RESULTS_DIR FULL_DIR OUT.pdf [CR_ISS.csv]"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
sys.path.insert(0, str(Path(__file__).resolve().parent))
import full_prelim_css as F
import plot4

PRIV = {'Executive sessions', 'Hearings (unpublished)', 'WH tapes', 'FRUS', 'FRUS letters'}
PARTY = {'D': '#257de0', 'R': '#ec4647'}


def main(res, full, out, cr=None):
    res, full = Path(res), Path(full)
    W = pd.read_csv(full / 'all_csumf.csv', dtype=str, keep_default_na=False, usecols=['uid', 'crisis_id', 'icpsr', 'party', 'document_type'])
    W = W.merge(pd.read_csv(full / 'all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'family', 'unit']), on='uid')
    W = W[(W.family != 'pres') & (W.icpsr != '')].copy(); W['unit'] = np.where(W.unit != '', W.unit, W.uid)
    W['medium'] = np.where(W.family == 'bill', 'Bills', np.where(W.family == 'report', 'Report views', W.document_type.map(F.MED).fillna(W.document_type)))
    W.loc[W.document_type.str.startswith('Letter or memorandum written'), 'medium'] = 'FRUS letters'
    W['side'] = np.where(W.medium.isin(PRIV), 'private', 'public')
    have = {}
    for m in plot4.MODELS:
        L = {}
        for fam, tag in F.TAGS.items():
            d = F.labels(res / f'{tag}_{m}_tri.jsonl'); L.update({(fam, k): v for k, v in d.items()})
            if d: have.setdefault(m, set()).add(fam)
        W[m] = [L.get((f, u), '') for f, u in zip(W.family, W.unit)]
    CR = pd.read_csv(cr, dtype={'icpsr': str, 'crisis_id': str}) if cr else None
    party = W[W.party != ''].groupby('icpsr').party.first()
    fig = plt.figure(figsize=(13, 12.5)); rows = []
    for i, m in enumerate(plot4.MODELS):
        X = W[W.family.isin(have[m])].assign(v=lambda d: d[m].map(F.NUM)).dropna(subset=['v'])
        g = X.groupby(['crisis_id', 'icpsr', 'side']).v.agg(['sum', 'size']).unstack('side')
        if CR is not None:
            c = CR[CR.model == m].groupby(['crisis_id', 'icpsr'])[['s', 'n']].sum()
            g[('sum', 'public')] = g.get(('sum', 'public'), 0).fillna(0).add(c.s, fill_value=0)
            g[('size', 'public')] = g.get(('size', 'public'), 0).fillna(0).add(c.n, fill_value=0)
        g = g.dropna(); g = g[(g[('size', 'private')] > 0) & (g[('size', 'public')] > 0)]
        P = pd.DataFrame({'private': g[('sum', 'private')] / g[('size', 'private')] - .5, 'public': g[('sum', 'public')] / g[('size', 'public')] - .5,
                          'n_private': g[('size', 'private')], 'n_public': g[('size', 'public')]}).reset_index()
        P['party'] = P.icpsr.map(party).fillna(''); P['model'] = m; rows.append(P)
        r, c_ = divmod(i, 2)
        ax = fig.add_axes([0.07 + c_ * 0.48, 0.07 + (1 - r) * 0.42, 0.40, 0.34])
        plot4.style(ax); ax.grid(axis='x', color='#eeeeee', lw=0.8)
        rng = np.random.default_rng(1)
        jx, jy = rng.uniform(-.025, .025, len(P)), rng.uniform(-.025, .025, len(P))
        for p_, col in PARTY.items():
            k = (P.party == p_).values
            ax.scatter(P.private[k] + jx[k], P.public[k] + jy[k], s=10 + 6 * np.sqrt(P.n_private[k] + P.n_public[k]), c=col, alpha=0.45,
                       edgecolors='white', linewidths=0.6, zorder=3)
        ax.plot([-.55, .55], [-.55, .55], color='#999999', lw=1, ls='--', zorder=1)
        ax.axhline(0, color='#cccccc', lw=0.8, zorder=1); ax.axvline(0, color='#cccccc', lw=0.8, zorder=1)
        ax.set_xlim(-.58, .58); ax.set_ylim(-.58, .58); ax.set_aspect('equal')
        t = [-.5, -.25, 0, .25, .5]; ax.set_xticks(t); ax.set_yticks(t)
        ax.set_xticklabels(['−.5\noppose', '−.25', '0', '+.25', '+.5\nsupport']); ax.set_yticklabels(['−.5 oppose', '−.25', '0', '+.25', '+.5 support'])
        ax.set_xlabel('private (executive sessions, unpublished hearings, WH tapes, FRUS)', fontsize=8, color='#666666')
        ax.set_ylabel('public (' + ('Record, ' if CR is not None else '') + 'published hearings, CQ, bills, report views)', fontsize=8, color='#666666')
        d = P.public - P.private
        same = ((P.private * P.public) > 0).mean(); opp = ((P.private * P.public) < 0).mean()
        rr = np.corrcoef(P.private, P.public)[0, 1] if len(P) > 2 else np.nan
        ax.set_title(f'{plot4.NAME[m]}', loc='left', fontsize=10.5, color=plot4.COL[m], fontweight='bold', pad=4)
        ax.text(-.55, .53, f'{len(P)} lawmaker-crisis pairs, {P.crisis_id.nunique()} crises\nr = {rr:.2f}; same direction {same:.0%}, opposite {opp:.0%}\n'
                f'mean public − private = {d.mean():+.2f}', fontsize=8, color='#191919', va='top')
        ax.text(.53, -.53, 'more supportive\nin private', fontsize=7.5, color='#888888', ha='right', va='bottom')
        ax.text(-.53, .30, 'more supportive\nin public', fontsize=7.5, color='#888888', ha='left', va='top')
    A = pd.concat(rows); A.to_csv(str(out).replace('.pdf', '.csv'), index=False)
    hs = [Line2D([], [], ls='none', marker='o', ms=7, mfc=PARTY['D'], mec='white', alpha=.7, label='Democrat'),
          Line2D([], [], ls='none', marker='o', ms=7, mfc=PARTY['R'], mec='white', alpha=.7, label='Republican'),
          Line2D([], [], color='#999999', ls='--', lw=1, label='same score in private and public')]
    fig.legend(handles=hs, loc='upper left', bbox_to_anchor=(0.065, 0.905), ncol=3, frameon=False, fontsize=9)
    fig.text(0.07, 0.985, 'Private vs public sentiment on the use of force: one point per lawmaker per crisis', fontsize=14, color='#191919', va='top')
    fig.text(0.07, 0.955, 'Score = mean of the lawmaker\'s relevant statements of that kind in the crisis (support 1, mixed .5, oppose 0) − 0.5; '
             'only lawmakers with at least one relevant private and one relevant public statement.\n'
             + ('Public includes the lawmaker\'s Congressional Record speeches in the crisis (CSUMF, same coder). ' if CR is not None else
                'Public here = new media only (the Record is not yet joined at the lawmaker level). ') +
             'Dot size = statements. Points jittered slightly; many sit on the corners because most pairs rest on 1–3 statements.\n'
             'Grok and the ensemble cover only transcripts and letters so far (FRUS accounts, CQ, bills and report views wait for Grok\'s last batches); '
             'ensemble = CSUMF rule, no Opus tiebreak yet.', fontsize=8, color='#666666', va='top')
    fig.savefig(out); fig.savefig(str(out).replace('.pdf', '.png'), dpi=150); plt.close(fig)
    for m, P in A.groupby('model', sort=False):
        d = P.public - P.private
        print(m, len(P), 'r=%.2f' % np.corrcoef(P.private, P.public)[0, 1], 'diff=%+.3f' % d.mean(), 'same=%.2f' % ((P.private * P.public) > 0).mean(),
              'D diff=%+.3f' % d[P.party == 'D'].mean(), 'R diff=%+.3f' % d[P.party == 'R'].mean(),
              'mean priv=%+.3f pub=%+.3f' % (P.private.mean(), P.public.mean()))


if __name__ == '__main__':
    main(*sys.argv[1:5])
