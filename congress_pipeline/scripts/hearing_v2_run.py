"""Resumable runner for hearing_parse_turns_v2: one output file per 50 hearings in data/hearing_v2/.
Usage: python3 scripts/hearing_v2_run.py PART_FILE [more...]"""
import gzip, json, csv, sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hearing_parse_turns_v2 as v2
OUT = Path('data/hearing_v2'); OUT.mkdir(parents=True, exist_ok=True)
for p in sys.argv[1:]:
    tag = Path(p).name.split('.')[0]; batch, b = [], 0
    def flush(batch, b):
        f = OUT / f'{tag}_{b:03d}.csv.gz'
        if f.exists(): return
        rows = [r for h in batch for r in v2.parse(h)]
        tmp = str(f) + '.tmp'
        with gzip.open(tmp, 'wt', newline='') as fh:
            if rows:
                w = csv.DictWriter(fh, list(rows[0].keys())); w.writeheader(); w.writerows(rows)
        os.replace(tmp, f); print(tag, b, len(batch), len(rows), flush=True)
    for line in gzip.open(p, 'rt'):
        if (OUT / f'{tag}_{b:03d}.csv.gz').exists():
            batch.append(None)
        else:
            batch.append(json.loads(line))
        if len(batch) == 50:
            if batch[0] is not None: flush(batch, b)
            batch, b = [], b + 1
    if batch and batch[0] is not None: flush(batch, b)
print('DONE', flush=True)
