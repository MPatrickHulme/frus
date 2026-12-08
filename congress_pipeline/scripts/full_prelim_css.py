"""Preliminary per-crisis CSS from the new sources vs the Congressional Record (CSUMF_CSS_v2.csv), per model
(2026-12-08; run while Grok is still pending).

Usage: python3 full_prelim_css.py RESULTS_DIR FULL_DIR OUTDIR [models]     models default luna,gemini
Lawmaker rows only (presidential statements excluded), in-window rows of FULL_DIR/all_csumf.csv; a bill or report-view
label goes to every sponsor/cosponsor/signer row. Speaker ISS = mean tri_num (support 1, mixed .5, oppose 0) over the
speaker's relevant rows in the crisis; CSS = mean ISS - 0.5; n = speakers with a relevant row (CSUMF *_tri_css_all,
*_tri_n_all). Compared with the same model's CR (or Quorum) value for the crisis; per medium too.
Writes OUTDIR/prelim_css_by_crisis.csv, prelim_css_by_medium.csv, prelim_summary.md.
"""
import json, os, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from statements_tiebreak import norm
TAGS = {'first': 'af', 'third': 'at', 'letter': 'al', 'bill': 'ab', 'report': 'ar'}
NUM = {'support': 1.0, 'mixed': 0.5, 'oppose': 0.0}
MED = {'Committee hearing remarks (transcript)': 'Hearings', 'Committee hearing remarks (unpublished transcript)': 'Hearings (unpublished)',
       'Committee executive session remarks (transcript)': 'Executive sessions', 'White House meeting remarks (recording transcript)': 'WH tapes',
       'CQ Almanac account of a lawmaker (third person)': 'CQ Almanac', 'Government record of a lawmaker (FRUS, third person)': 'FRUS',
       'Letter or memorandum sent to a lawmaker (FRUS)': 'FRUS', 'Letter or memorandum written by a lawmaker (FRUS)': 'FRUS'}


def labels(p):
    d = {}
    if p.exists():
        for line in open(p):
            try: o = json.loads(line)
            except ValueError: continue
            c = norm(o.get('classification'))
            if c and not o.get('error'): d[str(o['speech_id'])] = c
    return d


def css(g, col):
    x = g.assign(v=g[col].map(NUM)).dropna(subset=['v'])
    if not len(x): return np.nan, 0, 0
    s = x.groupby('icpsr').v.mean()
    return s.mean() - 0.5, len(s), len(x)


def main(res, full, out, models=('luna', 'gemini')):
    res, full, out = Path(res), Path(full), Path(out); out.mkdir(parents=True, exist_ok=True)
    W = pd.read_csv(full / 'all_csumf.csv', dtype=str, keep_default_na=False,
                    usecols=['uid', 'crisis_id', 'crisis_name', 'icpsr', 'party', 'document_type', 'speaker_id'])
    S = pd.read_csv(full / 'all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'family', 'unit'])
    W = W.merge(S, on='uid', how='left')
    W = W[(W.family != 'pres') & (W.icpsr != '')].copy()
    W['unit'] = np.where(W.unit != '', W.unit, W.uid)
    W['medium'] = np.where(W.family == 'bill', 'Bills', np.where(W.family == 'report', 'Report views', W.document_type.map(MED).fillna(W.document_type)))
    for m in models:
        L = {}
        for fam, tag in TAGS.items(): L.update({(fam, k): v for k, v in labels(res / f'{tag}_{m}_tri.jsonl').items()})
        W[m] = [L.get((f, u), '') for f, u in zip(W.family, W.unit)]
    C = pd.read_csv('/mnt/project-files/csumf/CSUMF_CSS_v2.csv', dtype={'crisno': str})
    C = C.sort_values('corpus').drop_duplicates('crisno', keep='first')   # CR first (Quorum only where no CR row)
    rows = []
    for (cid, cn), g in W.groupby(['crisis_id', 'crisis_name']):
        r = dict(crisis_id=cid, crisis_name=cn, rows=len(g))
        cr = C[C.crisno == cid]
        for m in models:
            v, n, k = css(g, m)
            r.update({f'{m}_css_new': v, f'{m}_n_new': n, f'{m}_rel_rows': k})
            r[f'{m}_css_cr'] = cr[f'{m}_tri_css_all'].iloc[0] if len(cr) else np.nan
            r[f'{m}_n_cr'] = cr[f'{m}_tri_n_all'].iloc[0] if len(cr) else np.nan
        r['cr_corpus'] = cr.corpus.iloc[0] if len(cr) else ''
        rows.append(r)
    D = pd.DataFrame(rows); D.to_csv(out / 'prelim_css_by_crisis.csv', index=False)
    M = []
    for med, g in list(W.groupby('medium')) + [('ALL', W)]:
        for m in models:
            # pooled over crises: crisis-level CSS averaged over crises with >= 5 speakers
            per = [(css(h, m)[0], css(h, m)[1]) for _, h in g.groupby('crisis_id')]
            v = [a for a, n in per if n >= 5]
            M.append(dict(medium=med, model=m, rows=len(g), relevant_rows=int(g[m].isin(NUM).sum()),
                          relevant_share=round(g[m].isin(NUM).mean(), 3), crises_5plus=len(v), mean_crisis_css=np.mean(v) if v else np.nan))
    M = pd.DataFrame(M); M.to_csv(out / 'prelim_css_by_medium.csv', index=False)
    lines = ['# Preliminary CSS, new sources vs Congressional Record (Luna, Gemini; Grok pending)', '']
    for m in models:
        for k in (5, 10, 20):
            x = D[(D[f'{m}_n_new'] >= k) & (D[f'{m}_n_cr'] >= k)].dropna(subset=[f'{m}_css_new', f'{m}_css_cr'])
            if len(x) < 3: continue
            d = x[f'{m}_css_new'] - x[f'{m}_css_cr']
            lines.append(f'{m}, crises with >= {k} speakers in both: {len(x)}; r = {x[f"{m}_css_new"].corr(x[f"{m}_css_cr"]):.2f}; '
                         f'mean new {x[f"{m}_css_new"].mean():.3f} vs CR {x[f"{m}_css_cr"].mean():.3f}; mean diff {d.mean():+.3f}; '
                         f'median |diff| {d.abs().median():.3f}; same sign {int((np.sign(x[f"{m}_css_new"]) == np.sign(x[f"{m}_css_cr"])).sum())}/{len(x)}')
        lines.append('')
    lines += ['## by medium (mean of crisis CSS, crises with >= 5 speakers)', '', M.pivot_table(index='medium', columns='model', values=['mean_crisis_css', 'relevant_share', 'crises_5plus']).round(3).to_string(), '']
    open(out / 'prelim_summary.md', 'w').write('\n'.join(lines))
    print('\n'.join(lines))


if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[0], a[1], a[2], tuple(a[3].split(',')) if len(a) > 3 else ('luna', 'gemini'))
