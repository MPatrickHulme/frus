"""Lawmaker CSS by month for one CSUMF crisis (or a group of crises): new media (Dec 8 full run, Luna and Gemini) vs the
Congressional Record (CSUMF CR_crises_wide, same models), plus presidential statements. Generalises gulf_month_plot.py.
CSS per month = mean over lawmakers of their ISS (mean tri_num over that month's relevant statements) - 0.5.
CR_MONTH_SPEAKER_CSV: crisis_id,month,icpsr,s,n,party,model (sum and count of tri_num per lawmaker-month), made on the
Mac from CR_crises_wide.csv (crmonth.py); or a pre-aggregated table model,month,mean_iss,n_lawmakers (cr_war_month.py
summary for the war files; month 'all' = whole war).
Usage: python3 crisis_month_plot.py KEY RESULTS_DIR FULL_DIR CR_MONTH_SPEAKER_CSV OUTDIR      KEY in CFG below"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
sys.path.insert(0, str(Path(__file__).resolve().parent))
import full_prelim_css as F

GAP = 'gap'
def months(a, b): return [str(p) for p in pd.period_range(a, b, freq='M')]

CFG = {
    'gulf': dict(crises=['393'], months=months('1990-05', '1991-04'), title='the Gulf War',
                 window='CSUMF crisis 393 (Aug 2, 1990 – Apr 12, 1991, plus 90 days before)',
                 recess=[('1990-10-28', '1991-01-03', 'Congress adjourned\nOct 28 – Jan 3:\nno Record')],
                 events=[('1990-08-02', 'Iraq invades Kuwait', 0, 'left'), ('1990-11-29', 'UN Res. 678', 0, 'left'),
                         ('1991-01-12', 'Congress authorizes force', 1, 'right'), ('1991-01-17', 'Air war', 0, 'left'),
                         ('1991-02-24', 'Ground war', 1, 'left'), ('1991-02-28', 'Ceasefire', 0, 'left')]),
    'cmc': dict(min=3, crises=['196'], months=months('1962-07', '1962-11'), title='the Cuban Missile Crisis',
                window='CSUMF crisis 196 (Oct 16 – Nov 20, 1962, plus 90 days before)',
                recess=[('1962-10-13', '1962-11-30', 'Congress adjourned\nOct 13:\nno Record')],
                events=[('1962-08-31', 'Keating: Soviet missiles in Cuba', 0, 'left'), ('1962-09-04', 'Kennedy warning', 1, 'left'),
                        ('1962-09-26', 'Congress passes Cuba Resolution', 2, 'left'), ('1962-10-16', 'Missiles found', 0, 'left'),
                        ('1962-10-22', 'Quarantine speech', 1, 'left'), ('1962-10-28', 'Khrushchev backs down', 2, 'left'),
                        ('1962-11-20', 'Quarantine lifted', 0, 'right')]),
    'dbp': dict(min=3, crises=['145'], months=months('1953-12', '1954-07'), title='Dien Bien Phu',
                window='CSUMF crisis 145 (Mar 13 – Jul 21, 1954, plus 90 days before)',
                recess=[('1953-12-01', '1954-01-06', 'Congress\nnot sitting\nuntil Jan 6')],
                events=[('1954-03-13', 'Siege begins', 0, 'left'), ('1954-04-03', 'Leaders meet Dulles', 1, 'left'),
                        ('1954-04-07', 'Domino press conference', 2, 'left'), ('1954-04-26', 'Geneva conference opens', 0, 'left'),
                        ('1954-05-07', 'Dien Bien Phu falls', 1, 'left'), ('1954-07-21', 'Geneva Accords', 0, 'right')]),
    'laos': dict(min=3, crises=['180', '193'], months=months('1960-12', '1961-05') + [GAP] + months('1962-02', '1962-06'),
                 title='Laos, 1961–62',
                 window='CSUMF crises 180 Pathet Lao Offensive (Mar 9 – May 16, 1961) and 193 Nam Tha (May 6 – Jun 12, 1962), each plus 90 days before',
                 recess=[('1960-12-01', '1961-01-03', 'Congress\nnot sitting\nuntil Jan 3')],
                 events=[('1961-03-23', 'Kennedy Laos press conference', 0, 'left'), ('1961-04-17', 'Bay of Pigs', 1, 'left'),
                         ('1961-05-03', 'Ceasefire', 2, 'left'), ('1962-05-06', 'Nam Tha falls', 0, 'left'),
                         ('1962-05-15', 'U.S. troops to Thailand', 1, 'left'), ('1962-06-11', 'Coalition agreement', 2, 'right')]),
    'korea': dict(crises=['132', '133', '140'], cr=['korea'], months=months('1950-04', '1953-08'), title='the Korean War',
                  window='new media: CSUMF crises 132, 133 and 140 (Korean War I–III, each plus 90 days before); the war files (being coded) fill Aug 1951 – Dec 1952.\n'
                         'Record: CSUMF\'s continuous Korean War file (CR_wars_wide, 1950–53)',
                  recess=[('1950-09-23', '1950-11-27', 'Recess\nSep 23 –\nNov 27'), ('1951-10-20', '1952-01-08', 'Adjourned\nOct 20 –\nJan 8'),
                          ('1952-07-07', '1953-01-03', 'Adjourned Jul 7, 1952 –\nJan 3, 1953:\nno Record')],
                  events=[('1950-06-25', 'North invades', 0, 'left'), ('1950-09-15', 'Inchon', 1, 'left'),
                          ('1950-11-25', 'China enters', 2, 'left'), ('1951-04-11', 'MacArthur fired', 0, 'left'),
                          ('1951-07-10', 'Armistice talks', 1, 'left'), ('1952-11-04', 'Eisenhower elected', 0, 'left'),
                          ('1953-07-27', 'Armistice', 1, 'right')]),
}
COL = {'luna': '#257de0', 'gemini': '#f47230', 'pres': '#00b894'}
NAME = {'luna': 'Luna', 'gemini': 'Gemini'}
MIN = 5   # default; small crises override with 'min' in CFG
SHORT = {'Committee hearing remarks (transcript)': 'hearings', 'Committee hearing remarks (unpublished transcript)': 'unpublished hearings',
         'Committee executive session remarks (transcript)': 'executive sessions', 'White House meeting remarks (recording transcript)': 'White House tapes',
         'CQ Almanac account of a lawmaker (third person)': 'CQ', 'Government record of a lawmaker (FRUS, third person)': 'FRUS',
         'Letter or memorandum written by a lawmaker (FRUS)': 'FRUS letters'}


def medium(dt):
    if dt in SHORT: return SHORT[dt]
    if dt.startswith('Bill'): return 'bills'
    if dt.startswith('Committee report'): return 'report views'
    if dt.startswith('White House'): return 'White House tapes'
    if 'FRUS' in dt: return 'FRUS'
    return dt.split(' (')[0]


def main(key, res, full, crm, out):
    C0 = CFG[key]; MONTHS = C0['months']
    res, full, out = Path(res), Path(full), Path(out); out.mkdir(parents=True, exist_ok=True)
    W = pd.read_csv(full / 'all_csumf.csv', dtype=str, keep_default_na=False, usecols=['uid', 'crisis_id', 'icpsr', 'date', 'document_type'])
    W = W[W.crisis_id.isin(C0['crises'])].merge(pd.read_csv(full / 'all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'family', 'unit']), on='uid')
    W['unit'] = np.where(W.unit != '', W.unit, W.uid); W['month'] = W.date.str[:7]
    for m in NAME:
        L = {}
        for fam, tag in {**F.TAGS, 'pres': 'ap'}.items(): L.update({(fam, k): v for k, v in F.labels(res / f'{tag}_{m}_tri.jsonl').items()})
        W[m] = [L.get((f, u), '') for f, u in zip(W.family, W.unit)]
    C = pd.read_csv(crm, dtype={'icpsr': str, 'crisis_id': str}, keep_default_na=False)
    AGG = 'mean_iss' in C.columns   # pre-aggregated Record table: model,month,mean_iss,n_lawmakers (month 'all' = whole period)
    if not AGG: C = C[(C.icpsr != '') & C.crisis_id.isin(C0.get('cr', C0['crises']))]
    rows = []
    law, pres = W[(W.family != 'pres') & (W.icpsr != '')], W[W.family == 'pres']
    media = sorted({medium(d) for d in law.document_type}, key=lambda s: ['hearings', 'unpublished hearings', 'executive sessions',
                   'White House tapes', 'CQ', 'FRUS', 'FRUS letters', 'bills', 'report views'].index(s) if s in SHORT.values() or s in ('bills', 'report views') else 99)
    for m in NAME:
        x = law.assign(v=law[m].map(F.NUM)).dropna(subset=['v'])
        if not AGG: cr = C[C.model == m].groupby(['month', 'icpsr'])[['s', 'n']].sum().reset_index()
        s = x.groupby(['month', 'icpsr']).v.mean().groupby('month').agg(['mean', 'size'])
        for k, r in s.iterrows(): rows.append(dict(series='new', model=m, month=k, css=r['mean'] - .5, n=int(r['size'])))
        if AGG:
            for r in C[C.model == m].itertuples(): rows.append(dict(series='CR', model=m, month=r.month, css=float(r.mean_iss) - .5, n=int(r.n_lawmakers)))
        else:
            c = cr.assign(iss=lambda d: d.s / d.n).groupby('month').iss.agg(['mean', 'size'])
            for k, r in c.iterrows(): rows.append(dict(series='CR', model=m, month=k, css=r['mean'] - .5, n=int(r['size'])))
        p = pres.assign(v=pres[m].map(F.NUM)).dropna(subset=['v']).groupby('month').v.agg(['mean', 'size'])
        for k, r in p.iterrows(): rows.append(dict(series='president', model=m, month=k, css=r['mean'] - .5, n=int(r['size'])))
        for ser, d in (('new', x.groupby('icpsr').v.mean()),) + ((('CR', cr.groupby('icpsr')[['s', 'n']].sum().pipe(lambda g: g.s / g.n)),) if not AGG else ()):
            rows.append(dict(series=ser, model=m, month='all', css=d.mean() - .5, n=len(d)))
        for md, g in x.assign(md=x.document_type.map(medium)).groupby('md'):
            d = g.groupby('icpsr').v.mean(); rows.append(dict(series=f'new:{md}', model=m, month='all', css=d.mean() - .5, n=len(d)))
    D = pd.DataFrame(rows); D = D[D.month.isin(MONTHS + ['all'])]
    D.to_csv(out / f'{key}_css_by_month.csv', index=False)
    plot(key, C0, media, D[D.month != 'all'], out / f'{key}_css_by_month.pdf')
    print(D[D.month != 'all'].pivot_table(index='month', columns=['series', 'model'], values=['css', 'n']).round(2).to_string())
    print(D[D.month == 'all'].round(2).to_string())


def plot(key, C0, media, D, path):
    from matplotlib.lines import Line2D
    MONTHS = C0['months']; MIN = C0.get('min', 5)
    def xpos(date):   # month k is centred on k; a date falls inside [k-.5, k+.5)
        t = pd.Timestamp(date); k = MONTHS.index(str(t.to_period('M')))
        return k - 0.5 + (t.day - 1) / t.days_in_month
    def xend(date):    # recess end can fall after the last month: clamp
        t = pd.Timestamp(date); p = str(t.to_period('M'))
        return xpos(date) if p in MONTHS else len(MONTHS) - 0.5
    fig = plt.figure(figsize=(11, 7.6))
    ax = fig.add_axes([0.08, 0.31, 0.88, 0.48]); bx = fig.add_axes([0.08, 0.07, 0.88, 0.15], sharex=ax)
    for a in (ax, bx):
        for sp in ('top', 'right'): a.spines[sp].set_visible(False)
        a.spines['left'].set_color('#bbbbbb'); a.spines['bottom'].set_color('#bbbbbb')
        a.tick_params(colors='#666666', labelsize=9); a.grid(axis='y', color='#eeeeee', lw=0.8); a.set_axisbelow(True)
    ax.axhline(0, color='#999999', lw=0.9)
    X = range(len(MONTHS))
    def full(d):   # NaN for missing months (and the gap), so lines break where there is no data
        return d.set_index('month').reindex(MONTHS).reset_index(drop=True)
    for m in NAME:
        for ser, ls, fill in (('new', '-', True), ('CR', '--', False)):
            d = D[(D.series == ser) & (D.model == m)].copy(); d.loc[d.n < MIN, 'css'] = np.nan
            d = full(d)
            ax.plot(X, d.css, ls=ls, lw=2, color=COL[m], marker='o', ms=7 if fill else 6,
                    mfc=COL[m] if fill else 'white', mec=COL[m], mew=1.6, zorder=3)
    p = D[(D.series == 'president') & (D.model == 'luna')].copy(); p.loc[p.n < MIN, 'css'] = np.nan; p = full(p)
    ax.plot(X, p.css, ls=':', lw=1.6, color=COL['pres'], marker='s', ms=5, zorder=2)
    for a0, a1, t in C0.get('recess', []):
        x0, x1 = max(xpos(a0) if str(pd.Timestamp(a0).to_period('M')) in MONTHS else -0.5, -0.5), xend(a1)
        ax.axvspan(x0, x1, color='#f3f3f3', lw=0, zorder=0)
        ax.text((x0 + x1) / 2, -0.33, t, fontsize=7.5, color='#888888', ha='center', va='center')
    if GAP in MONTHS:
        g = MONTHS.index(GAP); ax.axvspan(g - 0.5, g + 0.5, color='#fafafa', lw=0, zorder=0)
        ax.text(g, -0.33, 'no crisis\nwindow', fontsize=7.5, color='#888888', ha='center', va='center')
    for dte, t, lvl, ha in C0['events']:
        x = xpos(dte); ax.axvline(x, color='#dddddd', lw=0.8, zorder=0)
        ax.text(x + (0.04 if ha == 'left' else -0.04), 0.66 - 0.065 * lvl, t, fontsize=7.5, color='#666666', ha=ha, va='center')
    ax.set_ylim(-0.42, 0.7); ax.set_yticks([-0.4, -0.2, 0, 0.2, 0.4, 0.6])
    ax.set_ylabel('CSS (support − oppose; 0 = balanced)', fontsize=9, color='#666666')
    ax.set_xlim(-0.6, len(MONTHS) - 0.4); plt.setp(ax.get_xticklabels(), visible=False)
    hs = [Line2D([], [], color=COL['luna'], lw=2, marker='o', ms=7, label='Luna, new media'),
          Line2D([], [], color=COL['luna'], lw=2, ls='--', marker='o', ms=6, mfc='white', mec=COL['luna'], mew=1.6, label='Luna, Congressional Record'),
          Line2D([], [], color=COL['gemini'], lw=2, marker='o', ms=7, label='Gemini, new media'),
          Line2D([], [], color=COL['gemini'], lw=2, ls='--', marker='o', ms=6, mfc='white', mec=COL['gemini'], mew=1.6, label='Gemini, Congressional Record'),
          Line2D([], [], color=COL['pres'], lw=1.6, ls=':', marker='s', ms=5, label='President’s statements (Luna)')]
    fig.legend(handles=hs, loc='upper left', bbox_to_anchor=(0.075, 0.86), ncol=3, frameon=False, fontsize=8.5, handlelength=3)
    w = 0.2
    for k, (m, ser) in enumerate((('luna', 'new'), ('luna', 'CR'), ('gemini', 'new'), ('gemini', 'CR'))):
        d = full(D[(D.series == ser) & (D.model == m)]).fillna({'n': 0})
        bx.bar(np.array(X) + (k - 1.5) * w, d.n, width=w * 0.9, color=COL[m] if ser == 'new' else 'white', edgecolor=COL[m], lw=1.2)
    bx.set_ylabel('lawmakers\nwith a position', fontsize=8.5, color='#666666'); bx.set_xticks(list(X))
    lab, prev_y = [], None
    for s in MONTHS:
        if s == GAP: lab.append('…'); continue
        p_ = pd.Period(s); lab.append(p_.strftime('%b\n%Y') if p_.year != prev_y else p_.strftime('%b')); prev_y = p_.year
    bx.set_xticklabels(lab)
    fig.text(0.08, 0.975, f'Congressional sentiment on {C0["title"]} by month: new media vs the Congressional Record', fontsize=13, color='#191919', va='top')
    fig.text(0.08, 0.94, f'CSS = mean lawmaker ISS − 0.5, {C0["window"]}.\nNew media = {", ".join(media)}.\n'
             f'Same model on both sides; Grok and the tiebreak still pending. Months with fewer than {MIN} lawmakers not plotted.\n'
             'Bars: lawmakers with a position each month (filled = new media, hollow = CR; blue Luna, orange Gemini).', fontsize=8, color='#666666', va='top')
    fig.savefig(path); fig.savefig(str(path).replace('.pdf', '.png'), dpi=150)


if __name__ == '__main__':
    main(*sys.argv[1:6])
