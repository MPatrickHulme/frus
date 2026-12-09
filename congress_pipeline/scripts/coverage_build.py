import pandas as pd, json, gzip
P='/mnt/project-files'; C=P+'/congress_pipeline'
rows=[]
def add(group, medium, years, unit, note=''):
    s=pd.Series(pd.to_numeric(years, errors='coerce')).dropna().astype(int)
    for y,n in s.value_counts().items(): rows.append(dict(group=group, medium=medium, year=int(y), n=int(n), unit=unit, note=note))
def yr(x): return pd.to_datetime(pd.Series(x), errors='coerce').dt.year
# masters (crisis + war windows), combined
m=pd.concat([pd.read_csv('/mnt/user-data/uploads/CSUMF_WARS_RELEASE/_claude_exports/coverage_masters_by_year.csv'),
             pd.read_csv('/mnt/user-data/uploads/CSUMF_WARS_RELEASE/_claude_exports/coverage_masters_wars_by_year.csv')])
m=m.groupby(['medium','year']).n.sum().reset_index()
mapn={'CR: Floor Statement':'Congressional Record floor speeches','CR: Extensions of Remarks':'Congressional Record extensions of remarks',
      'Quorum: Floor Statement':'Quorum floor statements','Quorum: Press Release':'Press releases (Quorum)','Quorum: Tweet':'Tweets (Quorum)',
      'CR: Tweet':'Tweets (CR corpus)','Quorum: Facebook Post':'Facebook posts (Quorum)','Quorum: YouTube Video':'YouTube videos (Quorum)',
      'Quorum: Newsletters to Constituents':'Newsletters (Quorum)','Quorum: Statements in Committee Hearings':'Hearing statements (Quorum)',
      'Quorum: Verified Transcript for Statements in Committee Hearings':'Hearing transcripts, verified (Quorum)','Quorum: Letter':'Letters (Quorum)',
      'Quorum: House Dear Colleague Letter':'Dear Colleague letters (Quorum)','Quorum: Instagram Post':'Instagram posts (Quorum)',
      'Quorum: Manual Committee Transcript':'Committee transcripts, manual (Quorum)','Quorum: Medium Post':'Medium posts (Quorum)',
      'Quorum: Committee Report':'Committee reports (Quorum)','Quorum: Bluesky Post':'Bluesky posts (Quorum)'}
for r in m.itertuples():
    rows.append(dict(group='CSUMF masters (crisis + war windows)', medium=mapn.get(r.medium, r.medium), year=int(r.year), n=int(r.n), unit='documents', note='01_masters CR/Quorum *_crises_wide + *_wars_wide'))
G='Collected in this project'
L=pd.read_csv(C+'/hearings_all/hearing_crisis_links.csv',dtype=str).drop_duplicates('hearing_id')
add(G,'Congressional hearings (ProQuest)', yr(L.published), 'hearings')
ex=[]
r=pd.read_csv(C+'/hearings_all/exec_sessions/exec_session_turns_crisis.csv.gz',dtype=str,usecols=['hearing_id','published']).drop_duplicates('hearing_id')
s1=pd.concat([pd.read_csv(C+'/hearings_all/exec_sessions/exec6768_sessions.csv'), pd.read_csv(C+'/hearings_all/exec_sessions/exec5152_sessions.csv')])
vols=pd.read_csv(C+'/hearings_all/exec_sessions/exec_session_volumes.csv',dtype=str)
vols=vols[vols.title.str.contains('Foreign Relations',na=False)&~vols.hearing_id.isin(['hrg-1979-for-0043','hrg-1980-for-0026'])]
# sessions per year: dated sessions for 1951-52 and 1967-68; for other volumes count listed session dates (date field) by year
meta=json.load(open(C+'/hearings_all/hearing_meta.json')); meta=meta if isinstance(meta,list) else list(meta.values())
import re
for x in meta:
    if x['id'] in set(vols.hearing_id):
        d=x.get('date') or ''
        # count date items per year: split by year tokens
        for seg in re.findall(r'([^;]*?)(19\d\d)', d):
            k=len(re.findall(r'\d{1,2}(?:-\d{1,2})?', seg[0])) or 1
            if 1947 <= int(seg[1]) <= 1968: rows.append(dict(group=G, medium='SFRC executive sessions (Historical Series)', year=int(seg[1]), n=k, unit='session days', note=''))
