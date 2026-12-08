"""Vietnam War 1964-75 by year: Congressional Record vs the new sources (Dec 8 2026), four coders.
Record = CSUMF's continuous Vietnam War file (CR_wars_wide), lawmaker-year sums per coder (CR_YEAR_SPEAKER: src,war,year,
icpsr,party,model,s,n). New sources = the new-media war files (WAR_DIR war_csumf.csv + war_sidecar.csv; labels in RESULTS_DIR
as xv<family> tags): hearings, executive sessions, unpublished transcripts, tapes, CQ, FRUS accounts and letters, bills,
report views; presidential statements excluded. Each lawmaker-year pools all of that lawmaker's relevant statements in the
series; CSS = mean lawmaker ISS - 0.5 (support 1, mixed .5, oppose 0). Not restricted to pre-force: a whole-war series.
NEW_EXTRA (optional csv year,model,css,n_lawmakers[,series]): new-source rows computed elsewhere (e.g. Grok / ensemble on the Mac);
with a series column, only series == EXTRA_SERIES (default hearings_all) is used.
HEARINGS=1: new sources = committee hearing transcripts only (published hearings, executive sessions, unpublished transcripts).
Usage: WAR_DIR=... python3 vietnam_cr_vs_new.py RESULTS_DIR CR_YEAR_SPEAKER OUT.pdf"""
import os, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import full_prelim_css as F, plot4
import vietnam_private_public as VP

res, cry, out = sys.argv[1:4]
YRS = list(range(1964, 1976))
W, have = VP.load(res, None, os.environ['WAR_DIR'])
HEAR = os.environ.get('HEARINGS') == '1'
HDOCS = ['Committee hearing remarks (transcript)', 'Committee executive session remarks (transcript)',
         'Committee hearing remarks (unpublished transcript)']
if HEAR: W = W[W.document_type.isin(HDOCS)]
rows = []
for m in plot4.MODELS:
    if not have.get(m): continue
    X = W[W.family.isin(have[m])].assign(v=lambda d: d[m].map(F.NUM)).dropna(subset=['v'])
    A = X.groupby(['year', 'icpsr']).v.agg(s='sum', n='size').reset_index(); A = A[A.year.isin(YRS)]; A['iss'] = A.s / A.n
    for y, g in A.groupby('year'): rows.append(dict(series='new', model=m, key=int(y), css=g.iss.mean() - .5, n=len(g)))
if os.environ.get('NEW_EXTRA'):
    E = pd.read_csv(os.environ['NEW_EXTRA'])
    if 'series' in E.columns: E = E[E.series == os.environ.get('EXTRA_SERIES', 'hearings_all')]
    for r in E.itertuples():
        if r.model in plot4.MODELS and not have.get(r.model) and int(r.year) in YRS:
            rows.append(dict(series='new', model=r.model, key=int(r.year), css=float(r.css), n=int(r.n_lawmakers)))
C = pd.read_csv(cry, dtype={'icpsr': str}, keep_default_na=False)
C = C[C.war.str.lower().str.startswith('vietnam') & (C.src == 'CR') & (C.icpsr != '')]
C['year'] = pd.to_numeric(C.year); C = C[C.year.isin(YRS) & (C.n.astype(float) > 0)]
C = C.groupby(['model', 'year', 'icpsr'])[['s', 'n']].sum().reset_index(); C['iss'] = C.s / C.n
for (m, y), g in C.groupby(['model', 'year']):
    if m in plot4.MODELS: rows.append(dict(series='CR', model=m, key=int(y), css=g.iss.mean() - .5, n=len(g)))
D = pd.DataFrame(rows); D.to_csv(str(out).replace('.pdf', '.csv'), index=False)
print(D.pivot_table(index='key', columns=['series', 'model'], values='css').round(2).to_string())
print(D.pivot_table(index='key', columns=['series', 'model'], values='n').to_string())
newm = sorted(set(D[D.series == 'new'].model), key=plot4.MODELS.index)
ev = [(1964.6, 'Tonkin', 0, 'left'), (1968.1, 'Tet', 1, 'left'), (1970.35, 'Cambodia', 0, 'left'),
      (1973.1, 'Paris accords', 1, 'left'), (1975.3, 'Saigon falls', 0, 'right')]
MIN = int(os.environ.get('MIN', 10 if HEAR else 5))
if HEAR:
    sub = ('CSS = mean lawmaker ISS − 0.5 (support 1, mixed .5, oppose 0); each lawmaker-year pools all of that lawmaker\'s relevant remarks in the series.\n'
           'Record = CSUMF\'s continuous Vietnam War file (floor speeches). Hearings = lawmakers\' own remarks in committee hearing transcripts: published hearings,\n'
           'executive (closed) sessions and unpublished transcripts (war files, Vietnam context). No CQ, FRUS, bills or report views. Whole-war series, not cut at the first use of force.\n'
           + ('Hearings: ' + ' and '.join(m.capitalize() for m in newm) + ' only so far. ' if len(newm) < 4 else 'Grok = answers finished so far. ')
           + 'Ensemble = CSUMF rule (2 of 3 agree), no tiebreak yet. Years with < ' + str(MIN) + ' lawmakers not plotted.')
    title = 'The Vietnam War, 1964–75: committee hearings vs the Congressional Record'
    nl = 'Committee hearings (open and closed)'
else:
    sub = ('CSS = mean lawmaker ISS − 0.5 (support 1, mixed .5, oppose 0); each lawmaker-year pools all of that lawmaker\'s relevant statements in the series.\n'
           'Record = CSUMF\'s continuous Vietnam War file (floor speeches). New sources = hearings, executive sessions, unpublished transcripts, White House tapes,\n'
           'CQ, FRUS accounts and letters, bills, report views (war files, Vietnam context); presidents excluded. Whole-war series, so not cut at the first use of force.\n'
           + ('New sources: ' + ' and '.join(m.capitalize() for m in newm) + ' only so far; ' + ' and '.join(m.capitalize() for m in plot4.MODELS if m not in newm) + ' wait for Grok\'s last war labels. ' if len(newm) < 4 else '')
           + 'Ensemble = CSUMF rule (2 of 3 agree), no tiebreak yet. Years with < ' + str(MIN) + ' lawmakers not plotted.')
    title = 'The Vietnam War, 1964–75: Congressional Record vs the new sources'
    nl = 'New sources (hearings, closed sessions, CQ, FRUS, bills)'
plot4.draw(D, YRS, YRS, [str(y) for y in YRS], title, sub, out, MIN=MIN,
           events=ev, ylim=(-0.5, 0.62), yticks=(-0.4, -0.2, 0, 0.2, 0.4), new_label=nl,
           cr_label='Congressional Record (dashed, hollow)', countlabel='lawmakers\nwith a position', models=plot4.MODELS,
           pending_text=('hearings' if HEAR else 'new sources') + ': Grok labels still arriving', pending_y=-0.42)
