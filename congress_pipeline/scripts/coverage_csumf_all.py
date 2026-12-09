"""Coverage of every medium in the CSUMF statement datasets, by year (2026-12-08).

Groups: (1) CSUMF masters CR/Quorum *_crises_wide + *_wars_wide (documents inside crisis/war windows, by document_type;
coverage/coverage_masters_by_year.csv + coverage_masters_wars_by_year.csv); (2) the new CSUMF-layout statement dataset
of the Dec 8 full run (all_csumf.csv: in-window rows, one row per lawmaker x crisis x statement; bills and report views
count every sponsor/cosponsor/signer row; presidential statements included); (3) CSUMF roll-call votes on force
(07_aux/War_votes_USABLE.csv, usable rows).
Usage: python3 coverage_csumf_all.py FULL_DIR WAR_VOTES_CSV OUTDIR  -> coverage_csumf_all_by_year.csv, _summary.csv, .pdf, .png
"""
import math, sys
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

COV = '/mnt/project-files/congress_pipeline/coverage'
MAPN = {'CR: Floor Statement': 'Congressional Record floor speeches', 'CR: Extensions of Remarks': 'Congressional Record extensions of remarks',
        'CR: Tweet': 'Tweets (CR corpus)', 'Quorum: Floor Statement': 'Floor statements', 'Quorum: Press Release': 'Press releases',
        'Quorum: Tweet': 'Tweets', 'Quorum: Facebook Post': 'Facebook posts', 'Quorum: YouTube Video': 'YouTube videos',
        'Quorum: Newsletters to Constituents': 'Newsletters', 'Quorum: Statements in Committee Hearings': 'Hearing statements',
        'Quorum: Verified Transcript for Statements in Committee Hearings': 'Hearing transcripts, verified', 'Quorum: Letter': 'Letters',
        'Quorum: House Dear Colleague Letter': 'Dear Colleague letters', 'Quorum: Instagram Post': 'Instagram posts',
        'Quorum: Manual Committee Transcript': 'Committee transcripts, manual', 'Quorum: Medium Post': 'Medium posts',
        'Quorum: Committee Report': 'Committee reports', 'Quorum: Bluesky Post': 'Bluesky posts'}
NEW = {'Committee hearing remarks (transcript)': 'Committee hearings, published',
       'Committee executive session remarks (transcript)': 'Committee executive sessions',
       'Committee hearing remarks (unpublished transcript)': 'Committee hearings, unpublished transcripts',
       'White House meeting remarks (recording transcript)': 'White House tapes (Kennedy)',
       'CQ Almanac account of a lawmaker (third person)': 'CQ Almanac accounts of lawmakers',
       'Government record of a lawmaker (FRUS, third person)': 'FRUS records of lawmakers',
       'Letter or memorandum sent to a lawmaker (FRUS)': 'FRUS records of lawmakers',
       'Letter or memorandum written by a lawmaker (FRUS)': 'FRUS letters by lawmakers',
       'Presidential public statement': 'Presidential statements (Presidency Project)'}
G1, G2, G3 = 'CSUMF masters: Congressional Record and Quorum', 'New statement dataset (Dec 8 run)', 'Roll-call votes'


def main(full, votes, out):
    rows = []
    m = pd.concat([pd.read_csv(f'{COV}/coverage_masters_by_year.csv'), pd.read_csv(f'{COV}/coverage_masters_wars_by_year.csv')])
    m = m.groupby(['medium', 'year']).n.sum().reset_index()
    for r in m.itertuples():
        src = 'Quorum' if r.medium.startswith('Quorum') else 'CR'
        rows.append(dict(group=G1, medium=MAPN.get(r.medium, r.medium) + ('' if src == 'CR' else ' (Quorum)'), year=int(r.year), n=int(r.n), unit='documents'))
    d = pd.read_csv(f'{full}/all_csumf.csv', dtype=str, keep_default_na=False, usecols=['document_type', 'date'])
    d['medium'] = d.document_type.map(NEW)
    d.loc[d.document_type.str.startswith('Bill or resolution'), 'medium'] = 'Bills and resolutions (sponsors + cosponsors)'
    d.loc[d.document_type.str.startswith('Committee report'), 'medium'] = 'Committee report views (signers)'
    d['year'] = pd.to_numeric(d.date.str[:4], errors='coerce')
    assert d.medium.notna().all(), d[d.medium.isna()].document_type.unique()
    for (md, y), n in d.dropna(subset=['year']).groupby(['medium', 'year']).size().items():
        rows.append(dict(group=G2, medium=md, year=int(y), n=int(n), unit='statements'))
    v = pd.read_csv(votes, dtype=str, keep_default_na=False)
    v = v[v.usable.str.lower() == 'true']
    for y, n in pd.to_numeric(v.year, errors='coerce').dropna().astype(int).value_counts().items():
        rows.append(dict(group=G3, medium='Roll-call votes on force (CSUMF)', year=int(y), n=int(n), unit='roll calls'))
    Y = pd.DataFrame(rows)
    Y.to_csv(f'{out}/coverage_csumf_all_by_year.csv', index=False)
    S = Y.groupby(['group', 'medium', 'unit']).agg(first=('year', 'min'), last=('year', 'max'), years=('year', 'nunique'), total=('n', 'sum')).reset_index()
    S['g'] = S.group.map({G1: 0, G2: 1, G3: 2})
    S = S.sort_values(['g', 'first', 'last'], ascending=[True, True, False])
    S.drop(columns='g').to_csv(f'{out}/coverage_csumf_all_summary.csv', index=False)
    plot(Y, S, f'{out}/coverage_csumf_all.pdf')


