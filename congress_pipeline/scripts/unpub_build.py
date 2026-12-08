"""Unpublished committee transcripts 1969-1984 for the full-run statement dataset (2026-12-08).

Input: hearings_all/unpublished/unpub_text.jsonl.gz (1,117 ProQuest "Hearings Unpublished" transcripts of SFRC, HFAC/HIR,
SASC, HASC and SSCI, collected by committee; see unpub_hearings_add.py). Steps:
1. Parse. Each transcript goes through unpub_hearings_add.normalise() (typed-transcript labels -> printed form), then the
   v2.4 full-turn parser statements_hearings_parse.parse_full() with crisis topics (topic_ctx), then the transcript
   speaker resolution unpub_hearings_add.resolve() (Senate "Mr. X" labels dropped; presiding / committee chair;
   committee-year surname propagation). Topics: every crisis whose window (csp.crises, padded) holds the hearing date,
   plus the crises the hearing's title/abstract search matched; topic regex = FRUS mapping topic_regex, else the
   crisis query words (same as unpub_hearings_add.py).
2. Link hearings to crises with the unpub_hearings_add.py rule, recomputed on the new turns: search_match, or the date is
   in the window and at least one lawmaker turn names the crisis topic. strong = search_match or >= 3 such turns
   (relevance core), weak = 1-2 (relevance related).
3. 102-column rows with build_statements_csumf.build_hearings (document_type "Committee hearing remarks (unpublished
   transcript)", same off-topic filter, 100-character minimum, unmatched Mr./Mrs. dropped).
4. Units for the run: pilot_build.hearings() over these rows, written by all_build.write() (all_csumf.csv, sidecar,
   all_corpus_first.csv) so all_merge.py can add the folder to the full-run merge.

Usage: python3 unpub_build.py OUTDIR
"""
import glob, gzip, json, os, re, sys
from multiprocessing import Pool
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[0].parent))
sys.path.insert(0, str(HERE.parent))
PROJ = Path('/mnt/project-files/congress_pipeline')
UNP = PROJ / 'hearings_all/unpublished'
MAP = '/mnt/project-files/frus_all/replication/mapping'
QUERIES = HERE.parent / 'data/hearing_scan/queries.json'

import unpub_hearings_add as U
import statements_hearings_parse as HP
import hearing_parse_turns_v2 as v2

TOPICS = {}


def topics():
    from csp.crises import load_crises
    cr = load_crises()
    q = {x['c']: x for x in json.load(open(QUERIES))}
    q['10104'] = dict(c='10104', q='Lebanon', y0=1983, y1=1984)
    rx = {}
    for fn in glob.glob(MAP + '/*.json'):
        j = json.load(open(fn))
        if j.get('topic_regex'): rx[str(j['crisno'])] = j['topic_regex']
    out = {}
    for c in cr.itertuples():
        c_ = str(c.crisno)
        if c.win_end < pd.Timestamp('1968-11-01') or c.win_start > pd.Timestamp('1985-03-01'): continue
        qq = q.get(c_, {}); words = re.findall(r'\w+', (qq.get('q') or '').lower())
        pat = rx.get(c_) or ((r'(?i)' + ''.join(rf'(?=.*\b{re.escape(w)})' for w in words)) if words else None)
        if pat is None: continue
        out[c_] = dict(name=c.crisname, pat=pat, src='frus_topic_regex' if c_ in rx else 'query_words',
                       w0=c.win_start, w1=c.win_end, words=words, y0=qq.get('y0'), y1=qq.get('y1'))
    return out


def cands(h, meta_txt):
    d = pd.Timestamp(h['published']); res = {}
    for c, t in TOPICS.items():
        inwin = t['w0'] <= d <= t['w1']
        sm = bool(t['words']) and t['y0'] is not None and t['y0'] <= d.year <= t['y1'] and \
            all(re.search(rf"\b{re.escape(w)}", meta_txt) for w in t['words'])
        if inwin or sm: res[c] = dict(inwin=inwin, sm=sm)
    return res


