#!/usr/bin/env python3
"""Final CSUMF analysis datasets (2026-12-09): merge the Record, Quorum and new-media masters of one set
(crises or wars) into one full file, then write the deduplicated analysis version.

Usage:
  final_merge.py OUTDIR SET MEDIUM_ROWS INPUT [INPUT ...]
    SET          crises | wars (output names CSUMF_<SET>_full / _analysis / _dedupe_map)
    MEDIUM_ROWS  medium_rows.csv.gz from medium_dedupe.py run on the same inputs with SET=<SET>
    INPUT        102-column CSUMF files (CR_<set>_wide.csv, Quorum_<set>_wide.csv, CSUMF_NewMedia_<set>_congress*.csv.gz)
env SHORT=medium_short_proposal.csv (medium -> medium_short; default replication_statements/ next to this script)
    AFGH="Afghanistan War (2001-2021)" one name for the Afghanistan war (crisis_name) in every input

Rules (no label or text value changes):
  * the 102 columns, same order as the inputs (all inputs must match);
  * formatting harmonised: integer columns (8-item items, confidences, ensemble 8-item, human items, icpsr,
    district) written without a trailing ".0"; fp_elite written True/False; *_tri_num and ensemble_tri_num untouched;
  * appended after column 102: source_collection, source_detail, medium, medium_group, medium_short, setting, voice;
  * full file = every input row; analysis file = rows medium_dedupe keeps (keep == 1), plus n_copies (copies folded
    into the row) and also_in (source_collection of those copies); dedupe_map = every dropped row -> the row kept.
Writes OUTDIR/CSUMF_<SET>_full.csv.gz, CSUMF_<SET>_analysis.csv.gz, CSUMF_<SET>_dedupe_map.csv.gz,
CSUMF_<SET>_merge_log.json (rows by input, by source, dropped by reason, sha256 of each output).
"""
import hashlib, json, os, re, sys
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SHORT = os.environ.get('SHORT', os.path.join(HERE, '..', 'replication_statements', 'medium_short_proposal.csv'))
AFGH = os.environ.get('AFGH', 'Afghanistan War (2001-2021)')
INT_PAT = re.compile(r'(_8_(GenSupp|GrdSupp|AirSupp|NavSupp|GenOpp|GrdOpp|AirOpp|NavOpp|conf)$|_tri_conf$|^human_|^icpsr$|^district$)')
APPEND = ['source_collection', 'source_detail', 'medium', 'medium_group', 'medium_short', 'setting', 'voice']


