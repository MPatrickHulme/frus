"""Write {tag}_ensemble_tri.jsonl from the three models' tri labels (CSUMF rule: 2-of-3 majority, else irrelevant),
only for tags where all three models have results. Opus split tiebreak not applied (pending).
Usage: python3 ensemble_labels.py RESULTS_DIR TAG [TAG ...]"""
import json, sys, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import full_prelim_css as F
from statements_tiebreak import ens


def main(res, tags):
    res = Path(res)
    for t in tags:
        L = {m: F.labels(res / f'{t}_{m}_tri.jsonl') for m in ('luna', 'gemini', 'grok')}
        if not all(L.values()): print(t, 'missing', [m for m in L if not L[m]]); continue
        ids = set(L['grok'])   # only units Grok has answered (the rest of Grok is pending)
        c = collections.Counter()
        with open(res / f'{t}_ensemble_tri.jsonl', 'w') as fh:
            for i in sorted(ids):
                lab = [L[m].get(i, 'irrelevant') for m in L]
                e = ens(lab); c[e] += 1; c['split3'] += len(set(lab)) == 3
                fh.write(json.dumps({'speech_id': i, 'classification': e}) + '\n')
        print(t, len(ids), dict(c))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
