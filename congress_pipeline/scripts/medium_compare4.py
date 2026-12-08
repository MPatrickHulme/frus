"""Differences across media, four coders (Dec 8 full run vs CSUMF Record).
(1) Per medium: relevant share, support/oppose mix, crisis-level CSS of the medium vs the same crises' Record CSS
    (CSUMF_CSS_v2, CR rows; Quorum only where no CR), crises with >= 5 lawmakers in the medium.
(2) Same lawmaker, same crisis, two media of the new sources: ISS(medium) - ISS(public hearings).
Grok/ensemble labels exist only for first-person transcripts and letters so far.
Usage: python3 medium_compare4.py RESULTS_DIR FULL_DIR OUTDIR"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import full_prelim_css as F
import plot4


def main(res, full, out):
    res, full, out = Path(res), Path(full), Path(out); out.mkdir(parents=True, exist_ok=True)
    W = pd.read_csv(full / 'all_csumf.csv', dtype=str, keep_default_na=False, usecols=['uid', 'crisis_id', 'icpsr', 'document_type'])
    W = W.merge(pd.read_csv(full / 'all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'family', 'unit']), on='uid')
    W = W[(W.family != 'pres') & (W.icpsr != '')].copy(); W['unit'] = np.where(W.unit != '', W.unit, W.uid)
    W['medium'] = np.where(W.family == 'bill', 'Bills', np.where(W.family == 'report', 'Report views', W.document_type.map(F.MED).fillna(W.document_type)))
    W.loc[W.document_type.str.startswith('Letter or memorandum written'), 'medium'] = 'FRUS letters'
    have = {}
    for m in plot4.MODELS:
        L = {}
        for fam, tag in F.TAGS.items():
            d = F.labels(res / f'{tag}_{m}_tri.jsonl'); L.update({(fam, k): v for k, v in d.items()})
            if d: have.setdefault(m, set()).add(fam)
        W[m] = [L.get((f, u), '') for f, u in zip(W.family, W.unit)]
    C = pd.read_csv('/mnt/project-files/csumf/CSUMF_CSS_v2.csv', dtype={'crisno': str}).sort_values('corpus').drop_duplicates('crisno')
    R, P = [], []
    for m in plot4.MODELS:
        X = W[W.family.isin(have[m])]
        for med, g in X.groupby('medium'):
            v = g[m]; rel = v.isin(F.NUM)
            per = []
            for cid, h in g.groupby('crisis_id'):
                css, n, _ = F.css(h, m)
                cr = C[C.crisno == cid]
                if n >= 5 and len(cr) and pd.notna(cr[f'{m}_tri_css_all'].iloc[0]): per.append((css, cr[f'{m}_tri_css_all'].iloc[0]))
            a = np.array(per) if per else np.empty((0, 2))
            R.append(dict(model=m, medium=med, statements=len(g), relevant_share=rel.mean(), support=(v == 'support').sum() / max(rel.sum(), 1),
                          oppose=(v == 'oppose').sum() / max(rel.sum(), 1), mixed=(v == 'mixed').sum() / max(rel.sum(), 1),
                          crises5=len(a), css_medium=a[:, 0].mean() if len(a) else np.nan, css_record_same_crises=a[:, 1].mean() if len(a) else np.nan,
                          diff=(a[:, 0] - a[:, 1]).mean() if len(a) else np.nan, r=np.corrcoef(a.T)[0, 1] if len(a) > 2 else np.nan))
        # same lawmaker, same crisis: medium vs public hearings
        x = X.assign(v=X[m].map(F.NUM)).dropna(subset=['v'])
        iss = x.groupby(['crisis_id', 'icpsr', 'medium']).v.mean().unstack('medium')
        if 'Hearings' in iss:
            for med in iss.columns:
                if med == 'Hearings': continue
                d = iss[['Hearings', med]].dropna()
                if len(d): P.append(dict(model=m, medium=med, pairs=len(d), iss_medium=d[med].mean(), iss_hearings=d.Hearings.mean(),
                                         diff=(d[med] - d.Hearings).mean(), same_dir=((d[med] - .5) * (d.Hearings - .5) > 0).mean(),
                                         opposite=((d[med] - .5) * (d.Hearings - .5) < 0).mean()))
    R, P = pd.DataFrame(R), pd.DataFrame(P)
    R.to_csv(out / 'medium_vs_record_4coders.csv', index=False); P.to_csv(out / 'medium_vs_hearings_same_lawmaker_4coders.csv', index=False)
    pd.set_option('display.width', 250)
    print(R.round(3).to_string()); print(); print(P.round(3).to_string())


if __name__ == '__main__':
    main(*sys.argv[1:4])
