"""Bills and resolutions for every crisis with a window from 1973 on (collect only; direction NOT coded).

Step `list`  : cache every measure title of Congresses 93..current (congress.gov API v3, csp.bills.list_bills).
Step `build` : for each crisis, keep measures whose title matches the crisis title pattern and whose introduced
               date is inside the window (start-60d .. end+60d); fetch detail + cosponsors (cached); write
               data/bills_scan/bill_crisis_measures.csv   one row per crisis x measure (title, introduced, sponsor,
                                                          n_cosponsors, latest action, policy area)
               data/bills_scan/bill_crisis_people.csv     one row per crisis x measure x sponsor/cosponsor (ICPSR via
                                                          bioguide), direction / stance blank
               data/bills_scan/bill_lawmaker_crisis.csv   crisno x icpsr counts (n_sponsored, n_cosponsored, first/last)
               data/bills_scan/bill_search_log_rows.csv
Pattern: keywords/bill_patterns_all.csv (crisno, pattern; built from the hearing/CQ query terms, hand-edited);
case-insensitive regex on the official title.
"""
import csv, json, re, sys, time
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp import bills, ids
from csp.crises import load_crises

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'bills_scan'
PAT = ROOT / 'keywords' / 'bill_patterns_all.csv'
FIRST, LAST = 93, 119

UNITS = ['North Korea', 'South China Sea', 'East China Sea', 'El Salvador', 'Saudi Arabia', 'East Timor', 'Middle East',
         'Persian Gulf', 'Panama Canal', 'South Africa', 'South Yemen', 'North Vietnam', 'South Vietnam']
GENERIC = {'war', 'troops', 'troop', 'increase', 'bombing', 'bombings', 'hostages', 'embassy', 'cartels', 'drug', 'boat', 'strikes',
           'attack', 'attacks', 'drone', 'nuclear', 'missile', 'tests', 'resolution', 'powers', 'aid', 'inspectors', 'no-fly',
           'chemical', 'weapons', 'security', 'guarantee', 'assassination', 'tanker', 'reflagging', 'jets', 'invasion',
           'terrorist', 'arms', 'brigade', 'soviet', 'dmz', 'hijacking', 'ep'}
# hand overrides of the broad pattern where the query's place words are missing or too generic
BROAD = {'10110': r'\bIran', '10123': r'\bCambodia', '10124': r'\bPersian\s+Gulf|\breflag|\bKuwait', '10130': r'\bIraq',
         '10134': r'\bEP-3|\bChina', '249': r'\bVietnam', '255': r'\bIsrael|\bMiddle\s+East|\bEgypt|\bSyria',
         '258': r'\bVietnam', '309': r'\bIran', '358': r'\bhijack|\bEgypt|\bterroris', '391': r'\bPanama',
         '393': r'\bIraq|\bKuwait|\bPersian\s+Gulf', '427': r'\bembass|\bterroris|\bKenya|\bTanzania|\bSudan|\bAfghan',
         '440': r'\bIraq', '20005': r'\bMexic|\bcartel', '20008': r'\bMexic|\bcartel', '20038': r'\bMexic|\bcartel',
         '20020': r'\bcartel|\bMexic', '20030': r'\bVenezuela|\bnarco|\bboat\s+strike', '20012': r'\bJordan|\bTower\s+22|\bIran',
         '20004': r'\bSyria', '10109': r'\bIran', '10119': r'\bIraq', '10118': r'\bAfghan', '10125': r'\bEl\s+Salvador|\bCuba',
         '412': r'\bIraq|\bKuwait', '419': r'\bIraq|\bKurd', '422': r'\bIraq', '429': r'\bIraq', '406': r'\bIraq',
         '425': r'\bIndia|\bPakistan', '10117': r'\bSyria|\bTurk|\bKurd', '303': r'\bAfghan', '306': r'\bPakistan|\bAfghan',
         '20002': r'\bRussia|\bUkrain', '10128': r'\bIran', '10129': r'\bCuba', '10127': r'\bKosovo|\bSerbia|\bYugoslav',
         '10106': r'\bDarfur|\bSudan', '274': r'\bKorea',
         '458': r'\bRussia|\bRepublic\s+of\s+Georgia|\bSouth\s+Ossetia|\bTbilisi', '369': r'\bcontras?\b|\bNicaragua',
         '383': r'\bcontras?\b|\bNicaragua', '261': r'\bWestern\s+Sahara|\bMorocc|\bSahara', '386': r'\bLibya'}

