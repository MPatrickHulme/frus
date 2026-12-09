# %% [markdown]
# # CSUMF newspapers in TDM Studio: lawmaker statements per crisis (collect only, no stance)
# Run inside the TDM Studio Workbench (Jupyter). Full text never leaves the Workbench; the output CSV holds
# metadata + the sentence(s) quoting/paraphrasing a member of Congress (short excerpts) + ICPSR.
# Inputs uploaded to the Workbench home folder: members_for_tdm.csv, crisis_windows.csv (crisno, crisname, win_start, win_end, term)
# Datasets: built in the TDM dataset builder from tdm_dataset_specs.csv (one dataset per row; name = dataset column).

# %%
import os, re, glob, csv, html
import xml.etree.ElementTree as ET
import pandas as pd

DATA_ROOT = os.path.expanduser('~/data')          # TDM puts each dataset in ~/data/<dataset name>/ as XML files
OUT = os.path.expanduser('~/output'); os.makedirs(OUT, exist_ok=True)
members = pd.read_csv('members_for_tdm.csv')
crises = pd.read_csv('crisis_windows.csv', dtype=str)
crises['s'] = pd.to_datetime(crises.win_start); crises['e'] = pd.to_datetime(crises.win_end)
crises['rx'] = crises.term.map(lambda t: re.compile(r'\b(' + '|'.join(re.escape(x.strip()) for x in re.split(r'\s+OR\s+', t.strip('()'))) + r')', re.I))

def congress_of(d):  # Congress sitting on date d (new Congress from Jan 3 of odd years after 1935, Mar 4 before)
    y = d.year; c = (y - 1789) // 2 + 1
    if y % 2 == 1 and (d.month, d.day) < ((1, 3) if y >= 1935 else (3, 4)): c -= 1
    return c

members['surname'] = members.bioname.str.split(',').str[0].str.strip().str.lower()
members['given'] = members.bioname.str.split(',').str[1].fillna('').str.strip().str.lower()
STATE_NAMES = {'Alabama':'AL','Alaska':'AK','Arizona':'AZ','Arkansas':'AR','California':'CA','Colorado':'CO','Connecticut':'CT',
 'Delaware':'DE','Florida':'FL','Georgia':'GA','Hawaii':'HI','Idaho':'ID','Illinois':'IL','Indiana':'IN','Iowa':'IA','Kansas':'KS',
 'Kentucky':'KY','Louisiana':'LA','Maine':'ME','Maryland':'MD','Massachusetts':'MA','Michigan':'MI','Minnesota':'MN','Mississippi':'MS',
 'Missouri':'MO','Montana':'MT','Nebraska':'NE','Nevada':'NV','New Hampshire':'NH','New Jersey':'NJ','New Mexico':'NM','New York':'NY',
 'North Carolina':'NC','North Dakota':'ND','Ohio':'OH','Oklahoma':'OK','Oregon':'OR','Pennsylvania':'PA','Rhode Island':'RI',
 'South Carolina':'SC','South Dakota':'SD','Tennessee':'TN','Texas':'TX','Utah':'UT','Vermont':'VT','Virginia':'VA','Washington':'WA',
 'West Virginia':'WV','Wisconsin':'WI','Wyoming':'WY'}
ABBR = {'Ala':'AL','Ariz':'AZ','Ark':'AR','Calif':'CA','Colo':'CO','Conn':'CT','Del':'DE','Fla':'FL','Ga':'GA','Ill':'IL','Ind':'IN',
 'Kan':'KS','Ky':'KY','La':'LA','Md':'MD','Mass':'MA','Mich':'MI','Minn':'MN','Miss':'MS','Mo':'MO','Mont':'MT','Neb':'NE','Nev':'NV',
 'N.H':'NH','N.J':'NJ','N.M':'NM','N.Y':'NY','N.C':'NC','N.D':'ND','Okla':'OK','Ore':'OR','Pa':'PA','R.I':'RI','S.C':'SC','S.D':'SD',
 'Tenn':'TN','Tex':'TX','Va':'VA','Vt':'VT','Wash':'WA','W.Va':'WV','Wis':'WI','Wyo':'WY'}
ST = {**STATE_NAMES, **ABBR, **{k.replace('.', ''): v for k, v in ABBR.items()}}
ST_RE = '|'.join(sorted(map(re.escape, ST), key=len, reverse=True))
NM = r"((?:[A-Z][a-zA-Z'\-]+|[A-Z]\.)(?:\s+(?:[A-Z]\.|[A-Z][a-zA-Z'\-]+)){0,3})"
PAT = [  # (regex, chamber hint) — named lawmaker mentions in newspaper style
 (re.compile(r"\b(?:Senator|Sen\.)\s+" + NM), 'Senate'),
 (re.compile(r"\b(?:Representative|Rep\.|Congressman|Congresswoman)\s+" + NM), 'House'),
 (re.compile(r"\b(?:Speaker)\s+" + NM), 'House'),
 (re.compile(NM + r",\s*(?:Democrat|Republican|Independent)\s+of\s+(" + ST_RE + r")"), None),
 (re.compile(NM + r"\s*\(\s*([DRI])\s*[-–,]\s*(" + ST_RE + r")\.?\s*\)"), None),
 (re.compile(NM + r",\s*([DRI])\s*[-–]\s*(" + ST_RE + r")\.?"), None),
]
VERB = re.compile(r"\b(said|says|told|argued|urged|called|declared|warned|insisted|contended|charged|proposed|demanded|asked|"
                  r"stated|criticized|praised|supported|opposed|maintained|added|wrote|complained|questioned|suggested|predicted|"
                  r"denounced|endorsed|objected|protested|accused|defended|recommended|advocated|pledged|vowed|agreed|announced|"
                  r"introduced|sponsored|backed|rejected|assailed|attacked|scored|hailed|lashed)\b")
