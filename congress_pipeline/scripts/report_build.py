"""Committee reports (ProQuest Congressional, House and Senate Reports): text + minority/additional/dissenting views.
Collection + parsing only; stance NOT coded.

Input : data/pq_reports/in/report_text_c0*.jsonl.gz (in-browser pdf.js extraction, scripts/report_browser.js)
        data/pq_reports/pq_report_crisis_links.csv (search hits per crisis, in_window flag)
Rules : a 'views' section starts at a line beginning MINORITY / ADDITIONAL / DISSENTING / INDIVIDUAL / SEPARATE /
        SUPPLEMENTAL / SUPPLEMENTARY [AND ...] VIEWS and runs to the next such header (max 60k chars).
        Signers = members of that Congress and chamber (Voteview HSall_members; chamber from the report number h.rp / s.rp)
        whose surname appears as a word in the header line(s) or in the short lines (<70 chars) of the section's last
        2,000 chars (signature block). If several members share the surname and the line has no matching first name,
        match_status = ambiguous (all candidates listed, no ICPSR).
Output: data/pq_reports/report_text.jsonl.gz, report_views.csv (one row per views section), report_view_signers.csv
        (one row per section x signer), report_lawmaker_crisis.csv (crisis x ICPSR, only reports in the crisis window)
"""
import gzip, json, re, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp import ids

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / 'data' / 'pq_reports'
H = re.compile(r'^[ \t]*((?:MINORITY|ADDITIONAL|DISSENTING|INDIVIDUAL|SEPARATE|SUPPLEMENTAL|SUPPLEMENTARY)(?:\s+(?:AND|&)\s+[A-Z]+)?\s+VIEWS?\b[^\n]{0,160}(?:\n\s*\n?[^\n]{0,120}){0,2})', re.M)
links = pd.read_csv(D / 'pq_report_crisis_links.csv', dtype={'crisno': str})
meta = links.drop_duplicates('uri').set_index('uri')
m = ids.members(); m = m[m.chamber.isin(['House', 'Senate'])].copy()
m['surname'] = m.bioname.str.split(',').str[0].str.strip().str.upper()
m['first'] = m.bioname.str.split(',').str[1].fillna('').str.strip().str.split().str[0].fillna('').str.upper()

def signers(cg, chamber, header, tail):
    pool = m[(m.congress == cg) & (m.chamber == chamber)]
    lines = [header] + [l for l in tail.split('\n') if 0 < len(l.strip()) < 70]
    txt = '\n'.join(lines).upper()
    out = []
    for sn, grp in pool.groupby('surname'):
        if len(sn) < 3 or not re.search(r'(?<![A-Z])' + re.escape(sn) + r'(?![A-Z])', txt): continue
        if len(grp) == 1:
            r = grp.iloc[0]; out.append(dict(icpsr=int(r.icpsr), bioname=r.bioname, match_status='surname')); continue
        hit = [r for _, r in grp.iterrows() if r['first'] and re.search(r'(?<![A-Z])' + re.escape(r['first']) + r'\W+(?:[A-Z]\.\s*)?' + re.escape(sn), txt)]
        if len(hit) == 1: out.append(dict(icpsr=int(hit[0].icpsr), bioname=hit[0].bioname, match_status='first+surname'))
        else: out.append(dict(icpsr='', bioname='; '.join(grp.bioname), match_status='ambiguous'))
    return out

views, sig, docs = [], [], []
with gzip.open(D / 'report_text.jsonl.gz', 'wt') as fo:
    for k in range(4):
        for l in gzip.open(D / 'in' / f'report_text_c{k:02d}.jsonl.gz', 'rt'):
            d = json.loads(l); uri = d['uri']
            text = '\n\f\n'.join(f['text'] for f in d['files'])
            mt = meta.loc[uri] if uri in meta.index else None
            pub = mt.pub if mt is not None else None
            chamber = 'Senate' if re.search(r's\.rp', uri) else 'House'
            cg = ids.congress_of(pd.Timestamp(pub)) if pub else None
            fo.write(json.dumps(dict(uri=uri, pub=pub, title=mt.title if mt is not None else '', chamber=chamber, congress=cg,
                                     n_files=len(d['files']), pages=sum(f['pages'] for f in d['files']), chars=len(text), text=text)) + '\n')
            hs = list(H.finditer(text))
            for i, h in enumerate(hs):
                end = min(hs[i + 1].start() if i + 1 < len(hs) else len(text), h.start() + 60000)
                sec = text[h.start():end]
                header = re.sub(r'\s+', ' ', h.group(1)).strip()
                kind = re.match(r'\s*(\w+)', header).group(1).lower()
                sg = signers(cg, chamber, h.group(1), sec[-2000:]) if cg else []
                vid = f'{uri}#v{i}'
                views.append(dict(view_id=vid, uri=uri, pub=pub, congress=cg, chamber=chamber, kind=kind, header=header[:200],
                                  n_signers=len(sg), chars=len(sec), text=sec))
                for s in sg: sig.append(dict(view_id=vid, uri=uri, pub=pub, kind=kind, **s))
vw = pd.DataFrame(views); vw.to_csv(D / 'report_views.csv', index=False)
sg = pd.DataFrame(sig); sg.to_csv(D / 'report_view_signers.csv', index=False)
inw = links[links.in_window][['crisno', 'crisname', 'uri']]
x = sg[sg.icpsr != ''].merge(inw, on='uri')
x['icpsr'] = x.icpsr.astype(int)
nm = m.drop_duplicates('icpsr').set_index('icpsr')
g = x.groupby(['crisno', 'icpsr']).agg(crisname=('crisname', 'first'), n_reports=('uri', 'nunique'), n_views=('view_id', 'nunique'),
    kinds=('kind', lambda s: ';'.join(sorted(set(s)))), first_date=('pub', 'min'), last_date=('pub', 'max')).reset_index()
g['lawmaker'] = g.icpsr.map(nm.bioname); g['party_code'] = g.icpsr.map(nm.party_code); g['stance'] = ''
g.to_csv(D / 'report_lawmaker_crisis.csv', index=False)
print('reports', len(set(vw.uri)) if len(vw) else 0, 'views sections', len(vw), 'signer rows', len(sg),
      'matched', (sg.icpsr != '').sum(), 'ambiguous', (sg.match_status == 'ambiguous').sum(),
      'lawmaker-crisis', len(g), 'crises', g.crisno.nunique(), 'lawmakers', g.icpsr.nunique())
