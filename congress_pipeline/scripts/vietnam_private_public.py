"""Vietnam War by year: private vs public congressional sentiment, four coders.
Private = executive sessions, unpublished hearing transcripts, White House tapes, FRUS accounts and letters.
Public  = Congressional Record speeches (CR lawmaker-year sums, same coder) + published hearings, CQ, bills, report views.
Each lawmaker-year pools all of that lawmaker's relevant statements on each side; CSS = mean lawmaker ISS - 0.5.
Mode crises (default): the 13 CSUMF Vietnam crisis windows; new media from the Dec 8 full run (RESULTS_DIR, FULL_DIR);
  CR from CR_YEAR_SPEAKER (year,icpsr,s,n,party,model; CR_crises_wide, VN crises).
Mode war (WAR_DIR set): the whole war 1954-75; new media from the war files (WAR_DIR/war_csumf.csv + war_sidecar.csv, labels
  in RESULTS_DIR as x v <family> tags); CR from CR_wars_wide (war,year,icpsr,party,model,s,n; war == vietnam).
Usage: python3 vietnam_private_public.py RESULTS_DIR FULL_DIR CR_YEAR_SPEAKER OUT.pdf"""
import os, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import full_prelim_css as F
import plot4
VN = ['210', '213', '10121', '10122', '225', '230', '237', '241', '246', '249', '10123', '258', '259']
PRIV = {'Executive sessions', 'Hearings (unpublished)', 'WH tapes', 'FRUS', 'FRUS letters'}