QUOTE = re.compile(r'[“”"]')

def split_sents(t):
    t = re.sub(r'\b(Sen|Rep|Gov|Gen|Mr|Mrs|Ms|Dr|Jr|Sr|St|[A-Z])\.', lambda m: m.group(0).replace('.', '\u2024'), t)
    return [s.strip().replace('\u2024', '.') for s in re.split(r'(?<=[.?!])[”"’]?\s+(?=[“"A-Z])', t) if s.strip()]

def match(name, state, chamber, cg):
    toks = [x for x in re.sub(r"\b(Jr|Sr|II|III)\b\.?", "", name).split() if x]
    if not toks: return None, 'none'
    sur = toks[-1].lower()
    c = members[(members.congress == cg) & (members.surname == sur)]
    if state: c = c[c.state_abbrev == state]
    if chamber and len(c) > 1: c = c[c.chamber == chamber]
    if len(c) > 1 and len(toks) > 1: c = c[c.given.str.contains(r'\b' + re.escape(toks[0].lower().rstrip('.')), regex=True)]
    c = c.drop_duplicates('icpsr')
    return (int(c.icpsr.iloc[0]), 'unique') if len(c) == 1 else (None, 'ambiguous' if len(c) else 'none')

def read_doc(path):
    try: root = ET.parse(path).getroot()
    except ET.ParseError: return None
    get = lambda *tags: next((el.text for tag in tags for el in root.iter(tag) if el.text), '')
    txt = get('FullText', 'HiddenText', 'Text')
    txt = re.sub(r'<[^>]+>', ' ', html.unescape(txt or ''))
    return dict(goid=get('GOID'), title=get('Title'), date=get('NumericDate', 'NumericPubDate', 'AlphaPubDate'),
                pub=get('PublisherName', 'Title', 'PubTitle'), source=get('SourceType'), text=re.sub(r'[ \t]+', ' ', txt))

# %%
rows = []
for ds in sorted(glob.glob(os.path.join(DATA_ROOT, '*'))):
    for f in glob.glob(os.path.join(ds, '**', '*.xml'), recursive=True):
        d = read_doc(f)
        if not d or not d['text']: continue
        dt = pd.to_datetime(d['date'], errors='coerce')
        if pd.isna(dt): continue
        cg = congress_of(dt)
        cands = crises[(crises.s <= dt) & (crises.e >= dt)]
        cands = cands[[bool(r.search(d['title'] + ' ' + d['text'])) for r in cands.rx]]
        if cands.empty: continue
        last = None
        body = re.sub(r'(\w)-\s*\n\s*(\w)', r'\1\2', d['text'])
        for para in re.split(r'\n\s*\n', body):
            para = re.sub(r'\s*\n\s*', ' ', para)
            for s in split_sents(para):
                hits = []
                for rx, ch in PAT:
                    for m in rx.finditer(s):
                        g = m.groups(); name = re.sub(r"[’']s$", '', g[0]); st = ST.get(g[-1]) if len(g) > 1 else None
                        hits.append((name, st, ch))
                if not hits and last and re.match(r'(He|She|“|")', s) and (VERB.search(s) or QUOTE.search(s)):
                    hits = [last]; carry = 1
                else: carry = 0
                if hits and not carry: last = hits[-1]          # most recent named lawmaker, even without a verb
                if not hits or not (VERB.search(s) or QUOTE.search(s)): continue
                for name, st, ch in hits:
                    ic, how = match(name, st, ch, cg)
                    for _, c in cands.iterrows():
                        rows.append(dict(crisno=c.crisno, crisname=c.crisname, dataset=os.path.basename(ds), goid=d['goid'],
                                         date=dt.date(), title=d['title'][:300], lawmaker_text=name, state=st, chamber_hint=ch,
                                         icpsr=ic, match_method=how, carry=carry, has_quote=int(bool(QUOTE.search(s))),
                                         crisis_term_in_sentence=int(bool(c.rx.search(s))), sentence=s[:1500]))
out = pd.DataFrame(rows).drop_duplicates(['crisno', 'goid', 'sentence', 'lawmaker_text'])
out.to_csv(os.path.join(OUT, 'news_statements_crisis.csv'), index=False)
lm = out[out.icpsr.notna()].groupby(['crisno', 'crisname', 'icpsr']).agg(n_statements=('sentence', 'size'), n_articles=('goid', 'nunique'),
        first_date=('date', 'min'), last_date=('date', 'max')).reset_index()
lm.to_csv(os.path.join(OUT, 'news_lawmaker_crisis.csv'), index=False)
print(len(out), 'statement rows;', len(lm), 'lawmaker-crisis pairs;', out.crisno.nunique(), 'crises')
# Export: TDM Studio requires an export request for files in ~/output; keep excerpts short per the license.