def parse_one(a):
    h, cc = a
    try: cg = v2.congress_of(h['published'])
    except Exception: return []
    text, _ = U.normalise(h['text'], cg)
    tp = {c: re.compile(TOPICS[c]['pat']) for c in cc}
    return HP.parse_full(dict(h, text=text), tp or None)


def main(out):
    global TOPICS
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    TOPICS = topics()
    hm = pd.read_csv(UNP / 'unpub_hearings.csv', dtype=str, keep_default_na=False).set_index('hearing_id')
    H = [json.loads(l) for l in gzip.open(UNP / 'unpub_text.jsonl.gz', 'rt')]
    if os.environ.get('LIMIT'): H = H[:int(os.environ['LIMIT'])]   # testing
    jobs = []
    for h in H:
        mt = (hm.at[h['id'], 'title'] + ' ' + hm.at[h['id'], 'summary']).lower() if h['id'] in hm.index else h['title'].lower()
        jobs.append((h, cands(h, mt)))
    CC = {h['id']: cc for h, cc in jobs}
    print('hearings', len(H), 'with candidate crises', sum(bool(c) for c in CC.values()), flush=True)
    with Pool(4) as p:
        rows = [r for rs in p.imap(parse_one, [j for j in jobs if j[1]], chunksize=2) for r in rs]
    T = pd.DataFrame(rows).astype(str)
    print('turns', len(T), flush=True)
    T = U.resolve(T, H)
    T.to_csv(out / 'unpub_hfull.csv.gz', index=False)
    # links (unpub_hearings_add.py rule on the new turns)
    links = []
    for hid, g in T.groupby('hearing_id'):
        law = g[g.icpsr != '']
        ctx = law.topic_ctx.map(lambda s: dict(x.split(':', 1) for x in s.split(';') if ':' in x))
        for c, f in CC.get(hid, {}).items():
            n_hit = int(sum(d.get(c) == 'turn' for d in ctx))
            rule = 'search_match' if f['sm'] else ('window_topic' if f['inwin'] and n_hit else None)
            if rule is None: continue
            strong = f['sm'] or n_hit >= 3
            links.append(dict(hearing_id=hid, crisno=c, crisname=TOPICS[c]['name'], link_rule=rule, in_window=f['inwin'],
                              n_turns=len(g), n_lawmaker_turns_topic=n_hit, topic_source=TOPICS[c]['src'],
                              link_strength='strong' if strong else 'weak', relevance='core' if strong else 'related',
                              subtype='Hearings Unpublished', title=hm.at[hid, 'title'] if hid in hm.index else '',
                              published=g.published.iloc[0], committee=g.committee.iloc[0]))
    L = pd.DataFrame(links); L.to_csv(out / 'unpub_crisis_links_v24.csv', index=False)
    old = pd.read_csv(UNP / 'unpub_crisis_links.csv', dtype=str)
    ko, kn = set(zip(old.hearing_id, old.crisno)), set(zip(L.hearing_id, L.crisno))
    log = dict(hearings=len(H), turns=len(T), matched=int((T.icpsr != '').sum()), links=len(L), hearings_linked=L.hearing_id.nunique(),
               crises=L.crisno.nunique(), strength=L.link_strength.value_counts().to_dict(),
               links_old=len(ko), links_kept=len(ko & kn), links_new=len(kn - ko), links_lost=len(ko - kn))
    print(json.dumps(log), flush=True)
    import build_statements_csumf as B
    B.build_hearings(out, [out / 'unpub_hfull.csv.gz'], rel=L, prefix='unpub_hearings', source='hearings_unpublished')
    # units for the run
    os.environ['HFILE'] = str(out / 'unpub_hearings_csumf.csv'); os.environ['HSIDE'] = str(out / 'unpub_hearings_sidecar.csv.gz')
    import all_build as AB
    PB = AB.PB
    PB.CFG = dict(cids=sorted(L.crisno.unique()), president='', tapes=False, local=[], bills_all=True)
    r = PB.hearings()
    for row, s in r: s['source'] = 'hearings_unpublished'
    log['unpub_rows'] = len(r)
    AB.write(out, r, log)
    json.dump(log, open(out / 'all_build_log.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    main(sys.argv[1])