def load(res, full, war_dir):
    if war_dir:
        wd = Path(war_dir)
        W = pd.read_csv(wd / 'war_csumf.csv', dtype=str, keep_default_na=False, usecols=['uid', 'icpsr', 'party', 'date', 'document_type'])
        S = pd.read_csv(wd / 'war_sidecar.csv', dtype=str, keep_default_na=False)
        W = W.merge(S[['uid', 'family', 'unit', 'war']], on='uid'); W = W[W.war == 'vietnam']
        tags = {f: 'xv' + {'first': 'f', 'third': 't', 'letter': 'l', 'bill': 'b', 'report': 'r', 'pres': 'p'}[f] for f in ('first', 'third', 'letter', 'bill', 'report')}
    else:
        W = pd.read_csv(Path(full) / 'all_csumf.csv', dtype=str, keep_default_na=False, usecols=['uid', 'crisis_id', 'icpsr', 'party', 'date', 'document_type'])
        W = W[W.crisis_id.isin(VN)].merge(pd.read_csv(Path(full) / 'all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'family', 'unit']), on='uid')
        tags = F.TAGS
    W = W[(W.family != 'pres') & (W.icpsr != '')].copy(); W['unit'] = np.where(W.unit != '', W.unit, W.uid)
    W['year'] = pd.to_numeric(W.date.str[:4], errors='coerce')
    W['medium'] = np.where(W.family == 'bill', 'Bills', np.where(W.family == 'report', 'Report views', W.document_type.map(F.MED).fillna(W.document_type)))
    W.loc[W.document_type.str.startswith('Letter or memorandum written'), 'medium'] = 'FRUS letters'
    W['side'] = np.where(W.medium.isin(PRIV), 'private', 'public')
    have = {}
    for m in plot4.MODELS:
        L = {}
        for fam, tag in tags.items():
            d = F.labels(Path(res) / f'{tag}_{m}_tri.jsonl'); L.update({(fam, k): v for k, v in d.items()})
            if d: have.setdefault(m, set()).add(fam)
        W[m] = [L.get((f, u), '') for f, u in zip(W.family, W.unit)]
    return W, have


def main(res, full, cry, out):
    war_dir = os.environ.get('WAR_DIR')
    W, have = load(res, full, war_dir)
    C = pd.read_csv(cry, dtype={'icpsr': str}, keep_default_na=False)
    if 'war' in C: C = C[C.war.str.lower().str.startswith('vietnam')]
    if 'src' in C: C = C[C.src.isin(['CR', 'CR_war'])]
    MODELS = [m for m in plot4.MODELS if have.get(m)] if war_dir else plot4.MODELS
    C = C[C.icpsr != '']; C['year'] = pd.to_numeric(C.year, errors='coerce'); C['s'] = C.s.astype(float); C['n'] = C.n.astype(float)
    YRS = list(range(1954, 1976)) if war_dir else list(range(1964, 1976))
    rows, tot = [], []
    for m in MODELS:
        X = W[W.family.isin(have.get(m, set()))].assign(v=lambda d: d[m].map(F.NUM)).dropna(subset=['v'])
        nw = X.groupby(['year', 'icpsr', 'side']).v.agg(s='sum', n='size').reset_index()
        cr = C[C.model == m].groupby(['year', 'icpsr'])[['s', 'n']].sum().reset_index().assign(side='public')
        A = pd.concat([nw, cr]).groupby(['year', 'icpsr', 'side'])[['s', 'n']].sum().reset_index()
        A = A[A.year.isin(YRS)]; A['iss'] = A.s / A.n
        for (y, sd), g in A.groupby(['year', 'side']):
            rows.append(dict(series='new' if sd == 'private' else 'CR', model=m, key=int(y), css=g.iss.mean() - .5, n=len(g)))
        # same lawmaker, same year, both sides
        b = A.pivot_table(index=['year', 'icpsr'], columns='side', values='iss').dropna()
        tot.append(dict(model=m, lawmaker_years_both=len(b), private_mean=b.private.mean() - .5, public_mean=b.public.mean() - .5,
                        diff_public_minus_private=(b.public - b.private).mean(), same_direction=(((b.private - .5) * (b.public - .5)) > 0).mean(),
                        private_lawmaker_years=int((A.side == 'private').sum()), public_lawmaker_years=int((A.side == 'public').sum())))
    D = pd.DataFrame(rows); D.to_csv(str(out).replace('.pdf', '.csv'), index=False)
    T = pd.DataFrame(tot); T.to_csv(str(out).replace('.pdf', '_paired.csv'), index=False)
    print(T.round(3).to_string())
    print(D.pivot_table(index='key', columns=['series', 'model'], values='css').round(2).to_string())
    ev = [(1954.3, 'Dien Bien Phu', 0, 'left'), (1964.6, 'Tonkin', 0, 'left'), (1968.1, 'Tet', 1, 'left'), (1970.35, 'Cambodia', 0, 'left'),
          (1973.1, 'Paris accords', 1, 'left'), (1975.3, 'Saigon falls', 0, 'right')]
    ev = [e for e in ev if YRS[0] - 0.5 <= e[0] <= YRS[-1] + 0.5]
    priv_m = 'Luna and Gemini' if not have.get('grok') or 'third' not in have.get('grok', set()) else 'all coders'
    sub = ('CSS = mean lawmaker ISS − 0.5 (support 1, mixed .5, oppose 0); each lawmaker-year pools all of that lawmaker\'s relevant statements on each side.\n'
           'Private = executive sessions, unpublished hearing transcripts, White House tapes, FRUS accounts and letters. '
           'Public = Congressional Record speeches + published hearings, CQ, bills, report views.\n'
           + ('Whole war: new media from the war files (statements in a Vietnam context, 1954–75); Record = CSUMF\'s continuous Vietnam War file.\n' if war_dir else
              'The 13 CSUMF Vietnam crisis windows (1964–75); Record = the same crises in CSUMF CR_crises_wide. No window covers 1966.\n') +
           ('Luna and Gemini only: Grok has not started on the war files yet, so the ensemble waits too. ' if war_dir else
              'Grok and the ensemble lack the ~2% of answers still stuck at xAI; ensemble = CSUMF rule, no Opus tiebreak yet. ') +
           'Years with fewer than 5 lawmakers on a side not plotted.')
    lab = [str(y) if (len(YRS) <= 12 or y % 2 == 0) else '' for y in YRS]
    plot4.draw(D, YRS, YRS, lab, 'The Vietnam War by year: private vs public congressional sentiment' + (' (whole war, 1954–75)' if war_dir else ' (crisis windows)'),
               sub, out, MIN=5, events=ev, ylim=(-0.5, 0.62), yticks=(-0.4, -0.2, 0, 0.2, 0.4), new_label='Private (closed sessions, FRUS, tapes)',
               cr_label='Public (Record, published hearings, CQ, bills) (dashed, hollow)', countlabel='lawmakers\nwith a position', models=MODELS)


if __name__ == '__main__':
    main(*sys.argv[1:5])
