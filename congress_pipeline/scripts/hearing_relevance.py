"""Score how relevant each linked hearing is to its crisis (transparent heuristic, no model).

For every (crisno, hearing_id) link from the keyword search:
  topic regex   = the crisis place/actor from the search query (+ demonyms), e.g. Cuba|Cuban
  n_topic       = mentions of the topic in the hearing text
  density       = n_topic per 100k characters
  n_cooc        = topic mentions with a force term within +-400 characters
  title_hit     = topic in the title or ProQuest summary
  committee_hit = Foreign Relations/Affairs, International Relations, Armed Services, Intelligence, Defense
  days_out      = days between the hearing date and the window [crisis start - 90d, crisis end + 180d]
Classes: core / related / peripheral (see classify()).

Usage: python3 scripts/hearing_relevance.py DATA_DIR OUT_CSV
  DATA_DIR holds hearing_crisis_links.csv, hearing_meta*.json, hearing_text_part0*.jsonl.gz
"""
import sys, re, json, gzip, glob, os
from multiprocessing import Pool
import pandas as pd

DATA, OUT = sys.argv[1], sys.argv[2]
CRISES = '/mnt/project-files/csumf/CSUMF_Crises_v2.csv'

GENERIC = {'troops', 'bombing', 'war', 'nuclear', 'missile', 'attacks', 'strikes', 'aid', 'invasion', 'offensive', 'increase',
           'resolution', 'powers', 'security', 'guarantee', 'tests', 'mining', 'hijacking', 'arms', 'airlift', 'reflagging',
           'tanker', 'inspectors', 'no-fly', 'assassination', 'bush', 'drone', 'attack', 'chemical', 'weapons', 'jets',
           'communists', 'kurds', 'boat', 'terrorist', 'armistice', 'dmz', 'increase', 'nato', 'fleet', 'bombings'}
PHRASES = ['Dominican Republic', 'North Korea', 'South China Sea', 'East China Sea', 'Persian Gulf', 'El Salvador', 'Costa Rica',
           'Viet Nam', 'East Timor', 'East German', 'Middle East', 'Panama Canal', 'Seventh Fleet', 'Baghdad Pact', 'Soviet brigade',
           'bombing North Vietnam', 'drug boat', 'embassy bombings', 'hostages Iran']
