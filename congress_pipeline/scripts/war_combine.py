#!/usr/bin/env python3
"""Combine the step-1 and step-2 war statement files into ONE war file.

Usage:
  war_combine.py OUTDIR

Environment (defaults are the container layout made by setup_paths.sh):
  W1   step-1 war file (102 cols)           $SB/war_all/war_csumf.csv
  S1   step-1 sidecar                       $SB/war_all/war_sidecar.csv
  F1   step-1 crisis-screen flags           $SB/war_all/war_crisis_screen_flags.csv.gz
  W2   step-2 war-year hearing file         $SB/war_s2/warh_csumf.csv.gz
  S2   step-2 sidecar                       $SB/war_s2/warh_sidecar.csv.gz
  K2   step-2 screened kit dir (coded units) $SB/svc/k2/war2_kit_v2
  R2   step-2 hearing relevance             $SB/war_s2/war_hearing_relevance_step2.csv
  SVC  service-date flags (speech_id)       $SB/svc/flag_all.csv

Rules (same as the crisis file):
  1. Step 1: drop hearing rows whose hearing is outside the crisis screen
     (crisis_screen_keep == 0: peripheral / not congressional).
  2. Step 2: keep only units in the screened step-2 kit (the 118,156 coded units).
  3. Drop rows flagged by service_check.py (lawmaker not in Congress that day).
  4. FLAG (not drop) copies within a war: same war, speaker, date and first 200
     normalised characters of text (mostly turns printed twice in one hearing,
     or a prepared statement and its oral reading); the longest version, then
     step 1, is the original. Sidecar column copy_within_war; medium_dedupe.py
     gives the same keep flag for all six master files.
Dropped rows are written to war_combined_excluded.csv.gz with a reason, so
nothing is lost. Outputs: war_csumf_all.csv.gz (102 cols), war_sidecar_all.csv.gz
(sidecar + step, crisis_screen_keep, hearing_relevance), counts csv, log json.
"""
import glob, json, os, re, sys
import pandas as pd

SB = os.environ.get('SB', '/home/user/sb')
P = dict(
    W1=f'{SB}/war_all/war_csumf.csv', S1=f'{SB}/war_all/war_sidecar.csv',
    F1=f'{SB}/war_all/war_crisis_screen_flags.csv.gz',
    W2=f'{SB}/war_s2/warh_csumf.csv.gz', S2=f'{SB}/war_s2/warh_sidecar.csv.gz',
    K2=f'{SB}/svc/k2/war2_kit_v2', R2=f'{SB}/war_s2/war_hearing_relevance_step2.csv',
    SVC=f'{SB}/svc/flag_all.csv')
P = {k: os.environ.get(k, v) for k, v in P.items()}
WARS = ['wwi', 'wwii', 'korea', 'vietnam', 'gulf', 'afghanistan', 'iraq']


def rd(p, **kw):
    return pd.read_csv(p, dtype=str, keep_default_na=False, low_memory=False, **kw)


def norm(t):
    return re.sub(r'[^a-z0-9]+', ' ', str(t).lower()).strip()[:200]


