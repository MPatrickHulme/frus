"""Lawmakers' tweets for crises inside the Tweets of Congress coverage (2017-06-21 .. 2023-06, alexlitel/congresstweets,
daily JSON in the GitHub repo; account metadata from congresstweets-automator historical-users-filtered.json).
Collection only, stance NOT coded. Keeps tweets from member accounts (office + campaign) dated inside the crisis window
whose text matches the crisis place pattern (keywords/bill_patterns_all.csv). ICPSR via bioguide + Congress (Voteview).
Output: data/tweets/tweet_crisis_statements.csv, tweet_lawmaker_crisis.csv, tweet_log.csv
"""
import json, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd, requests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp import ids
from csp.crises import load_crises

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / 'data' / 'tweets'; (D / 'days').mkdir(parents=True, exist_ok=True)
RAW = 'https://raw.githubusercontent.com/alexlitel/congresstweets/master/data/{}.json'
START, END = pd.Timestamp('2017-06-21'), pd.Timestamp('2023-07-01')

def day(d):
    f = D / 'days' / f'{d}.json'
    if f.exists(): return f.read_text()
    for a in range(4):
        try:
            r = requests.get(RAW.format(d), timeout=60)
            if r.status_code == 404: f.write_text('[]'); return '[]'
            r.raise_for_status(); f.write_text(r.text); return r.text
        except Exception: time.sleep(5 * (a + 1))
    return '[]'

users = json.load(open(D / 'users.json'))
acct = {}
for u in users:
    if u.get('type') != 'member': continue
    for a in u.get('accounts', []):
        acct[a['id']] = dict(bioguide=u['id'].get('bioguide'), lawmaker=u['name'], party=u.get('party'), state=u.get('state'),
                             chamber=u.get('chamber'), account_type=a.get('account_type'))
cs = load_crises()
pat = pd.read_csv(ROOT / 'keywords' / 'bill_patterns_all.csv', dtype=str).drop_duplicates('crisno').set_index('crisno').pattern.to_dict()
cs = cs[(cs.win_end >= START) & (cs.win_start <= END) & cs.crisno.isin(pat)].drop_duplicates('crisno')
days = sorted({d.strftime('%Y-%m-%d') for _, c in cs.iterrows() for d in pd.date_range(max(c.win_start, START), min(c.win_end, END))})
print('crises', len(cs), 'days', len(days), flush=True)
with ThreadPoolExecutor(12) as ex:
    list(ex.map(day, days))
m = ids.members(); m['bio'] = m.bioguide_id.astype(str)
mk = m.drop_duplicates(['bio', 'congress']).set_index(['bio', 'congress']).icpsr.to_dict()
rows, log = [], []
for _, c in cs.iterrows():
    rx = re.compile(pat[c.crisno], re.I); n_member = 0; kept = 0
    for d in pd.date_range(max(c.win_start, START), min(c.win_end, END)):
        for t in json.loads(day(d.strftime('%Y-%m-%d'))):
            a = acct.get(t.get('user_id'))
            if not a: continue
            n_member += 1
            if not rx.search(t.get('text', '')): continue
            kept += 1
            cg = ids.congress_of(pd.Timestamp(t['time'][:10]))
            rows.append(dict(crisno=c.crisno, crisname=c.crisname, date=t['time'][:10], time=t['time'], **a,
                             icpsr=mk.get((a['bioguide'], cg), ''), screen_name=t.get('screen_name'), tweet_id=t.get('id'),
                             link=t.get('link'), text=t.get('text'), stance=''))
    log.append(dict(date_utc=time.strftime('%Y-%m-%d'), family='tweets', database='Tweets of Congress (alexlitel/congresstweets)',
                    crisno=c.crisno, query=pat[c.crisno], filters=f'member accounts; {max(c.win_start, START).date()}..{min(c.win_end, END).date()}; regex on text',
                    hits=n_member, selected=kept, notes='hits = member tweets in window; selected = pattern matches'))
    print(c.crisno, n_member, kept, flush=True)
df = pd.DataFrame(rows); df.to_csv(D / 'tweet_crisis_statements.csv', index=False)
pd.DataFrame(log).to_csv(D / 'tweet_log.csv', index=False)
x = df[df.icpsr != '']
g = x.groupby(['crisno', 'icpsr']).agg(crisname=('crisname', 'first'), lawmaker=('lawmaker', 'first'), party=('party', 'first'),
    state=('state', 'first'), chamber=('chamber', 'first'), n_tweets=('tweet_id', 'nunique'), first_date=('date', 'min'),
    last_date=('date', 'max')).reset_index()
g['stance'] = ''; g.to_csv(D / 'tweet_lawmaker_crisis.csv', index=False)
print('tweets', len(df), 'crises', df.crisno.nunique() if len(df) else 0, 'lawmaker-crisis', len(g), 'icpsr matched', len(x))