DEMONYM = {'Lebanon': 'Lebanese', 'Vietnam': 'Vietnamese|Viet ?Nam|Vietcong|Viet Cong', 'Viet Nam': 'Vietnam|Vietnamese|Viet Cong|Vietcong',
           'Korea': 'Korean', 'North Korea': 'North Korean|Korea', 'Israel': 'Israeli', 'Iraq': 'Iraqi', 'Syria': 'Syrian', 'Libya': 'Libyan',
           'Panama': 'Panamanian', 'Somalia': 'Somali', 'Yemen': 'Yemeni', 'Haiti': 'Haitian', 'China': 'Chinese', 'Formosa': 'Taiwan|Formosan',
           'Taiwan': 'Taiwanese|Formosa', 'Quemoy': 'Matsu|Formosa|Taiwan', 'Grenada': 'Grenadian', 'Kosovo': 'Kosovar', 'Bosnia': 'Bosnian',
           'Afghanistan': 'Afghan', 'Cambodia': 'Cambodian', 'Laos': 'Laotian', 'Congo': 'Congolese', 'Hungary': 'Hungarian',
           'Poland': 'Polish', 'Czechoslovakia': 'Czech', 'Turkey': 'Turkish', 'Greece': 'Greek', 'Jordan': 'Jordanian',
           'Ukraine': 'Ukrainian', 'Russia': 'Russian', 'Pakistan': 'Pakistani', 'India': 'Indian', 'Sudan': 'Sudanese',
           'Nicaragua': 'Nicaraguan|contras?', 'contras': 'Nicaragua', 'Guatemala': 'Guatemalan', 'Venezuela': 'Venezuelan', 'Maduro': 'Venezuela',
           'Bolivia': 'Bolivian', 'Colombia': 'Colombian', 'Mexico': 'Mexican', 'Indonesia': 'Indonesian', 'Rwanda': 'Rwandan',
           'Angola': 'Angolan', 'Zaire': 'Zairian|Zairean|Shaba', 'Ethiopia': 'Ethiopian', 'Chad': 'Chadian', 'Cyprus': 'Cypriot',
           'Yugoslavia': 'Yugoslav', 'Rumania': 'Romania|Rumanian|Romanian', 'Estonia': 'Estonian|Baltic', 'Georgia': 'Georgian',
           'ISIS': 'ISIL|Islamic State', 'Houthi': 'Houthis|Yemen', 'Saudi': 'Saudi', 'Iran': 'Iranian|Persia', 'hostages Iran': 'Iran|Iranian',
           'Cuba': 'Cuban|Castro', 'Soviet brigade': 'Cuba|Cuban', 'Cienfuegos': 'Cuba|Cuban', 'Mayaguez': 'Cambodia', 'Pueblo': 'North Korea',
           'EC-121': 'North Korea', 'EP-3': 'Hainan|China', 'Suez': 'Egypt|Egyptian', 'Berlin': 'Berlin', 'Gaza': 'Hamas|Palestinian',
           'Palestine': 'Palestinian', 'Oman': 'Omani', 'Malaysia': 'Malaysian|Malaya', 'Tunisia': 'Tunisian', 'Nigeria': 'Nigerian|Biafra',
           'Rhodesia': 'Rhodesian', 'Croatia': 'Croatian', 'Darfur': 'Sudan', 'Sahara': 'Polisario|Morocco', 'Dominican Republic': 'Dominican',
           'Persian Gulf': 'Gulf|Kuwait', 'El Salvador': 'Salvadoran', 'Indochina': 'Indo-China|Vietnam|Viet Nam|Laos|Cambodia',
           'Middle East': 'Mideast|Near East|Israel|Egypt|Arab', 'East German': 'East Germany|Berlin', 'Trieste': 'Yugoslav',
           'bombing North Vietnam': 'North Vietnam|Viet Nam|Vietnam', 'drug boat': 'Venezuela|cartel', 'cartels': 'cartel|Mexico',
           'Mexico': 'Mexican|cartel', 'embassy bombings': 'Kenya|Tanzania|Sudan|Afghanistan|bin Laden', 'Greenland': 'Danish|Denmark',
           'Seventh Fleet': 'Formosa|Taiwan', 'Baghdad Pact': 'Iraq|Middle East', 'Panama Canal': 'Panama', 'Japan': 'Japanese',
           'Germany': 'German', 'Spain': 'Spanish', 'Egypt': 'Egyptian', 'Guinea': 'Guinean', 'Suriname': 'Surinam', 'Darfur ': 'Sudan'}
FORCE = re.compile(r'\b(troops?|military|armed forces|use of force|by force|force of arms|invasion|invad\w*|intervention|'
                   r'blockade|quarantine|bomb\w*|air ?strikes?|marines?|naval|navy|air force|missiles?|combat|hostilities|'
                   r'deploy\w*|war powers|offensive weapons|warships?|aircraft carriers?|casualt\w*|cease-?fire|airlift|'
                   r'declaration of war|act of war|shooting war)\b', re.I)
