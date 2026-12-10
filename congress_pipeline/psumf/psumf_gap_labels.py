#!/usr/bin/env python3
"""Labels for the PSUMF UCSB gap units (Dec 10 2026) and the filled 102-column file.

Usage: python3 psumf_gap_labels.py RESULTS_DIR GAPDIR TAGS
  RESULTS_DIR  apg_<luna|gemini|grok>_<tri|8item>.jsonl and apg_opus_tri.jsonl (Mac run psumf_gap_batch.py; Opus on
               split3 AND one_rel, TB_ONE=1); same for apc when that run exists
  GAPDIR       psumf_ucsb_gap_build.py output (gap_csumf.csv.gz, gap_sidecar.csv.gz)
  TAGS         comma list, e.g. apg or apg,apc
Uses scripts/frus_pres_labels.build (same ensemble rules as every other new-media file: 2-of-3 else irrelevant, 8 items
at least 2 of 3; tb_tri_class = Opus label wherever Opus answered) with run date 2026-12-10, then scripts/fill_labels.py.
Writes GAPDIR/Presidents_public_gap_crises_wide.csv.gz (+ _labels_sidecar, _fill_log.json, _not_coded) and
GAPDIR/gap_labels.csv.gz."""
import os, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'scripts'))
import frus_pres_labels as F

F.RUN_DATE = '2026-12-10'
res, gap, tags = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3].split(',')
L = F.build(res, tags)
L.to_csv(gap / 'gap_labels.csv.gz', index=False, compression={'method': 'gzip', 'mtime': 0})
print(len(L), 'units;', L.split_kind.value_counts().to_dict(), '; opus', int((L.tb_tri_class != '').sum()), '; grok_pending', int((L.grok_pending == '1').sum()))
subprocess.run([sys.executable, str(HERE.parent / 'scripts' / 'fill_labels.py'), str(gap / 'gap_csumf.csv.gz'), str(gap / 'gap_sidecar.csv.gz'),
                str(gap / 'Presidents_public_gap_crises_wide'), str(gap / 'gap_labels.csv.gz')], check=True)
