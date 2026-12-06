"""Re-link executive-session compilations (SFRC Historical Series; HFAC Selected Executive Session Hearings)
to EVERY crisis whose window overlaps the volume's year, keeping lawmaker turns that mention the crisis's
FRUS topic terms (frus_all/replication/mapping/<crisno>.json topic_regex). These volumes cover a whole
session, so the title/abstract search only linked them to crises named in the abstract.
Output: hearings_all/exec_sessions/exec_session_turns_crisis.csv(.gz), exec_session_lawmaker_crisis.csv"""
import pandas as pd, json, re, glob, os, sys
H='/mnt/project-files/congress_pipeline/hearings_all'; M='/mnt/project-files/frus_all/replication/mapping'
OUT=H+'/exec_sessions'; os.makedirs(OUT,exist_ok=True)
meta=[]
for f in ['hearing_meta.json','hearing_meta_pre1945.json']:
    m=json.load(open(f'{H}/{f}')); meta+= (m if isinstance(m,list) else list(m.values()))
links=pd.read_csv(f'{H}/hearing_crisis_links.csv',dtype=str)
vol=links[links.title.str.contains('Executive Session',case=False,na=False)][['hearing_id','title','published','committee']].drop_duplicates('hearing_id')
# Vols IX (1957) and X (1958) also appear as reprint records dated by publication year (1979, 1980); the same sessions are
# already in hrg-1957/1958-for-0001, and the reprint dates mis-assign Congress and crises, so drop them. Non-SFRC
# 'Executive Session' items (other committees, 1972/1985) are not part of the series either.
DROP={'hrg-1979-for-0043','hrg-1980-for-0026','hrg-1972-oph-0040','hrg-1985-cst-0074','hrg-1985-sjs-0091'}
vol=vol[~vol.hearing_id.isin(DROP)]
ids=set(vol.hearing_id)
cr=pd.read_csv('/mnt/project-files/csumf/CSUMF_Crises_v2.csv',dtype=str).drop_duplicates('crisno')
cr['s']=pd.to_datetime(cr.start_date,errors='coerce'); cr['e']=pd.to_datetime(cr.end_date,errors='coerce')
rx={}
for f in glob.glob(M+'/*.json'):
    j=json.load(open(f)); 
    if j.get('topic_regex'): rx[str(j['crisno'])]=re.compile(j['topic_regex'])
rows=[]
for ch in pd.read_csv(f'{H}/hearing_turns_lawmakers.csv.gz',dtype=str,chunksize=200000):
    ch=ch[ch.hearing_id.isin(ids)]
    if len(ch): rows.append(ch)
t=pd.concat(rows); print('turns in exec-session volumes',len(t),'volumes',t.hearing_id.nunique())
out=[]
for hid,g in t.groupby('hearing_id'):
    y=int(g.published.iloc[0][:4]); ys=pd.Timestamp(f'{y}-01-01'); ye=pd.Timestamp(f'{y}-12-31')
    cands=cr[(cr.s<=ye)&(cr.e>=ys)]
    for _,c in cands.iterrows():
        r=rx.get(c.crisno)
        if r is None: continue
        hit=g[g.statement.fillna('').str.contains(r)]
        if len(hit)==0: continue
        h=hit.copy(); h.insert(0,'crisname',c.crisname); h.insert(0,'crisno',c.crisno)
        h['already_linked']=((links.hearing_id==hid)&(links.crisno==c.crisno)).any()
        out.append(h)
o=pd.concat(out); o=o[o.icpsr.notna()|o.lawmaker_matched.notna()]
o.to_csv(OUT+'/exec_session_turns_crisis.csv.gz',index=False)
lm=o[o.icpsr.notna()].groupby(['crisno','crisname','icpsr']).agg(lawmaker=('lawmaker_matched','first'),party=('party','first'),state=('state','first'),chamber=('chamber','first'),n_turns=('statement','size'),n_chars=('n_chars',lambda x:pd.to_numeric(x).sum()),volumes=('hearing_id',lambda x:';'.join(sorted(set(x)))),newly_linked=('already_linked',lambda x:not x.all())).reset_index()
lm.to_csv(OUT+'/exec_session_lawmaker_crisis.csv',index=False)
vol.to_csv(OUT+'/exec_session_volumes.csv',index=False)
print('turn rows',len(o),'crises',o.crisno.nunique(),'lawmaker-crisis',len(lm),'new pairs',lm.newly_linked.sum())
print(lm[lm.crisno=='166'].to_string()[:3000])