def plot(d, s, out):
    BLUE = '#1f5fbf'; TRACK = '#e6e9ef'; GRID = '#d5d9e0'; TXT = '#1a1a1a'; MUTED = '#5f6672'
    X0, X1 = 1870, 2027
    rows = []
    for g in (G1, G2, G3):
        rows.append(('header', g))
        rows += [('row', r) for r in s[s.group == g].itertuples()]
    n = len(rows)
    fig_h = 0.27 * n + 1.9
    fig = plt.figure(figsize=(13, fig_h))
    ax = fig.add_axes([0.27, 0.6 / fig_h, 0.54, 1 - 1.8 / fig_h])
    ax.set_xlim(X0, X1); ax.set_ylim(n, 0)
    for t in range(1880, 2027, 10): ax.axvline(t, color=GRID, lw=0.6, zorder=0)
    ax.set_xticks(range(1880, 2027, 10))
    ax.tick_params(axis='x', labelsize=8, colors=MUTED, length=0, labeltop=True)
    ax.set_yticks([])
    for sp in ax.spines.values(): sp.set_visible(False)
    for i, (kind, r) in enumerate(rows):
        if kind == 'header':
            ax.text(-0.36, i + 0.62, r, transform=ax.get_yaxis_transform(), ha='left', va='center', fontsize=9.5, fontweight='bold', color=TXT)
            continue
        x = d[(d.group == r.group) & (d.medium == r.medium)]
        mx = x.n.max() if len(x) else 1
        ax.add_patch(Rectangle((r.first, i + 0.22), r.last + 1 - r.first, 0.56, color=TRACK, lw=0, zorder=1))
        for y, c in zip(x.year, x.n):
            a = 0.25 + 0.75 * (math.log(c) / math.log(mx)) if mx > 1 else 1
            ax.add_patch(Rectangle((y, i + 0.22), 0.92, 0.56, color=BLUE, alpha=a, lw=0, zorder=2))
        ax.text(-0.01, i + 0.5, r.medium, transform=ax.get_yaxis_transform(), ha='right', va='center', fontsize=8.5, color=TXT)
        ax.text(1.01, i + 0.5, f'{r.first}–{r.last}  ·  {r.total:,} {r.unit}', transform=ax.get_yaxis_transform(), ha='left', va='center', fontsize=7.5, color=MUTED)
    fig.text(0.02, 1 - 0.32 / fig_h, 'Media in the CSUMF statement datasets, by year', fontsize=14, color=TXT, va='top')
    fig.text(0.02, 1 - 0.62 / fig_h, "Shade = items that year on a log scale relative to that medium's busiest year; grey = inside the span, no items that year.\n"
             'Masters count documents inside crisis/war windows (crises + wars files). The new dataset counts in-window lawmaker-statement rows '
             '(bills and report views: one row per sponsor/cosponsor/signer) plus presidential statements.', fontsize=8, color=MUTED, va='top')
    fig.text(0.02, 0.18 / fig_h, 'Sources: CSUMF_WARS_RELEASE 01_masters (CR/Quorum crises + wars wide, by document_type); full-run all_csumf.csv (Dec 8); '
             '07_aux/War_votes_USABLE.csv. Project files congress_pipeline/coverage/.', fontsize=7, color=MUTED)
    fig.savefig(out)
    fig.savefig(out.replace('.pdf', '.png'), dpi=130)
    print(out)


if __name__ == '__main__':
    main(*sys.argv[1:4])
