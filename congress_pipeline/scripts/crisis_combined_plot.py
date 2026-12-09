"""All statements combined (Congressional Record + new media) by month for one CSUMF crisis, four coders.
Each lawmaker-month pools the lawmaker's relevant Record statements (CSUMF CR_crises_wide, same model) and new-media
statements (Dec 8 full run): ISS = (sum tri_num over both) / (count over both); CSS = mean ISS over lawmakers - 0.5.
Luna and Gemini use every new-media family they have coded; Grok and the ensemble only the families Grok has finished.
Record-only line kept for reference. Usage: python3 crisis_combined_plot.py KEY RESULTS_DIR FULL_DIR CR_MONTH_SPEAKER_CSV OUTDIR"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import full_prelim_css as F
import crisis_month_plot as M
import plot4


def main(key, res, full, crm, out):
    C0 = M.CFG[key]; MONTHS = C0['months']; MIN = C0.get('min', 5)
    res, full, out = Path(res), Path(full), Path(out); out.mkdir(parents=True, exist_ok=True)
    W = pd.read_csv(full / 'all_csumf.csv', dtype=str, keep_default_na=False, usecols=['uid', 'crisis_id', 'icpsr', 'party', 'date', 'document_type'])
    W = W[W.crisis_id.isin(C0['crises'])].merge(pd.read_csv(full / 'all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'family', 'unit']), on='uid')
    W['unit'] = np.where(W.unit != '', W.unit, W.uid); W['month'] = W.date.str[:7]
    have = {}
    for m in plot4.MODELS:
        L = {}
        for fam, tag in {**F.TAGS, 'pres': 'ap'}.items():
            d = F.labels(res / f'{tag}_{m}_tri.jsonl'); L.update({(fam, k): v for k, v in d.items()})
            if d: have.setdefault(m, set()).add(fam)
        W[m] = [L.get((f, u), '') for f, u in zip(W.family, W.unit)]
    C = pd.read_csv(crm, dtype={'icpsr': str, 'crisis_id': str}, keep_default_na=False)
    C = C[(C.icpsr != '') & C.crisis_id.isin(C0.get('cr', C0['crises']))]
    law, pres = W[(W.family != 'pres') & (W.icpsr != '')], W[W.family == 'pres']
    rows, tot = [], []
    for m in plot4.MODELS + ['human']:
        cr = C[C.model == m].groupby(['month', 'icpsr']).agg(s=('s', 'sum'), n=('n', 'sum'), party=('party', 'first')).reset_index()
        cr['src'] = 'CR'
        mm = 'ensemble' if m == 'human' else m
        if m == 'human':
            c = cr.assign(iss=cr.s / cr.n).groupby('month').iss.agg(['mean', 'size'])
            for k, r in c.iterrows(): rows.append(dict(series='human', model=mm, key=k, css=r['mean'] - .5, n=int(r['size'])))
            continue
        x = law[law.family.isin(have.get(m, set()) - {'pres'})].assign(v=lambda d: d[m].map(F.NUM)).dropna(subset=['v'])
        nw = x.groupby(['month', 'icpsr']).agg(s=('v', 'sum'), n=('v', 'size'), party=('party', 'first')).reset_index(); nw['src'] = 'new'
        A = pd.concat([cr, nw]).groupby(['month', 'icpsr']).agg(s=('s', 'sum'), n=('n', 'sum'), party=('party', 'first'),
                                                               srcs=('src', lambda z: '+'.join(sorted(set(z))))).reset_index()
        A = A[A.month.isin(MONTHS)]
        for k, g in A.groupby('month'):
            rows.append(dict(series='new', model=m, key=k, css=(g.s / g.n).mean() - .5, n=len(g)))
        c = cr[cr.month.isin(MONTHS)].assign(iss=lambda d: d.s / d.n).groupby('month').iss.agg(['mean', 'size'])
        for k, r in c.iterrows(): rows.append(dict(series='CR', model=m, key=k, css=r['mean'] - .5, n=int(r['size'])))
        if 'pres' in have.get(m, ()):
            p = pres.assign(v=pres[m].map(F.NUM)).dropna(subset=['v']).groupby('month').v.agg(['mean', 'size'])
            for k, r in p.iterrows(): rows.append(dict(series='president', model=m, key=k, css=r['mean'] - .5, n=int(r['size'])))
        # whole crisis, per lawmaker
        L_ = A.groupby('icpsr').agg(s=('s', 'sum'), n=('n', 'sum'), party=('party', lambda z: next((p for p in z if p), '')),
                                   srcs=('srcs', lambda z: '+'.join(sorted(set('+'.join(z).split('+')))))).reset_index()
        L_['iss'] = L_.s / L_.n
        Lc = cr[cr.month.isin(MONTHS)].groupby('icpsr')[['s', 'n']].sum(); Ln = nw[nw.month.isin(MONTHS)].groupby('icpsr')[['s', 'n']].sum()
        t = dict(model=m, combined_css=L_.iss.mean() - .5, lawmakers=len(L_), statements=int(L_.n.sum()),
                 record_only_css=(Lc.s / Lc.n).mean() - .5, record_lawmakers=len(Lc), new_only_css=(Ln.s / Ln.n).mean() - .5 if len(Ln) else np.nan,
                 new_lawmakers=len(Ln), in_both=int((L_.srcs == 'CR+new').sum()), only_new=int((L_.srcs == 'new').sum()))
        for p_ in ('D', 'R'):
            g = L_[L_.party == p_]; t[f'{p_}_css'] = g.iss.mean() - .5; t[f'{p_}_n'] = len(g)
        tot.append(t)
        L_.assign(model=m).to_csv(out / f'{key}_combined_lawmakers_{m}.csv', index=False)
    D = pd.DataFrame(rows); D.to_csv(out / f'{key}_css_by_month_combined.csv', index=False)
    T = pd.DataFrame(tot); T.to_csv(out / f'{key}_combined_summary.csv', index=False)
    print(T.round(3).to_string())
    print(D[D.series.isin(['new', 'CR'])].pivot_table(index='key', columns=['series', 'model'], values=['css', 'n']).round(2).to_string())
    def xpos(date):
        t = pd.Timestamp(date); k = MONTHS.index(str(t.to_period('M'))); return k - 0.5 + (t.day - 1) / t.days_in_month
    def xend(date):
        t = pd.Timestamp(date); return xpos(date) if str(t.to_period('M')) in MONTHS else len(MONTHS) - 0.5
    shades = [(max(xpos(a0) if str(pd.Timestamp(a0).to_period('M')) in MONTHS else -0.5, -0.5), xend(a1), tx) for a0, a1, tx in C0.get('recess', [])]
    events = [(xpos(d), tx, lvl, ha) for d, tx, lvl, ha in C0['events']]
    lab, prev = [], None
    for s in MONTHS:
        p_ = pd.Period(s); lab.append(p_.strftime('%b\n%Y') if p_.year != prev else p_.strftime('%b')); prev = p_.year
    media = sorted({M.medium(d) for d in law.document_type})
    sub = (f'CSS = mean lawmaker ISS − 0.5, {C0["window"]}. Each lawmaker-month pools Record speeches and new-media statements (each statement counts once).\n'
           f'New media in this crisis = {", ".join(media)}. Luna and Gemini use all of them; Grok and the ensemble only the transcripts so far (FRUS third-person and bills wait for Grok\'s last batches).\n'
           'Ensemble = CSUMF rule (2 of 3 models agree, else irrelevant), Opus split tiebreak not yet applied; on the Record side it is CSUMF\'s own ensemble column.\n'
           f'Faint dashed line = Record only, for reference (the Record file for this crisis ends {C.month.max()}). Months with fewer than {MIN} lawmakers not plotted. Strips: lawmakers with a position each month (filled = all statements, hollow = Record only).')
    plot4.draw(D, MONTHS, list(range(len(MONTHS))), lab, f'Congressional sentiment on {C0["title"]} by month, all statements combined (Record + new media)',
               sub, out / f'{key}_css_by_month_combined.pdf', MIN=MIN, events=events, shades=shades, new_label='All statements, Record + new media', ref_record=True)


if __name__ == '__main__':
    main(*sys.argv[1:6])
