"""Tweets of Congress (Alex Litel, github.com/alexlitel/congresstweets, MIT): members' tweets for the CSUMF crises and
wars, 2017-06-21 to 2023-07-11 (2026-12-09). Michael: "Can tweets beore 2024 be repalce with tweets of congress" ...
"point is it should be doable" and "Replace Quorum with other sources a much as possible" (Dec 9, 10:51-10:53 UTC).

Selection mirrors cpress_build.py (and the CSUMF Quorum crisis files): a tweet counts for a crisis when it is dated in
the crisis window (90 days before start_date to end_date) and its text matches the crisis terms -- CSUMF_Crises_v2
'Terms' as case-insensitive word-start prefixes when the crisis has them, else our bill pattern. Wars: the war window
and war_topics.STRICT (only Afghanistan overlaps the archive). Dates are the archive's own (US Eastern).
Accounts: members' office and campaign accounts in the archive's account list (historical-users-filtered.json, saved
as users.json by tweets_all.py); committee, caucus and party accounts are dropped. bioguide -> ICPSR by Congress
(Voteview HSall); tweets dated when the member was not serving are dropped (service check), as are delegates.
Text: the archive's text with HTML entities unescaped and links kept, so a quote tweet keeps the tweet it quotes as
context ('comment [link] QT @user quoted text', the archive's form; Quorum inlines it as 'comment Name (@user): quoted'),
as the Quorum rows were coded with it. Terms are matched on the member's own words only (the comment of a quote tweet;
quoted-only matches are logged, not kept), with links removed: the archive expands links, so a term inside a news URL
would select tweets that Quorum's search, which sees only t.co links, would not (logged as url_only_match). Retweets ('RT @user ...': someone else's words) are not candidates unless
CTWEETS_RETWEETS=1; ctweets_resource.py still finds Quorum's retweets in the whole archive.

Writes OUTDIR/ctweets_{crises,wars}_wide.csv.gz (the 102 CSUMF columns, labels empty, corpus 'TweetsOfCongress',
document_type 'Tweet', is_social True), ctweets_{crises,wars}_sidecar.csv.gz (uid, tweet_id, screen_name, user_id,
account_type, time, link, source, kind, quoted, bioguide_id, match_rule, terms) and ctweets_build_log.json.
Usage: python3 scripts/ctweets_build.py CTWEETS_DIR OUTDIR
  CTWEETS_DIR  the archive: daily YYYY-MM-DD.json files (anywhere below it, e.g. data/) and
               historical-users-filtered.json or users.json
  env CSUMF_LOOKUPS, CSUMF_CRISES, CSUMF_COLS_FROM (as cpress_build.py)
"""
import csv, html, json, os, re, sys
from collections import Counter
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cpress_build as CB
import war_topics as W

FIRST_DAY, LAST_DAY = '2017-06-21', '2023-07-11'
SIDE_COLS = ['uid', 'tweet_id', 'screen_name', 'user_id', 'account_type', 'time', 'link', 'source', 'kind', 'quoted',
             'bioguide_id', 'match_rule', 'terms']
RT = re.compile(r'^RT @\w+:?\s*')
QT = re.compile(r'\s+QT @\w+[:\s]')
DAYFILE = re.compile(r'(\d{4}-\d{2}-\d{2})\.json$')
RETWEETS = os.environ.get('CTWEETS_RETWEETS', '0') == '1'
# terms are matched on the tweet's words only: the archive expands links, so a term inside a URL (a news slug) would
# select tweets that Quorum's search, which sees only t.co links, would not
LINK = re.compile(r'https?://\S+|pic\.twitter\.com/\S+|www\.\S+')


def split_tweet(text):
    """-> (kind, own, quoted). kind: retweet | quote | reply | tweet. The archive writes a quote tweet as
    'comment [link to quoted tweet] QT @user quoted text' and a retweet as 'RT @user original text'."""
    t = html.unescape(text or '').strip()
    if RT.match(t): return 'retweet', t, ''
    m = QT.search(t)
    if m: return 'quote', t[:m.start()].strip(), t[m.start():].strip()
    return ('reply' if t.startswith('@') else 'tweet'), t, ''


def day_files(root):
    out = {}
    for p in Path(root).rglob('*.json'):
        m = DAYFILE.search(p.name)
        if m and FIRST_DAY <= m.group(1) <= LAST_DAY: out[m.group(1)] = p
    return dict(sorted(out.items()))


def accounts(root):
    """user_id -> dict(bioguide, name, chamber H/S, account_type, screen_name) for members' accounts."""
    for n in ('historical-users-filtered.json', 'users.json'):
        f = next(iter(Path(root).rglob(n)), None)
        if f: break
    else:
        raise SystemExit(f'no historical-users-filtered.json or users.json under {root}')
    acct = {}
    for u in json.load(open(f)):
        if u.get('type') != 'member': continue
        bg = (u.get('id') or {}).get('bioguide') or ''
        for a in u.get('accounts', []):
            acct[str(a['id'])] = dict(bioguide=bg, name=u.get('name', ''), account_type=a.get('account_type', ''),
                                      chamber={'house': 'H', 'senate': 'S'}.get(str(u.get('chamber', '')).lower(), ''),
                                      screen_name=a.get('screen_name', ''))
    return acct, str(f)