def _broad(q):
    units, rest = [], q
    for u in UNITS:
        if re.search(u, rest, re.I):
            units.append(r'\b' + r'\s+'.join(u.split())); rest = re.sub(u, ' ', rest, flags=re.I)
    for w in re.findall(r"[A-Za-z][A-Za-z\-']+", rest):
        if w.lower() not in GENERIC and w[0].isupper():
            units.append(r'\b' + w)
    return '|'.join(units)

def make_patterns():
    """broad = any place unit of the crisis query (match_level 'broad'); narrow = every query word present (flag)."""
    if PAT.exists():
        return pd.read_csv(PAT, dtype=str)
    q = json.load(open(ROOT / 'data' / 'hearing_scan' / 'queries.json'))
    rows = []
    for x in q:
        words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9\-']+", x['q'])]
        narrow = ''.join(r'(?=.*\b' + re.escape(w) + ')' for w in words)
        rows.append(dict(crisno=str(x['c']), crisname=x['name'], pattern=BROAD.get(str(x['c'])) or _broad(x['q']) or r'\b' + words[0],
                         narrow=narrow, source_query=x['q']))
    df = pd.DataFrame(rows); df.to_csv(PAT, index=False); return df

def step_list():
    """Parallel listing (congress.gov answers each page in ~35-40 s regardless of size, so pages are fetched
    16 at a time). Writes the same cache files csp.bills.list_bills reads."""
    from concurrent.futures import ThreadPoolExecutor
    from csp import config
    def page(args):
        c, t, off = args
        pc = config.DATA_DIR / "congressgov" / "pages" / f"{c}_{t}_{off}.json"   # page cache so a restart resumes
        if pc.exists():
            d = json.loads(pc.read_text())
        else:
            d = bills._get(f"{bills.API}/bill/{c}/{t}", limit=250, offset=off)
            pc.parent.mkdir(parents=True, exist_ok=True); pc.write_text(json.dumps(d))
        return [{"congress": c, "type": t, "number": b["number"], "title": b.get("title", ""), "introduced": b.get("introducedDate", "")} for b in d.get("bills", [])], d["pagination"]["count"]
    todo = [c for c in range(FIRST, LAST + 1) if not (config.DATA_DIR / "congressgov" / f"bills_{c}.json").exists()]
    with ThreadPoolExecutor(16) as ex:
        firsts = {(c, t): ex.submit(page, (c, t, 0)) for c in todo for t in bills.TYPES}
        rest = {}
        for (c, t), f in firsts.items():
            rows, n = f.result()
            rest[(c, t)] = [rows] + [ex.submit(page, (c, t, off)) for off in range(250, n, 250)]
        for c in todo:
            rows = []
            for t in bills.TYPES:
                parts = rest[(c, t)]
                rows += parts[0]
                for f in parts[1:]:
                    rows += f.result()[0]
            (config.DATA_DIR / "congressgov" / f"bills_{c}.json").write_text(json.dumps(rows))
            print(c, len(rows), flush=True)

def _cands(p, cr):
    """title matches (broad pattern) introduced inside the crisis window, from the cached listing"""
    c0, c1 = max(FIRST, ids.congress_of(cr.win_start)), min(LAST, ids.congress_of(cr.win_end))
    allb = pd.concat([bills.list_bills(c) for c in range(c0, c1 + 1)])
    t = allb[allb.title.str.contains(re.compile(p.pattern, re.I), na=False)]
    intro = pd.to_datetime(t['introduced'], errors='coerce')
    return (c0, c1, len(t)), t[(intro >= cr.win_start) & (intro <= cr.win_end)]

