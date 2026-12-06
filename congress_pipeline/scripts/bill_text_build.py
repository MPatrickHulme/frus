"""Build data/bill_text/out/bill_text_war.csv: one row per bill version with plain text, plus crisis links."""
import pandas as pd, re, os, glob, html
d=pd.read_csv('data/pq_bills/pq_bill_crisis_measures.csv',dtype=str)
T={'H.R.':'hr','S.':'s','H.J.Res.':'hjres','S.J.Res.':'sjres','H.Con.Res.':'hconres','S.Con.Res.':'sconres','H.Res.':'hres','S.Res.':'sres'}
def key(b):
    m=re.match(r'(\d+)\s+(.+?)\s*(\d+)$',str(b).strip()); return f"{m[1]}{T.get(m[2].replace(' ',''),'?')}{m[3]}" if m else None
d['k']=d.bill.map(key)
cr=d.groupby('k').agg(bill=('bill','first'),crisnos=('crisno',lambda x:';'.join(sorted(set(x)))),title=('title_summary','first'),sponsor=('sponsor','first'),sponsor_icpsr=('icpsr','first'),introduced=('introduced','first')).reset_index()
rows=[]
for f in sorted(glob.glob('data/bill_text/*.htm')):
    b=os.path.basename(f)[:-4]; m=re.match(r'(\d+)([a-z]+?)(\d+)(ih|is|eh|es|rh|rs|enr)$',b)
    if not m: continue
    k=m[1]+m[2]+m[3]; t=html.unescape(re.sub(r'<[^>]+>','',open(f,errors='replace').read())).strip()
    sp=re.search(r'\n\s*((?:Mr|Mrs|Ms|Miss)\.\s.+?)(?:introduced|submitted|reported)\s+the\s+following',t,re.S)
    rows.append({'k':k,'version':m[4],'source_url':f'https://www.congress.gov/{m[1]}/bills/{m[2]}{m[3]}/BILLS-{b}.htm','sponsor_line':re.sub(r'\s+',' ',sp[1]).strip() if sp else '','n_chars':len(t),'text':t})
o=pd.DataFrame(rows).merge(cr,on='k',how='left')
os.makedirs('data/bill_text/out',exist_ok=True)
o.to_csv('data/bill_text/out/bill_text_war.csv.gz',index=False)
print(len(o),o.k.nunique(),o.version.value_counts().to_dict(),(o.sponsor_line!='').mean())
