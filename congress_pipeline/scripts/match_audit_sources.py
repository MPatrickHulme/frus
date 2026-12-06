"""Matching audit (2026-12-06), non-hearing sources: automatic consistency checks of the ICPSR links in CQ statements,
FRUS positions, committee-report signers and bill cosponsors against Voteview (HSall_members via csp.ids.members()).
Checks: (1) the matched member's surname appears in the source's name string; (2) where the source states party,
state or chamber, Voteview agrees for that Congress; (3) the member sat in that Congress; (4) cosponsor bioguide IDs
map to the same ICPSR. Writes audit/<source>_flags.csv (rows failing a check) and audit/<source>_sample.csv
(random sample for hand-checking) and prints a summary.
Usage: python3 scripts/match_audit_sources.py /mnt/project-files"""
import sys, re, unicodedata
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp.ids import members
P = Path(sys.argv[1] if len(sys.argv) > 1 else '/mnt/project-files'); C = P / 'congress_pipeline'; OUT = C / 'audit'; OUT.mkdir(exist_ok=True)
M = members(); M['icpsr'] = M.icpsr.astype(int).astype(str)
M['pl'] = M.party.where(M.party.isin(['D', 'R']), 'O')
def norm(s): return re.sub(r'[^a-z]', '', unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower())
SUR = M.drop_duplicates('icpsr').set_index('icpsr').bioname.str.split(',').str[0].map(norm)
SEAT = set(zip(M.icpsr, M.congress.astype(int)))
PART = M.set_index(['icpsr', M.congress.astype(int)]).pl.to_dict()
STAT = M.set_index(['icpsr', M.congress.astype(int)]).state_abbrev.to_dict()
CHAM = M.set_index(['icpsr', M.congress.astype(int)]).chamber.to_dict()
def cong_of_year(y): return (int(y) - 1789) // 2 + 1
def sur_in(name, ic): s = SUR.get(ic, ''); return bool(s) and s in norm(name)
summ = []
def report(src, d, checks, sample_cols, n=40):
    d = d.copy(); bad = pd.Series(False, index=d.index)
    for c in checks: bad |= ~d[c]
    d[bad].to_csv(OUT / f'{src}_flags.csv', index=False)
    d.sample(min(n, len(d)), random_state=20261206)[sample_cols + checks].to_csv(OUT / f'{src}_sample.csv', index=False)
    row = dict(source=src, matched_rows=len(d), flagged_rows=int(bad.sum()), unique_icpsr=d.icpsr.nunique())
    row.update({f'pass_{c}': round(d[c].mean(), 4) for c in checks}); summ.append(row); print(row)

# CQ Almanac statements: name, party and state are printed in the text ("Mike Mansfield, D-Mont.")
q = pd.read_csv(C / 'cq_all/cq_statements_doc.csv', dtype=str)
print('CQ statements', len(q), q.match_method.value_counts().to_dict())
q = q[q.icpsr.notna()].copy(); q['cg'] = q.almanac_year.astype(int).map(cong_of_year)
def seated(ic, cg): return any((ic, c) in SEAT for c in (cg - 1, cg, cg + 1))
def near(dct, ic, cg): return [dct.get((ic, c)) for c in (cg, cg - 1, cg + 1) if dct.get((ic, c))]
q['surname_ok'] = [sur_in(a, b) for a, b in zip(q.lawmaker_text, q.icpsr)]
q['seated_ok'] = [seated(a, b) for a, b in zip(q.icpsr, q.cg)]
q['party_ok'] = [(not isinstance(p, str)) or p[:1] not in 'DR' or p[:1] in near(PART, ic, cg) for p, ic, cg in zip(q.party_text, q.icpsr, q.cg)]
q['state_ok'] = [(not isinstance(s, str)) or len(s) != 2 or s in near(STAT, ic, cg) for s, ic, cg in zip(q.state, q.icpsr, q.cg)]
report('cq', q, ['surname_ok', 'seated_ok', 'party_ok', 'state_ok'], ['doc_id', 'almanac_year', 'lawmaker_text', 'party_text', 'state', 'icpsr', 'lawmaker_matched', 'match_method', 'statement'])