def step_build():
    OUT.mkdir(parents=True, exist_ok=True)
    cs = load_crises().set_index('crisno')
    pats = make_patterns(); pats['crisno'] = pats.crisno.astype(str)
    m = ids.members()
    meas, people, log = [], [], []
    # prefetch details of every title match in parallel (each API call takes ~35 s)
    from concurrent.futures import ThreadPoolExecutor
    need = set()
    for _, p in pats.iterrows():
        if p.crisno not in cs.index or cs.loc[p.crisno].win_end.year < 1973: continue
        need |= {(int(b.congress), b.type, int(b.number)) for b in _cands(p, cs.loc[p.crisno])[1].itertuples()}
    print('detail prefetch', len(need), flush=True)
    with ThreadPoolExecutor(16) as ex:
        def safe(a):
            try: bills._detail(*a)
            except Exception as e: print('detail failed', a, e, flush=True)
        list(ex.map(safe, sorted(need)))
    for _, p in pats.iterrows():
        if p.crisno not in cs.index: continue
        cr = cs.loc[p.crisno]
        if cr.win_end.year < 1973:
            continue
        (c0, c1, n_title), cand = _cands(p, cr)
        nrx = re.compile(p.narrow, re.I) if isinstance(p.narrow, str) and p.narrow else None
        kept = 0
        for _, b in cand.iterrows():
            try: det = bills._detail(int(b.congress), b.type, int(b.number))
            except Exception as e:
                print('skip', b.congress, b.type, b.number, e, flush=True); continue
            bl = det['bill']
            kept += 1
            bid = f"{b.congress}-{b.type}-{b.number}"
            sp = (bl.get('sponsors') or [{}])[0]
            meas.append(dict(crisno=p.crisno, crisname=cr.crisname, bill_id=bid, congress=b.congress, type=b.type, number=b.number,
                             title=b.title, match_level='narrow' if nrx and nrx.search(b.title) else 'broad', introduced=bl.get('introducedDate'), sponsor=sp.get('fullName'), sponsor_bioguide=sp.get('bioguideId'),
                             n_cosponsors=len(det['cosponsors']), policy_area=(bl.get('policyArea') or {}).get('name'),
                             latest_action=(bl.get('latestAction') or {}).get('text'), latest_action_date=(bl.get('latestAction') or {}).get('actionDate'),
                             direction=''))
            ppl = [(s, 'sponsor', bl.get('introducedDate')) for s in bl.get('sponsors', [])]
            ppl += [(s, 'cosponsor', s.get('sponsorshipDate')) for s in det['cosponsors']]
            for s, role, when in ppl:
                mm = m[(m.bioguide_id == s.get('bioguideId')) & (m.congress == b.congress)]
                people.append(dict(crisno=p.crisno, crisname=cr.crisname, bill_id=bid, title=b.title, role=role, date=when,
                                   bioguide_id=s.get('bioguideId'), lawmaker=s.get('fullName'), party=s.get('party'), state=s.get('state'),
                                   icpsr=int(mm.iloc[0].icpsr) if not mm.empty else '', chamber='House' if b.type.startswith('h') else 'Senate',
                                   withdrawn=s.get('sponsorshipWithdrawnDate', '') if role == 'cosponsor' else '', direction='', stance=''))
        log.append(dict(date_utc=time.strftime('%Y-%m-%d'), family='bill', database='congress.gov API v3', crisno=p.crisno, query=p.pattern,
                        filters=f'all measure types; Congresses {c0}-{c1}; title regex; introduced {cr.win_start.date()}..{cr.win_end.date()}',
                        hits=n_title, selected=kept, notes='hits = title matches in those Congresses; selected = introduced inside window'))
        print(p.crisno, len(cand), kept, flush=True)
    pd.DataFrame(meas).to_csv(OUT / 'bill_crisis_measures.csv', index=False)
    pe = pd.DataFrame(people); pe.to_csv(OUT / 'bill_crisis_people.csv', index=False)
    pd.DataFrame(log).to_csv(OUT / 'bill_search_log_rows.csv', index=False)
    x = pe[pe.icpsr != '']
    g = x.groupby(['crisno', 'icpsr']).agg(crisname=('crisname', 'first'), lawmaker=('lawmaker', 'first'), party=('party', 'first'),
        state=('state', 'first'), chamber=('chamber', 'first'), n_measures=('bill_id', 'nunique'),
        n_sponsored=('role', lambda r: (r == 'sponsor').sum()), n_cosponsored=('role', lambda r: (r == 'cosponsor').sum()),
        first_date=('date', 'min'), last_date=('date', 'max')).reset_index()
    g['stance'] = ''
    g.to_csv(OUT / 'bill_lawmaker_crisis.csv', index=False)
    print('measures', len(meas), 'people rows', len(pe), 'lawmaker-crisis', len(g))

if __name__ == '__main__':
    {'list': step_list, 'build': step_build, 'patterns': make_patterns}[sys.argv[1]]()
