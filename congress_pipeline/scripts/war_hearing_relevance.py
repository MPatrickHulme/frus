"""Hearing-level relevance screen for the war files (Dec 8 2026): the crisis files kept only hearings rated core or
related to the crisis (hearing_relevance.py, Dec 6). This applies the same features and classify() to each
(war, hearing) link, with the war's topic pattern (war_topics.CTX_SRC, case-insensitive, as hearing_relevance's topic
regex is) and the war window [start - 90d, end + 180d] in place of the crisis window.
Usage: python3 war_hearing_relevance.py TEXT_GLOB META_JSON[,META2...] OUT_CSV
  TEXT_GLOB: hearing text parts (jsonl.gz: id, text); META: hearing meta dicts (title, summary, committee, published, wars)
  Links = meta 'wars' (step-2 search) or, with LINKS=<csv hearing_id,war>, an explicit link list."""
import sys, re, json, gzip, glob, os
import pandas as pd
from multiprocessing import Pool
TEXT, METAS, OUT = sys.argv[1], sys.argv[2].split(','), sys.argv[3]
sys.argv = [sys.argv[0], '/dev/null', '/dev/null']
import hearing_relevance as HR
import war_topics as W
RX = {w: re.compile(r"\b(?:" + p + r")", re.I) for w, p in W.CTX_SRC.items()}

meta = {}
for m in METAS: meta.update(json.load(open(m)))
if os.environ.get('LINKS'):
    L = pd.read_csv(os.environ['LINKS'], dtype=str)[['hearing_id', 'war']].drop_duplicates()
else:
    L = pd.DataFrame([dict(hearing_id=h, war=w) for h, v in meta.items() for w in (v.get('wars') or [])])
want = {}
for r in L.itertuples(): want.setdefault(r.hearing_id, []).append(r.war)


def scan(path):
    rows = []
    with gzip.open(path, 'rt') as f:
        for line in f:
            rec = json.loads(line); hid = rec['id']
            if hid not in want: continue
            text = rec.get('text') or ''; n = len(text)
            for w in want[hid]:
                pos = [m.start() for m in RX[w].finditer(text)]
                cooc = sum(1 for p in pos if HR.FORCE.search(text, max(0, p - 400), min(n, p + 400)))
                rows.append(dict(war=w, hearing_id=hid, chars=n, n_topic=len(pos), n_cooc=cooc))
    return rows


if __name__ == '__main__':
    parts = sorted(glob.glob(TEXT))
    with Pool(4) as p: S = pd.DataFrame([x for r in p.map(scan, parts) for x in r])
    D = L.merge(S, on=['war', 'hearing_id'], how='left')
    g = lambda h, k: (meta.get(h) or {}).get(k, '') or ''
    D['title'] = D.hearing_id.map(lambda h: g(h, 'title')); D['summary'] = D.hearing_id.map(lambda h: g(h, 'summary'))
    D['committee'] = D.hearing_id.map(lambda h: g(h, 'committee')); D['subtype'] = D.hearing_id.map(lambda h: g(h, 'subtype'))
    D['date'] = pd.to_datetime(D.hearing_id.map(lambda h: g(h, 'published')), errors='coerce', format='%Y-%m-%d')
    s0 = pd.to_datetime(D.war.map(lambda w: W.WARS[w][1])) - pd.Timedelta(days=90)
    s1 = pd.to_datetime(D.war.map(lambda w: W.WARS[w][2])) + pd.Timedelta(days=180)
    D['days_out'] = ((s0 - D.date).dt.days.clip(lower=0) + (D.date - s1).dt.days.clip(lower=0)).fillna(9999).astype(int)
    D['title_hit'] = [bool(RX[w].search(f'{t} {s}')) for w, t, s in zip(D.war, D.title, D.summary)]
    c = D.committee.fillna('')
    D['committee_hit'] = c.str.contains(HR.COMMITTEE) | (c.str.contains('Appropriations') & D.title.str.contains(HR.DEFTITLE))
    par = c.map(HR.parent)
    D['offtopic_committee'] = (c.str.contains(HR.OFFTOPIC) & ~D.committee_hit) | (par.str.contains(HR.OFFTOPIC) & ~par.str.contains(HR.COMMITTEE))
    D.loc[D.offtopic_committee, 'committee_hit'] = False
    for k in ('chars', 'n_topic', 'n_cooc'): D[k] = D[k].fillna(0).astype(int)
    D['cooc_share'] = (D.n_cooc / D.n_topic.clip(lower=1)).round(2)
    D['density'] = (D.n_topic / D.chars.clip(lower=1) * 1e5).round(1)
    D['relevance'] = D.apply(HR.classify, axis=1); D['basis'] = 'text'
    nt = D.chars == 0
    D.loc[nt, 'basis'] = 'title_only (no text extracted)'
    D.loc[nt, 'relevance'] = D[nt].apply(lambda r: 'core' if r.title_hit and r.committee_hit and not r.offtopic_committee and r.days_out <= 365 else 'unscored_no_text', axis=1)
    com = D.hearing_id.str.match(HR.COMMISSION)
    D.loc[com, 'relevance'] = 'not_congressional'; D.loc[com, 'basis'] = 'commission hearing (no lawmakers)'
    D.sort_values(['war', 'relevance', 'n_cooc'], ascending=[True, True, False]).to_csv(OUT, index=False)
    print(D.relevance.value_counts().to_dict()); print(pd.crosstab(D.war, D.relevance))
