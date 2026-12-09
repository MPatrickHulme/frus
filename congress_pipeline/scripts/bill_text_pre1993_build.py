"""Build bill_text_pre1993.csv.gz from the ProQuest bill-text harvest (scripts/pq_billtext_browser.js).
Input : data/bill_text/in/pq_billtext.json  {pq_uri: {key, versions:[{uri,title,pubDate,pdfId,np,bytes,text,err}]}}
        data/bill_text/in/pq_billtext_pilots.json (five pilot crises' war-relevant bills, 2026-12-07; same shape under 't')
Output: data/bill_text/out/bill_text_pre1993.csv.gz  one row per bill version (same core columns as bill_text_war.csv.gz)
Text is ProQuest's OCR/text layer as extracted by pdf.js (page breaks = form feeds); not corrected."""
import json, re, os, pandas as pd
j = json.load(open('data/bill_text/in/pq_billtext.json')); j = j.get('t', j)
if os.path.exists('data/bill_text/in/pq_billtext_pilots.json'):  # five pilot crises, 2026-12-07 (pq_pilots_add.py)
    j.update(json.load(open('data/bill_text/in/pq_billtext_pilots.json')).get('t', {}))
d = pd.read_csv('data/pq_bills/pq_bill_crisis_measures.csv', dtype=str)
cr = d.groupby('pq_uri').agg(bill=('bill', 'first'), crisnos=('crisno', lambda x: ';'.join(sorted(set(x)))), title=('title_summary', 'first'),
                             sponsor=('sponsor', 'first'), sponsor_icpsr=('icpsr', 'first'), introduced=('introduced', 'first')).reset_index()
rows = []
for u, rec in j.items():
    for v in rec.get('versions', []):
        t = v.get('text') or ''
        sp = re.search(r'((?:Mr|Mrs|Ms|Miss)\.\s.{3,300}?)\s(?:introduced|submitted|reported)\s+the\s+following', re.sub(r'\s+', ' ', t[:6000]))
        rows.append(dict(pq_uri=u, version=v.get('title', ''), version_uri=v.get('uri', ''), pub_date=v.get('pubDate', ''), pdf=v.get('pdfId', ''),
                         n_pages=v.get('np', ''), n_chars=len(t), err=v.get('err', ''), sponsor_line=sp[1].strip() if sp else '', text=t))
o = pd.DataFrame(rows).merge(cr, on='pq_uri', how='left')
o['source'] = 'ProQuest Congressional bill text PDF (UF license); text layer via pdf.js'
os.makedirs('data/bill_text/out', exist_ok=True)
o.to_csv('data/bill_text/out/bill_text_pre1993.csv.gz', index=False)
print(len(o), 'versions', o.pq_uri.nunique(), 'bills', (o.n_chars > 200).sum(), 'with text', (o.err != '').sum(), 'errors', (o.sponsor_line != '').mean().round(2), 'sponsor line')