def main(src, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    L = CB.Lookups()
    cols = list(pd.read_csv(CB.COLS_FROM, nrows=0).columns)
    bio = CB.bioguide_map(L)
    acct, users_file = accounts(src)
    cps = {c: v for c, v in CB.crisis_patterns(L).items()}
    cwin = {}
    for c in list(cps):
        k = L.crisis(c)
        a = (pd.Timestamp(k['start_date']) - pd.Timedelta(days=90)).strftime('%Y-%m-%d')
        if k['end_date'] < FIRST_DAY or a > LAST_DAY: cps.pop(c); continue
        cwin[c] = (a, k['end_date'])
    wars = {w: v for w, v in W.WARS.items() if v[2] >= FIRST_DAY and v[1] <= LAST_DAY}
    days = day_files(src)
    log = Counter(); per = Counter(); kinds = Counter()
    rows = {'crises': [], 'wars': []}; side = {'crises': [], 'wars': []}
    seen = set()
    for d, f in days.items():
        log['days'] += 1
        live = [(c, v) for c, v in cps.items() if cwin[c][0] <= d <= cwin[c][1]]
        wlive = [w for w, v in wars.items() if v[1] <= d <= v[2]]
        if not live and not wlive: continue
        try: tweets = json.load(open(f))
        except ValueError: log['bad_day_file'] += 1; continue
        for t in tweets:
            log['tweets'] += 1
            a = acct.get(str(t.get('user_id')))
            if not a: continue
            log['member_tweets'] += 1
            tid = str(t.get('id') or '')
            if not tid or tid in seen: log['duplicate_id'] += 1; continue
            seen.add(tid)
            kind, own, quoted = split_tweet(t.get('text'))
            words, qwords = LINK.sub(' ', own), LINK.sub(' ', quoted)
            hits = [(c, v) for c, v in live if v[2].search(words)]
            whits = [w for w in wlive if W.STRICT[w].search(words)]
            if not hits and not whits:
                if quoted and (any(v[2].search(qwords) for _, v in live) or any(W.STRICT[w].search(qwords) for w in wlive)):
                    log['quoted_only_match'] += 1
                elif any(v[2].search(own) for _, v in live) or any(W.STRICT[w].search(own) for w in wlive):
                    log['url_only_match'] += 1
                continue
            kinds[kind] += 1
            if kind == 'retweet' and not RETWEETS: log['retweet_skipped'] += 1; continue
            td = (t.get('time') or '')[:10] or d
            ic = CB.icpsr_of(bio, a['bioguide'], td)
            if not ic: log['no_icpsr'] += 1; continue
            p, note = L.person(ic, td, a['chamber'])
            if p is None: log['not_serving'] += 1; continue
            if p.pop('_delegate', False): log['delegate'] += 1; continue
            text = html.unescape(t.get('text') or '').strip()
            base = dict(corpus='TweetsOfCongress', date=td, speaker_id=f'icpsr:{ic}', text=text, document_type='Tweet',
                        is_social='True', human_labeled='0', lawmaker=CB.display_name(p['bioname']),
                        **{k: str(v) for k, v in p.items()})
            sd = dict(tweet_id=tid, screen_name=t.get('screen_name', ''), user_id=str(t.get('user_id', '')),
                      account_type=a['account_type'], time=t.get('time', ''), link=t.get('link', ''),
                      source=t.get('source', ''), kind=kind, quoted=quoted, bioguide_id=a['bioguide'])
            for c, (rule, terms, _) in hits:
                fl = L.crisis_fields(c, td)
                if fl is None or fl['crisis_status'] not in ('pre_crisis', 'during_crisis'): continue
                row = {k: '' for k in cols}; row.update(base); row.update({k: str(v) for k, v in fl.items()})
                row.update(uid=f'{c}:ctweet-{tid}', crisis_id=c)
                rows['crises'].append(row); side['crises'].append(dict(sd, uid=row['uid'], match_rule=rule, terms=terms))
                per[f'crisis:{c}'] += 1
            for w in whits:
                fl = W.war_fields(w, td)
                row = {k: '' for k in cols}; row.update(base); row.update({k: str(v) for k, v in fl.items()})
                row.update(uid=f'{w}:ctweet-{tid}')
                rows['wars'].append(row); side['wars'].append(dict(sd, uid=row['uid'], match_rule='war_strict',
                                                                  terms='|'.join(W.STRICT_TERMS[w])))
                per[f'war:{w}'] += 1
    for s in ('crises', 'wars'):
        D = pd.DataFrame(rows[s], columns=cols)
        D.to_csv(out / f'ctweets_{s}_wide.csv.gz', index=False, quoting=csv.QUOTE_MINIMAL, lineterminator='\n')
        pd.DataFrame(side[s], columns=SIDE_COLS).to_csv(out / f'ctweets_{s}_sidecar.csv.gz', index=False)
        log[f'rows_{s}'] = len(D)
        if len(D): log[f'tweets_{s}'] = int(D.uid.str.split(':', n=1).str[1].nunique())
    res = dict(span=[FIRST_DAY, LAST_DAY], users_file=users_file, member_accounts=len(acct), retweets_kept=RETWEETS,
               day_files=len(days), log=dict(log), matched_by_kind=dict(kinds),
               by_unit=dict(sorted(per.items(), key=lambda x: -x[1])),
               crisis_rows_by_year=dict(sorted(Counter(r['date'][:4] for r in rows['crises']).items())))
    json.dump(res, open(out / 'ctweets_build_log.json', 'w'), indent=1)
    print(json.dumps(res, indent=1)[:4000])


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