def source_collection(corpus, doc_type):
    c = re.sub(r'_war$', '', corpus)
    d = doc_type.lower()
    if c in ('CR',) or corpus.lower().startswith('cr'):
        return 'Congressional Record'
    if corpus.lower().startswith('quorum'):
        return 'Quorum'
    if c == 'Hearings':
        if 'executive session' in d:
            return 'Committee executive sessions (SFRC Historical Series and others)'
        if 'unpublished' in d:
            return 'ProQuest unpublished hearings'
        return 'ProQuest/GPO published hearings'
    return {'CQ': 'CQ Almanac', 'Bills': 'ProQuest bills and resolutions', 'Reports': 'ProQuest committee report views',
            'FRUS': 'Foreign Relations of the United States', 'Tapes': 'Miller Center presidential recordings'}.get(c, corpus)


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main(outdir, setname, medium_rows, *inputs):
    os.makedirs(outdir, exist_ok=True)
    frames, cols, log = [], None, {'set': setname, 'inputs': {}, 'afghanistan_name': AFGH}
    for p in inputs:
        d = pd.read_csv(p, dtype=str, keep_default_na=False, low_memory=False)
        if cols is None:
            cols = list(d.columns)
        elif list(d.columns) != cols:
            sys.exit(f'{p}: columns differ from {inputs[0]}')
        log['inputs'][os.path.basename(p)] = len(d)
        frames.append(d)
    W = pd.concat(frames, ignore_index=True)
    del frames
    if not W.uid.is_unique:
        sys.exit('duplicate uid across inputs')
    # formatting only
    for c in cols:
        if INT_PAT.search(c):
            W[c] = W[c].str.replace(r'^(-?\d+)\.0+$', r'\1', regex=True)
    if 'fp_elite' in W:
        W['fp_elite'] = W.fp_elite.map(lambda v: {'true': 'True', '1': 'True', '1.0': 'True', 'false': 'False',
                                                 '0': 'False', '0.0': 'False'}.get(v.strip().lower(), v))
    afg = W.crisis_name.str.match(r'^Afghanistan War \(2001-20\d\d\)$')
    log['afghanistan_renamed'] = int((afg & (W.crisis_name != AFGH)).sum())
    W.loc[afg, 'crisis_name'] = AFGH
    # medium labels + keep flags from medium_dedupe
    M = pd.read_csv(medium_rows, dtype=str, keep_default_na=False)
    M = M[M.set == setname].drop_duplicates('uid').set_index('uid')
    miss = ~W.uid.isin(M.index)
    if miss.any():
        sys.exit(f'{int(miss.sum())} rows not in {medium_rows} (run medium_dedupe.py on the same inputs)')
    S = pd.read_csv(SHORT, dtype=str, keep_default_na=False).drop_duplicates('medium').set_index('medium').medium_short
    W['source_collection'] = [source_collection(c, t) for c, t in zip(W.corpus, W.document_type)]
    W['source_detail'] = W.uid.map(M.source_label)
    for c in ('medium', 'medium_group', 'setting', 'voice'):
        W[c] = W.uid.map(M[c])
    W['medium_short'] = W.medium.map(S).fillna('UNMAPPED')
    log['unmapped_medium_short'] = int((W.medium_short == 'UNMAPPED').sum())
    full = f'{outdir}/CSUMF_{setname}_full.csv.gz'
    W[cols + APPEND].to_csv(full, index=False)
    # analysis version
    keep = W.uid.map(M.keep) == '1'
    drop = W[~keep]
    dm = pd.DataFrame({'dropped_uid': drop.uid.values, 'kept_uid': drop.uid.map(M.dup_of).values,
                       'reason': drop.uid.map(M.reason).values, 'containment': drop.uid.map(M.containment).values,
                       'days_apart': drop.uid.map(M.days_apart).values,
                       'dropped_source': drop.source_collection.values, 'dropped_medium': drop.medium.values})
    kept_src = W.set_index('uid').source_collection
    dm['kept_source'] = dm.kept_uid.map(kept_src)
    bad = dm.kept_uid.map(lambda u: u in set(drop.uid))
    log['dup_of_points_to_dropped_row'] = int(bad.sum())
    A = W[keep].copy()
    g = dm.groupby('kept_uid')
    A['n_copies'] = A.uid.map(g.size()).fillna(0).astype(int)
    A['also_in'] = A.uid.map(g.dropped_source.agg(lambda s: ';'.join(sorted(set(s))))).fillna('')
    ana = f'{outdir}/CSUMF_{setname}_analysis.csv.gz'
    A[cols + APPEND + ['n_copies', 'also_in']].to_csv(ana, index=False)
    mp = f'{outdir}/CSUMF_{setname}_dedupe_map.csv.gz'
    dm.to_csv(mp, index=False)
    log.update(rows_full=len(W), rows_analysis=len(A), rows_dropped=len(dm),
               full_by_source=W.source_collection.value_counts().to_dict(),
               analysis_by_medium_short=A.medium_short.value_counts().to_dict(),
               dropped_by_reason=dm.reason.value_counts().to_dict(),
               dropped_by_pair=dm.groupby(['dropped_source', 'kept_source']).size().sort_values(ascending=False)
               .head(20).rename('n').reset_index().to_dict('records'),
               sha256={os.path.basename(p): sha(p) for p in (full, ana, mp)})
    json.dump(log, open(f'{outdir}/CSUMF_{setname}_merge_log.json', 'w'), indent=1, default=str)
    print(json.dumps(log, indent=1, default=str))


if __name__ == '__main__':
    main(*sys.argv[1:])