# FRUS positions: name as written in the document, party/chamber when the coder recorded them
f = pd.read_csv(P / 'frus_all/frus_all_lawmaker_positions.csv', dtype=str)
print('FRUS rows', len(f), f.match_status.value_counts().to_dict())
f = f[f.icpsr.notna()].copy(); f['cg'] = f.congress.astype(float).astype(int)
f['surname_ok'] = [sur_in(a, b) for a, b in zip(f.lawmaker, f.icpsr)]
f['seated_ok'] = [seated(a, b) for a, b in zip(f.icpsr, f.cg)]
pr = f.party_reported.fillna('').str[:1].str.upper()
f['party_ok'] = [p not in ('D', 'R') or p in near(PART, ic, cg) for p, ic, cg in zip(pr, f.icpsr, f.cg)]
chr_ = f.chamber_reported.fillna('').str.lower()
f['chamber_ok'] = [not c or any(c.startswith(x[:3].lower()) for x in near(CHAM, ic, cg)) for c, ic, cg in zip(chr_, f.icpsr, f.cg)]
report('frus', f, ['surname_ok', 'seated_ok', 'party_ok', 'chamber_ok'], ['crisno', 'date', 'lawmaker', 'party_reported', 'chamber_reported', 'icpsr', 'bioname', 'match_status', 'vol', 'doc', 'quote'])

# Committee-report signers: names from the views' signature blocks, matched by surname within Congress and chamber
r = pd.read_csv(C / 'reports_all/report_view_signers.csv', dtype=str)
v = pd.read_csv(C / 'reports_all/report_views.csv', dtype=str)[['view_id', 'congress', 'chamber', 'text']]
r = r.merge(v, on='view_id', how='left'); print('report signer rows', len(r), r.match_status.value_counts().to_dict())
amb = r[r.match_status == 'ambiguous']; r = r[r.icpsr.notna() & (r.match_status != 'ambiguous')].copy()
r['cg'] = r.congress.astype(float).astype(int)
r['surname_ok'] = [SUR.get(ic, '#') in norm(t) for ic, t in zip(r.icpsr, r.text.fillna(''))]
r['seated_ok'] = [(ic, cg) in SEAT for ic, cg in zip(r.icpsr, r.cg)]
r['chamber_ok'] = [CHAM.get((ic, cg), '') == ch for ic, cg, ch in zip(r.icpsr, r.cg, r.chamber)]
r['text_tail'] = r.text.fillna('').str[-400:]
report('report_signers', r, ['surname_ok', 'seated_ok', 'chamber_ok'], ['view_id', 'pub', 'kind', 'icpsr', 'bioname', 'match_status', 'text_tail'])
print('report signers left ambiguous (no ICPSR):', len(amb))

# Bill cosponsors: ProQuest gives the bioguide ID; ICPSR came from the bioguide crosswalk
b = pd.read_csv(C / 'bills_all/pq_bill_cosponsors.csv', dtype=str)
bg = M.dropna(subset=['bioguide_id']).drop_duplicates('bioguide_id').set_index('bioguide_id').icpsr
b['icpsr_from_bioguide'] = b.cosponsor_bioguide.map(bg)
print('cosponsor rows', len(b), 'no ICPSR', int(b.icpsr.isna().sum()), 'bioguide not in Voteview', int(b.icpsr_from_bioguide.isna().sum()))
bm = b[b.icpsr.notna()].copy(); bm['cg'] = bm.congress.astype(int)
bm['bioguide_ok'] = bm.icpsr == bm.icpsr_from_bioguide
bm['surname_ok'] = [sur_in(a, b_) for a, b_ in zip(bm.cosponsor, bm.icpsr)]
bm['seated_ok'] = [(ic, cg) in SEAT for ic, cg in zip(bm.icpsr, bm.cg)]
report('bill_cosponsors', bm, ['bioguide_ok', 'surname_ok', 'seated_ok'], ['bill', 'congress', 'cosponsor', 'cosponsor_bioguide', 'icpsr', 'icpsr_from_bioguide'])
b[b.icpsr.isna()].to_csv(OUT / 'bill_cosponsors_unmatched.csv', index=False)
pd.DataFrame(summ).to_csv(OUT / 'match_audit_sources_summary.csv', index=False)