COMMITTEE = re.compile(r'Foreign Relations|Foreign Affairs|International Relations|Armed Services|Intelligence|Defense|Military|National Security|Foreign Operations', re.I)
DEFTITLE = re.compile(r'Defense|Military|Foreign Operations|Foreign Assistance|Mutual Security|Foreign Aid|Armed Forces|War Department|Navy|Army', re.I)
OFFTOPIC = re.compile(r'Judiciary|Un-American|Internal Security|Agriculture|Finance|Banking|Interstate|Commerce|Immigration|Post Office|Education|Labor|Public Works|Interior|Ways and Means|Merchant Marine|District of Columbia|Veterans|Public Buildings|Pensions|Indian Affairs|Claims|Financial Services', re.I)
# hearings of commissions (US-China Economic and Security Review, Wartime Contracting, Merchant Marine): no committee, no lawmakers
COMMISSION = re.compile(r'^hrg-\d{4}-(esr|cwc|mmc)-')
def parent(c):
    """Full committee of a 'Subcommittee on X. Committee on Y. House' string."""
    segs = [x.strip() for x in str(c).split('.') if x.strip()]
    full = [x for x in segs if re.match(r'(Permanent |Special |Select |Joint )*(Select )?Committee', x)]
    return full[-1] if full else str(c)


ADVERSARY = {'soviet', 'soviets', 'russia', 'russian', 'china', 'chinese', 'communist', 'communists'}


def topic_of(q):
    q = str(q).strip()
    for p in PHRASES:
        if q.startswith(p):
            return p
    toks = [t for t in q.split() if t.lower() not in GENERIC]
    return toks[0] if toks else q.split()[0]


def topic_regex(q):
    t = topic_of(q)
    alts = [re.escape(t).replace(r'\ ', r'\s+')]
    if t in DEMONYM:
        alts.append(DEMONYM[t])
    # a two-place query ("Iran Soviet", "Turkey Syria") also counts the second place
    # audit fix (2026-12-06): a great-power second term ("Afghanistan Soviet", "Taiwan China") is not a crisis mention;
    # Cold War hearings mention the Soviet Union everywhere, which inflated topic counts for these crises
    rest = [x for x in str(q).split()[len(t.split()):] if x.lower() not in GENERIC and x.lower() not in ADVERSARY]
    for r in rest:
        alts.append(re.escape(r))
        if r in DEMONYM: alts.append(DEMONYM[r])
    return t, re.compile(r'\b(?:' + '|'.join(alts) + r')', re.I)


def scan(args):
    path, want = args
    rows = []
    with gzip.open(path, 'rt') as f:
        for line in f:
            rec = json.loads(line)
            hid = rec['id']
            if hid not in want:
                continue
            text = rec.get('text') or ''
            n = len(text)
            for crisno, q in want[hid]:
                t, rx = topic_regex(q)
                pos = [m.start() for m in rx.finditer(text)]
                cooc = 0
                for p in pos:
                    if FORCE.search(text, max(0, p - 400), min(n, p + 400)):
                        cooc += 1
                rows.append(dict(crisno=crisno, hearing_id=hid, query=q, topic=t, chars=n, n_topic=len(pos), n_cooc=cooc))
    return rows


def classify(r):
    """core: a foreign-policy/defense committee, the crisis in the title or summary, force talk around it, near the crisis.
    related: substantial force talk about the crisis (e.g. annual posture or appropriations hearings, exec session volumes).
    peripheral: the crisis is mentioned, but not in a use-of-force context (subversion, refugees, trade, sugar...)."""
    share = r.n_cooc / r.n_topic if r.n_topic else 0
    near = r.days_out <= 365
    if r.committee_hit and not r.offtopic_committee and r.title_hit and share >= 0.15 and r.n_cooc >= 5 and near:
        return 'core'
    if r.committee_hit and not r.offtopic_committee and r.density >= 30 and share >= 0.3 and r.days_out == 0:
        return 'core'
    if r.committee_hit and not r.offtopic_committee and r.n_cooc >= 10 and share >= 0.1:
        return 'related'
    if r.title_hit and share >= 0.3 and r.n_cooc >= 10 and not r.offtopic_committee:
        return 'related'
    return 'peripheral'


