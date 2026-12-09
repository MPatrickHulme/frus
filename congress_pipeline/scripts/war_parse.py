"""Re-parse every collected hearing / executive-session transcript (published parts and the unpublished 1969-84
transcripts) with WAR topics, for the new-media war files (2026-12-08). Same v2.4 parser as the crisis run
(statements_hearings_parse.parse_full); only the topics differ: {war: war_topics.CTX[war]} for every war whose window
overlaps the hearing's sittings (published date - 400 days .. + 7 days). topic_ctx then reads "vietnam:near;...".
Unpublished transcripts go through unpub_hearings_add.normalise() first and resolve() after, as in unpub_build.py.
Usage: python3 war_parse.py OUT_DIR PART.jsonl.gz [...]        (one output per part: OUT_DIR/war_hfull_<part>.csv.gz)
       python3 war_parse.py OUT_DIR --unpub                     (OUT_DIR/war_hfull_unpub.csv.gz)"""
import csv, gzip, json, sys
from multiprocessing import Pool
from pathlib import Path
HERE = Path(__file__).resolve().parent
for p in (HERE, HERE.parent, HERE.parents[0].parent): sys.path.insert(0, str(p))
import statements_hearings_parse as HP
import war_topics as W
UNP = Path('/mnt/project-files/congress_pipeline/hearings_all/unpublished')


def topics_for(h):
    try: ws = W.wars_near(h['published'])
    except Exception: return {}
    return {w: W.CTX[w] for w in ws}


def parse_pub(line):
    h = json.loads(line); tp = topics_for(h)
    if not tp: return []
    try: return HP.parse_full(h, tp)
    except Exception as e:
        print('ERR', h.get('id'), str(e)[:200], flush=True); return []


def parse_unpub(h):
    import unpub_hearings_add as U, hearing_parse_turns_v2 as v2
    tp = topics_for(h)
    if not tp: return []
    try: cg = v2.congress_of(h['published'])
    except Exception: return []
    text, _ = U.normalise(h['text'], cg)
    return HP.parse_full(dict(h, text=text), tp)


def main(out, parts):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    if parts == ['--unpub']:
        import pandas as pd, unpub_hearings_add as U
        H = [json.loads(l) for l in gzip.open(UNP / 'unpub_text.jsonl.gz', 'rt')]
        with Pool(4) as p:
            rows = [r for rs in p.imap(parse_unpub, H, chunksize=2) for r in rs]
        T = U.resolve(pd.DataFrame(rows).astype(str), H)
        T.to_csv(out / 'war_hfull_unpub.csv.gz', index=False); print('unpub done', len(H), len(T), flush=True); return
    for part in parts:
        fo = out / f"war_hfull_{Path(part).name.split('.')[0].split('_')[-1]}.csv.gz"
        n = k = 0; w = None
        with gzip.open(fo, 'wt', newline='') as f, Pool(4) as p:
            for rs in p.imap(parse_pub, gzip.open(part, 'rt'), chunksize=1):
                n += 1
                for r in rs:
                    r = {a: b for a, b in r.items() if not a.startswith('_')}
                    if w is None: w = csv.DictWriter(f, list(r.keys())); w.writeheader()
                    w.writerow(r); k += 1
                if n % 100 == 0: print(part, n, k, flush=True)
        print('done', part, n, 'hearings', k, 'turns', flush=True)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
