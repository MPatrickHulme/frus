"""Pre-WWII crises: CR vs new sources (ensemble), pre-force slice. Usage: python3 prewwii_table.py OUT.csv"""
import sys, pandas as pd, numpy as np
D='/tmp/cfc2.wMYS/claude_for_container2/'
cr=pd.read_csv('/mnt/project-files/csumf/CSUMF_Crises_v2.csv',dtype=str)
cr=cr[(cr.start_date<'1941-12-07')&(cr.corpus=='CR')].set_index('crisno')
N=pd.read_csv(D+'new_media_labels_grok_ens.csv.gz',dtype=str,keep_default_na=False)
X=set(pd.read_csv('/home/user/sb/svc/flag_all.csv',dtype=str).speech_id)
N=N[N.crisis_id.isin(cr.index)&~N.speech_id.isin(X)&(N.file!='ap')]
def grp(dt):
    if 'unpublished' in dt or 'xecutive session' in dt or 'ape' in dt: return 'closed'
    if dt.startswith('Committee hearing remarks'): return 'hearings'
    if 'FRUS' in dt: return 'frus'
    return 'other_public'
N['grp']=N.document_type.map(grp)
N['force']=N.crisis_id.map(cr.US_force_init).fillna('')
import os
PRE=os.environ.get('PRE','1')=='1'
if PRE: N=N[(N.force=='')|(N.date<N.force)]
num={'support':1.0,'mixed':.5,'oppose':0.0}
N['v']=N.ensemble.map(num)
P=N[N.v.notna()&(N.speakerid!='')]
C=pd.read_csv(D+'crisis_speaker.csv',dtype={'icpsr':str,'crisis_id':str},low_memory=False)
C=C[(C.src=='CR')&(C.model=='ensemble')&C.crisis_id.isin(cr.index)&C.icpsr.notna()&(C.n>0)]
C['force']=C.crisis_id.map(cr.US_force_init).fillna('')
C=C[((C.force=='')|(not PRE))&(C.slice=='all') | ((C.force!='')&PRE&(C.slice=='pre'))]
C=C.groupby(['crisis_id','icpsr'])[['s','n']].sum().reset_index(); C['iss']=C.s/C.n
rows=[]
for cid,r in cr.iterrows():
    c=C[C.crisis_id==cid]; d=dict(crisis_id=cid,crisis=r.crisname,start=r.start_date,force=r.US_force_init if isinstance(r.US_force_init,str) else '',
        cr_css=round(c.iss.mean()-.5,3) if len(c) else np.nan, cr_n=len(c))
    for g in ['hearings','closed','frus','other_public','all_new']:
        p=P[P.crisis_id==cid] if g=='all_new' else P[(P.crisis_id==cid)&(P.grp==g)]
        sp=p.groupby('speakerid').v.mean()
        d[g+'_css']=round(sp.mean()-.5,3) if len(sp) else np.nan; d[g+'_n']=len(sp); d[g+'_units']=len(p)
        if g=='all_new':
            m=pd.merge(sp.rename('new'),c.set_index('icpsr').iss,left_index=True,right_index=True)
            d['pairs']=len(m); d['same_lawmaker_diff']=round((m.new-m.iss).mean(),3) if len(m) else np.nan
    d['units_all_new']=int((N.crisis_id==cid).sum())
    rows.append(d)
T=pd.DataFrame(rows).sort_values('all_new_n',ascending=False)
T.to_csv(sys.argv[1],index=False)
pd.set_option('display.width',250)
print(T[['crisis_id','crisis','start','force','cr_css','cr_n','hearings_css','hearings_n','closed_css','closed_n','frus_css','frus_n','all_new_css','all_new_n','pairs','same_lawmaker_diff','units_all_new']].to_string(index=False))
