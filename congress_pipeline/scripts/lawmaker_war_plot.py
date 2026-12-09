"""One lawmaker's position on a war by year: new media (Dec 8 full run, Luna and Gemini; crisis windows only) vs the
Congressional Record's continuous war file (CSUMF CR_wars_wide, same models, plus last summer's human codes).
Score per year = mean tri_num over that year's relevant statements - 0.5 (support 1, mixed .5, oppose 0), so +.5 =
always support, -.5 = always oppose. Years with fewer than MIN relevant statements are not plotted.
CR_CSV: year,sum,size,src,model,icpsr (made on the Mac from CR_wars_wide / CR_crises_wide).
NEW_CSV: uid,year,date,document_type,family,luna,gemini (the lawmaker's new-media units, one row per statement).
Usage: python3 lawmaker_war_plot.py NAME CR_CSV NEW_CSV OUT.pdf [WAR]     WAR = vietnam (default) | iraq (CFG below)"""
import sys
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
NUM = {'support': 1.0, 'mixed': 0.5, 'oppose': 0.0}
COL = {'luna': '#257de0', 'gemini': '#f47230', 'human': '#3d3d3d'}
MIN = 3
CFG = {
    'vietnam': dict(yrs=range(1961, 1976), label='the Vietnam War',
                    events=((1964.6, 'Tonkin'), (1966.1, 'Fulbright hearings'), (1968.1, 'Tet'), (1970.35, 'Cambodia'),
                            (1973.1, 'Paris accords'), (1975.3, 'Saigon falls')),
                    note="Record = CSUMF's continuous Vietnam War file (1954–75);\nnew media = hearings, executive sessions, unpublished "
                         "transcripts, CQ, FRUS in the 13 Vietnam crisis windows only."),
    'vietnam54': dict(yrs=range(1954, 1976), label='the Vietnam War',
                      events=((1954.3, 'Dien Bien Phu'), (1964.6, 'Tonkin'), (1968.1, 'Tet'),
                              (1970.35, 'Cambodia'), (1973.1, 'Paris accords')),
                      note="Record = CSUMF's continuous Vietnam War file (1954–75);\nnew media = hearings, executive sessions, unpublished "
                           "transcripts, CQ, FRUS in the 13 Vietnam crisis windows only."),
    'iraq': dict(yrs=range(2002, 2012), label='the Iraq War',
                 events=((2002.78, 'AUMF vote'), (2007.05, 'Surge'), (2008.9, 'SOFA'), (2010.9, 'Last troops out')),
                 note="Record = CSUMF's continuous Iraq War file (2002–11);\n"
                      "new media = hearings, CQ, bills in the Iraq 2003 and surge crisis windows only; Quorum floor statements (Record copies) left out."),
}
YRS, EVENTS = list(CFG['vietnam']['yrs']), CFG['vietnam']['events']


def main(name, cr, new, out, war='vietnam'):
    """Four coders (Ensemble, Luna, Gemini, Grok) as small multiples. New media for every coder = first-person transcripts
    and letters (the parts Grok has finished), so the four panels rest on the same statements."""
    import os, plot4
    cf = CFG[war]; YRS = list(cf['yrs'])
    C = pd.read_csv(cr, dtype={'year': int, 'icpsr': str}); C = C[C.src == 'CR_war']
    if os.environ.get('ICPSR'): C = C[C.icpsr == os.environ['ICPSR']]
    N = pd.read_csv(new, dtype=str, keep_default_na=False); N['year'] = N.year.astype(int)
    fams = os.environ.get('FAMS', 'first,letter').split(','); N = N[N.family.isin(fams)]
    rows = []
    for m in plot4.MODELS + ['human']:
        ser, mm = ('human', 'ensemble') if m == 'human' else ('CR', m)
        for r in C[C.model == m].itertuples(): rows.append(dict(series=ser, model=mm, key=r.year, css=r.sum / r.size - .5, n=r.size))
        if m in N:
            x = N.assign(v=N[m].map(NUM)).dropna(subset=['v']).groupby('year').v.agg(['mean', 'size'])
            for y, r in x.iterrows(): rows.append(dict(series='new', model=m, key=y, css=r['mean'] - .5, n=int(r['size'])))
    D = pd.DataFrame(rows); D = D[D.key.isin(YRS)]
    D.rename(columns={'key': 'year', 'css': 'score'}).to_csv(out.replace('.pdf', '.csv'), index=False)
    ev = [(x, t, i % 2, 'right' if x > YRS[-1] - 0.5 else 'left') for i, (x, t) in enumerate(cf['events'])]
    rec = cf['note'].split(';')[0]
    win = 'the Iraq 2003 and Iraq surge crisis windows' if war == 'iraq' else 'the 13 Vietnam crisis windows'
    sub = ('Score = mean of the lawmaker\'s relevant statements that year (support 1, mixed .5, oppose 0) − 0.5. ' + rec + '.'
           f'\nNew media = first-person transcripts and letters in {win} only (CQ, FRUS third-person and bills wait for Grok\'s last batches).\n'
           'Ensemble = CSUMF rule (2 of 3 models agree, else irrelevant), Opus split tiebreak not yet applied; on the Record side it is CSUMF\'s own ensemble column. '
           f'Years with fewer than {MIN} relevant statements not plotted. Strips: statements with a position (filled = new media, hollow = Record).')
    plot4.draw(D, YRS, YRS, [str(y) if (len(YRS) <= 12 or y % 2 == 0) else '' for y in YRS], f'{name} on {cf["label"]} by year, four coders: new media vs the Congressional Record',
               sub, out, MIN=MIN, events=ev, ylim=(-0.58, 0.66), yticks=(-0.5, -0.25, 0, 0.25, 0.5),
               yticklabels=['−.5 always\noppose', '−.25', '0', '+.25', '+.5 always\nsupport'], ylabel='position score (support − oppose)',
               countlabel='statements\nwith a position')
    print(D[D.series.isin(['new', 'CR', 'human'])].pivot_table(index='key', columns=['series', 'model'], values='css').round(2).to_string())


if __name__ == '__main__':
    main(*sys.argv[1:6])