for y,n in pd.to_datetime(s1.date).dt.year.value_counts().items():
    if not 1947 <= y <= 1968: continue
    rows.append(dict(group=G, medium='SFRC executive sessions (Historical Series)', year=int(y), n=int(n), unit='session days', note=''))
cq=pd.read_csv(C+'/cq_all/cq_documents.csv'); add(G,'CQ Almanac articles', cq.almanac_year, 'articles')
b=pd.read_csv('/home/user/frus/congress_pipeline/data/pq_bills/pq_bill_crisis_measures.csv',dtype=str).drop_duplicates('pq_uri')
add(G,'Bills and resolutions, sponsors (ProQuest)', yr(b.introduced), 'bills')
co=pd.read_csv(C+'/bills_all/pq_bill_cosponsors.csv',dtype=str); add(G,'Bill cosponsorships (ProQuest)', yr(co.introduced), 'cosponsorships')
bt1=pd.read_csv(C+'/bills_all/bill_text/bill_text_pre1993.csv.gz',dtype=str,usecols=['pub_date']); bt2=pd.read_csv(C+'/bills_all/bill_text/bill_text_war.csv.gz',dtype=str,usecols=['introduced'])
add(G,'Bill text (war-relevant bills)', pd.concat([yr(bt1.pub_date), yr(bt2.introduced)]), 'bill versions')
rp=pd.read_csv(C+'/reports_all/pq_report_crisis_links.csv',dtype=str).drop_duplicates('uri'); add(G,'Committee reports and documents (ProQuest)', yr(rp.pub), 'documents')
rc=pd.read_csv(C+'/all_rollcall_positions.csv.gz',dtype=str,usecols=['source_id','date']).drop_duplicates('source_id'); add(G,'Roll-call votes, tagged use of force', yr(rc.date), 'roll calls')
vc=pd.read_csv(C+'/votes_candidates/vote_candidates_all.csv',dtype=str).drop_duplicates('vote_id'); add(G,'Roll-call votes, candidates (Voteview)', yr(vc.date), 'roll calls')
f1=pd.read_csv(P+'/frus_all/frus_all_lawmaker_positions.csv',encoding='utf-8-sig',dtype=str,usecols=['date','url']); f2=pd.read_csv(P+'/frus_all/frus_all_sentiment_log.csv',encoding='utf-8-sig',dtype=str,usecols=['date','url'])
f=pd.concat([f1,f2]).drop_duplicates('url'); add(G,'FRUS documents with lawmaker content', yr(f.date), 'documents')
ap=pd.read_csv(P+'/presidency_project/full/president_statements_all.csv',dtype=str,usecols=['date','url']).drop_duplicates('url'); add(G,'Presidential statements (Presidency Project)', yr(ap.date), 'documents')
tw=pd.read_csv(C+'/tweets_all/tweet_crisis_statements.csv.gz',dtype=str,usecols=['date','tweet_id']).drop_duplicates('tweet_id'); add(G,'Tweets (congresstweets archive)', yr(tw.date), 'tweets')
ny=pd.read_csv(C+'/news/crisis_166/nyt_166_lawmaker_articles.csv',dtype=str); add(G,'NYT articles (pilot, crisis 166 only)', yr(ny.date), 'articles')
d=pd.DataFrame(rows).groupby(['group','medium','year','unit'],as_index=False).n.sum()
d.to_csv('coverage_by_year.csv',index=False)
s=d.groupby(['group','medium','unit']).agg(first=('year','min'),last=('year','max'),years=('year','nunique'),total=('n','sum')).reset_index().sort_values(['group','first'])
print(s.to_string())
s.to_csv('coverage_summary.csv',index=False)