def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    W1, S1, W2, S2 = rd(P['W1']), rd(P['S1']), rd(P['W2']), rd(P['S2'])
    cols = list(W1.columns)
    assert list(W2.columns) == cols, 'step-1 and step-2 columns differ'
    S1 = S1[S1.uid.isin(set(W1.uid))]          # 242 CQ sidecar rows never made the file
    S1 = S1.set_index('uid').loc[W1.uid].reset_index()
    assert (S2.uid.values == W2.uid.values).all()
    assert not set(W1.uid) & set(W2.uid), 'uid clash between steps'

    F1 = rd(P['F1'])[['uid', 'crisis_screen_keep', 'hearing_relevance']]
    S1 = S1.merge(F1, on='uid', how='left')
    S1['crisis_screen_keep'] = S1.crisis_screen_keep.replace('', '1')  # non-hearing rows pass
    S1['step'] = '1'

    kit = set(pd.concat([rd(f, usecols=['speech_id']) for f in
                         glob.glob(f"{P['K2']}/warh_corpus_*_first.csv.gz")]).speech_id)
    R2 = rd(P['R2'])[['hearing_id', 'war', 'relevance']].drop_duplicates(['hearing_id', 'war'])
    S2 = S2.merge(R2.rename(columns={'hearing_id': 'doc_id', 'relevance': 'hearing_relevance'}),
                  on=['doc_id', 'war'], how='left')
    S2['crisis_screen_keep'] = S2.uid.isin(kit).map({True: '1', False: '0'})
    S2['step'] = '2'

    W = pd.concat([W1, W2], ignore_index=True)
    S = pd.concat([S1, S2], ignore_index=True)
    assert (W.uid.values == S.uid.values).all()

    svc = set(rd(P['SVC']).speech_id)
    reason = pd.Series('', index=W.index)
    reason[(S.step == '1') & (S.crisis_screen_keep == '0')] = 'step1 hearing outside crisis screen'
    reason[(S.step == '2') & (S.crisis_screen_keep == '0')] = 'step2 not in screened kit'
    svc_hit = W.uid.isin(svc) | S.unit.isin(svc)
    reason[(reason == '') & svc_hit] = 'service date (not in Congress)'

    spk = W.icpsr.where(W.icpsr != '', W.speaker_id).where(lambda s: s != '', W.lawmaker)
    key = S.war + '|' + spk + '|' + W.date + '|' + W.text.map(norm)
    live = reason == ''
    # copies: same war, speaker, date, opening 200 chars. Keep the longest
    # version (prepared statement over its oral summary), then step 1, then file order.
    rank = pd.DataFrame({'k': key, 'len': -W.text.str.len(), 'step': S.step,
                         'i': range(len(W))})[live].sort_values(['k', 'len', 'step', 'i'])
    dup_idx = rank.index[rank.k.duplicated(keep='first')]
    # Copies are FLAGGED, not dropped (Dec 8: all six master files keep rows and
    # carry a keep flag from medium_dedupe.py). Sidecar column copy_within_war=1.
    S['copy_within_war'] = 0
    S.loc[dup_idx, 'copy_within_war'] = 1
    n_copies = len(dup_idx)
    # cross-step copies dated differently (diagnostic only, not dropped)
    k_nodate = S.war + '|' + spk + '|' + W.text.map(norm)
    live = reason == ''
    s1keys = set(k_nodate[live & (S.step == '1')])
    xstep_nodate = int((live & (S.step == '2') & k_nodate.isin(s1keys)).sum())

    X = pd.DataFrame({'uid': W.uid, 'war': S.war, 'step': S.step, 'source': S.source,
                      'document_type': W.document_type, 'reason': reason})[reason != '']
    keep = reason == ''
    Wk, Sk = W[keep].copy(), S[keep].copy()
    order = pd.DataFrame({'w': Sk.war.map({w: i for i, w in enumerate(WARS)}),
                          'd': Wk.date, 'u': Wk.uid}).sort_values(['w', 'd', 'u']).index
    Wk, Sk = Wk.loc[order], Sk.loc[order]

    Wk[cols].to_csv(f'{outdir}/war_csumf_all.csv.gz', index=False)
    Sk.to_csv(f'{outdir}/war_sidecar_all.csv.gz', index=False)
    X.to_csv(f'{outdir}/war_combined_excluded.csv.gz', index=False)

    cnt = (Sk.assign(n=1).pivot_table(index='war', columns='source', values='n',
                                      aggfunc='sum', fill_value=0).reindex(WARS))
    cnt['total'] = cnt.sum(axis=1)
    cnt.loc['all'] = cnt.sum()
    cnt.to_csv(f'{outdir}/war_combined_counts.csv')
    bystep = Sk.groupby(['war', 'step']).size().unstack(fill_value=0).reindex(WARS)
    log = dict(inputs=P, rows_step1=len(W1), rows_step2=len(W2), rows_out=int(keep.sum()),
               dropped=X.reason.value_counts().to_dict(),
               dropped_by_step={f'{a}|{b}': int(n) for (a, b), n in X.groupby(['step', 'reason']).size().items()},
               copies_flagged=int(n_copies),
               cross_step_same_text_diff_date_kept=xstep_nodate,
               uid_unique=bool(Wk.uid.is_unique),
               by_war_step=bystep.to_dict(orient='index'))
    json.dump(log, open(f'{outdir}/war_combined_log.json', 'w'), indent=1, default=str)
    print(json.dumps({k: v for k, v in log.items() if k != 'inputs'}, indent=1, default=str))
    print(cnt)


if __name__ == '__main__':
    main(sys.argv[1])