if __name__ == '__main__':
    L = pd.read_csv(f'{DATA}/hearing_crisis_links.csv')
    want = {}
    for r in L.itertuples():
        want.setdefault(r.hearing_id, []).append((int(r.crisno), r.query))
    parts = sorted(glob.glob(f'{DATA}/hearing_text_part0*.jsonl.gz'))
    with Pool(min(4, len(parts))) as pool:
        res = pool.map(scan, [(p, want) for p in parts])
    S = pd.DataFrame([x for r in res for x in r]).drop_duplicates(['crisno', 'hearing_id'])
    meta = {}
    for f in glob.glob(f'{DATA}/hearing_meta*.json'):
        meta.update(json.load(open(f)))
    L = L.drop_duplicates(['crisno', 'hearing_id'])
    D = L.merge(S.drop(columns=['query']), on=['crisno', 'hearing_id'], how='left')
    D['summary'] = D.hearing_id.map(lambda h: (meta.get(h) or {}).get('summary', ''))
    D['date'] = pd.to_datetime(D.published, errors='coerce', format='%Y-%m-%d')  # meta 'date' is free text
    C = pd.read_csv(CRISES).drop_duplicates('crisno')[['crisno', 'start_date', 'end_date']]
    D = D.merge(C, on='crisno', how='left')
    s0 = pd.to_datetime(D.start_date, errors='coerce') - pd.Timedelta(days=90)
    s1 = pd.to_datetime(D.end_date, errors='coerce') + pd.Timedelta(days=180)
    D['days_out'] = ((s0 - D.date).dt.days.clip(lower=0) + (D.date - s1).dt.days.clip(lower=0)).fillna(9999).astype(int)
    D['title_hit'] = [bool(topic_regex(q)[1].search(f'{t} {s}')) for q, t, s in zip(D['query'], D.title.fillna(''), D.summary.fillna(''))]
    D['committee_hit'] = D.committee.fillna('').str.contains(COMMITTEE) | (D.committee.fillna('').str.contains('Appropriations') & D.title.fillna('').str.contains(DEFTITLE))
    # audit fix (2026-12-06): an off-topic full committee wins over a subcommittee name ("Subcommittee on National Security,
    # Illicit Finance ... Committee on Financial Services")
    par = D.committee.fillna('').map(parent)
    D['offtopic_committee'] = (D.committee.fillna('').str.contains(OFFTOPIC) & ~D.committee_hit) | (par.str.contains(OFFTOPIC) & ~par.str.contains(COMMITTEE))
    D.loc[D.offtopic_committee, 'committee_hit'] = False
    D['cooc_share'] = (D.n_cooc.fillna(0) / D.n_topic.fillna(0).clip(lower=1)).round(2)
    for c in ('chars', 'n_topic', 'n_cooc'):
        D[c] = D[c].fillna(0).astype(int)
    D['density'] = (D.n_topic / D.chars.clip(lower=1) * 1e5).round(1)
    D['no_text'] = D.chars == 0
    D['relevance'] = D.apply(classify, axis=1)
    D['basis'] = 'text'
    D.loc[D.no_text, 'basis'] = 'title_only (no text extracted)'
    D.loc[D.no_text, 'relevance'] = D.loc[D.no_text].apply(lambda r: 'core' if r.title_hit and r.committee_hit and not r.offtopic_committee and r.days_out <= 365 else 'unscored_no_text', axis=1)
    com = D.hearing_id.str.match(COMMISSION) & D.committee.isna()
    D.loc[com, 'relevance'] = 'not_congressional'; D.loc[com, 'basis'] = 'commission hearing (no lawmakers)'
    cols = ['crisno', 'crisname', 'hearing_id', 'query', 'topic', 'title', 'date', 'committee', 'subtype', 'relevance', 'title_hit',
            'committee_hit', 'offtopic_committee', 'days_out', 'chars', 'n_topic', 'density', 'n_cooc', 'cooc_share', 'basis', 'summary']
    D[cols].sort_values(['crisno', 'relevance', 'n_cooc'], ascending=[True, True, False]).to_csv(OUT, index=False)
    print(D.relevance.value_counts().to_dict())
