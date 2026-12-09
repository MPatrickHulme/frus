"""Merge all_build.py outputs built in parallel (one source group per folder) into one full-run folder.

Usage: python3 all_merge.py OUTDIR DIR1 DIR2 ...
Concatenates all_csumf.csv, all_csumf_outside_window.csv, all_sidecar.csv (dropping repeated uids) and
all_corpus_<family>.csv (dropping repeated speech_ids), all_bills_not_coded.csv; writes all_merge_log.json.
"""
import csv, json, sys
from pathlib import Path
import pandas as pd
csv.field_size_limit(10 ** 9)


def main(out, dirs):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    dirs = [Path(d) for d in dirs]
    log = {}
    for name, key in (('all_csumf.csv', 'uid'), ('all_csumf_outside_window.csv', 'uid'), ('all_sidecar.csv', 'uid'),
                      ('all_bills_not_coded.csv', None)):
        parts = [pd.read_csv(d / name, dtype=str, keep_default_na=False) for d in dirs if (d / name).exists()]
        if not parts: continue
        df = pd.concat(parts, ignore_index=True)
        n0 = len(df)
        df = df.drop_duplicates(key) if key else df.drop_duplicates()
        df.to_csv(out / name, index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
        log[name] = dict(rows=len(df), dropped_repeats=n0 - len(df))
    fams = sorted({p.name for d in dirs for p in d.glob('all_corpus_*.csv')})
    for name in fams:
        df = pd.concat([pd.read_csv(d / name, dtype=str, keep_default_na=False) for d in dirs if (d / name).exists()], ignore_index=True)
        n0 = len(df); df = df.drop_duplicates('speech_id')
        df.to_csv(out / name, index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
        log[name] = dict(units=len(df), dropped_repeats=n0 - len(df), chars=int(df.text.str.len().sum()),
                         prev_chars=int(df.prev_context.str.len().sum()) if 'prev_context' in df else 0)
    log['builds'] = {d.name: json.load(open(d / 'all_build_log.json')) for d in dirs if (d / 'all_build_log.json').exists()}
    json.dump(log, open(out / 'all_merge_log.json', 'w'), indent=1)
    print(json.dumps({k: v for k, v in log.items() if k != 'builds'}, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
