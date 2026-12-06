"""Bill text (1993+, 103rd Congress on) for the war-relevant subset of PQ crisis bills, from www.congress.gov static
text files https://www.congress.gov/{c}/bills/{type}{n}/BILLS-{c}{type}{n}{ver}.htm. Tries introduced (ih/is),
reported (rh/rs), engrossed (eh/es) and enrolled (enr). Cache per file in data/bill_text/; resumable.
Subset rule (title/summary regex) in WAR_RE; input data/pq_bills/pq_bill_crisis_measures.csv."""
import pandas as pd, re, os, sys, requests, concurrent.futures as cf, html, json
WAR_RE=r'armed forces|use of (?:military )?force|military force|war powers|hostilit|troops|deploy|withdraw|authoriz\w* (?:the )?(?:use|president)|military action|military operations|declar\w* (?:of )?war|state of war|prohibit\w* (?:the )?(?:use|funds|funding)|no funds|limitation on (?:the )?use|military (?:assistance|intervention|strike|engagement)|introduc\w* (?:of )?(?:united states )?(?:armed|forces)'
T={'H.R.':'hr','S.':'s','H.J.Res.':'hjres','S.J.Res.':'sjres','H.Con.Res.':'hconres','S.Con.Res.':'sconres','H.Res.':'hres','S.Res.':'sres'}
OUT='data/bill_text'; os.makedirs(OUT,exist_ok=True)
d=pd.read_csv('data/pq_bills/pq_bill_crisis_measures.csv',dtype=str)
d=d[d.title_summary.fillna('').str.contains(WAR_RE,case=False,regex=True)]
d['cong']=pd.to_numeric(d.congress,errors='coerce'); d=d[d.cong>=103]
def parse(b):
    m=re.match(r'(\d+)\s+(.+?)\s*(\d+)$',b.strip()); 
    return (m[1],T.get(m[2].replace(' ','')),m[3]) if m else (None,None,None)
bills=sorted({parse(b) for b in d.bill if parse(b)[1]})
S=requests.Session(); S.headers['User-Agent']='research-client'
def get(c,t,n):
    res={}
    vers=['ih','eh','rh','enr'] if t.startswith('h') else ['is','es','rs','enr']
    for v in vers:
        fn=f'{OUT}/{c}{t}{n}{v}.htm'
        if os.path.exists(fn) or os.path.exists(fn+'.none'): res[v]=os.path.exists(fn); continue
        u=f'https://www.congress.gov/{c}/bills/{t}{n}/BILLS-{c}{t}{n}{v}.htm'
        for k in range(3):
            try:
                r=S.get(u,timeout=180)
                if r.status_code==200 and len(r.text)>200: open(fn,'w').write(r.text); res[v]=True; break
                if r.status_code==404: open(fn+'.none','w').write(''); res[v]=False; break
            except Exception as e: pass
    return (c,t,n,res)
with cf.ThreadPoolExecutor(8) as ex:
    for i,r in enumerate(ex.map(lambda x:get(*x),bills)):
        if i%20==0: print(i,len(bills),r,flush=True)
print('DONE',len(bills))
