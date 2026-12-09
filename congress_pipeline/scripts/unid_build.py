"""Coding kit for the unidentified hearing turns (2026-12-09).

Michael typed "OK code unidentified hearing turns $15" (Dec 9 08:50 UTC). The 4,272 turns in
masters/NewMedia_{crises,wars}_wide_not_coded.csv.gz were never coded: the hearing parser could not tie the speaker
label to one lawmaker ("The Chairman" with no presiding line, surnames shared by two sitting members, OCR-garbled
names). unid_resolve.py tied 194 of them to a member through the committee rosters; the rest keep blank member columns
and speaker_id 'hearing_label:<label>', as the CR masters keep their unidentified speakers.

The models never see the speaker (the 'first' prompts show crisis, date, document type, hearing title, the previous
turn and the statement), so resolved and unresolved turns are coded the same way, with the SAME prompts as the runs
already done: crisis 'first' (all_first, full run) and war 'first' (war_<war>_first, warh_<war>_first).

Inputs: the two not_coded masters, unid_resolve.py output (UNID), the build sidecars (prev_context, doc_title, source,
names_war, in_crisis_file): crises /home/user/sb/full24/all_sidecar.csv, wars /home/user/sb/war_all/war_sidecar.csv.
Writes OUTDIR/
  unid_crises_wide.csv.gz, unid_wars_wide.csv.gz   102-column rows, member columns filled for resolved speakers
  unid_corpus_first.csv                            crisis corpus, all_build.write layout (run unid_first, tag uf)
  warn_corpus_<war>_first.csv                      war corpora, war_build.write layout (+ names_war, in_crisis_file;
                                                   runs warn_<war>_first, tags z<W>f)
  unid_build_log.json
Usage: python3 scripts/unid_build.py OUTDIR [UNID_RESOLVED_CSV]
"""
import csv, json, sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from csumf_lookups import Lookups, C4, congress_of

PF = Path('/mnt/project-files/congress_pipeline')
MASTERS = PF / 'statements_csumf/masters'
SIDE = {'crises': Path('/home/user/sb/full24/all_sidecar.csv'), 'wars': Path('/home/user/sb/war_all/war_sidecar.csv')}
UNID = Path('/home/user/sb/unid/unid_resolved.csv')
CORPUS_COLS = ['speech_id', 'date', 'chamber', 'lastname', 'firstname', 'party', 'state', 'speakerid', 'crisis_id',
               'crisis_name', 'start_date', 'end_date', 'document_type', 'text', 'prev_context', 'target', 'doc_title',
               'lawmaker', 'source']
WAR_EXTRA = ['names_war', 'in_crisis_file']
WARS = ['wwi', 'wwii', 'korea', 'vietnam', 'gulf', 'afghanistan', 'iraq']
KW = dict(index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')


def party_of(code):
    """CSUMF rule (100 D, 200 R, else I); HSall stores some codes as '100.0' / '200.0' (the F1 bug)."""
    try: c = int(float(code))
    except (TypeError, ValueError): return ''
    return {100: 'D', 200: 'R'}.get(c, 'I')


def display(bioname):
    bn = bioname.split(',')
    return f"{bn[1].strip().title() if len(bn) > 1 else ''} {bn[0].strip().title()}".strip()


def fill_members(W, res, L, log, name):
    """Member columns for the turns unid_resolve.py tied to one icpsr (person() on the turn's date and chamber)."""
    hs = L.hs.set_index(['congress', 'icpsr'])
    n = dict(resolved=0, filled=0, not_in_voteview=0, delegate=0, party_fixed=0)
    for i, r in W.iterrows():
        x = res.get(r['uid'])
        if x is None: continue
        n['resolved'] += 1
        ic = int(float(x))
        out, note = L.person(ic, r['date'], r['chamber'])
        if out is None:
            n['not_in_voteview'] += 1; continue
        if out.pop('_delegate', False): n['delegate'] += 1
        # party straight from Voteview's code for that Congress (person() maps '100.0' to 'I')
        cg, code = congress_of(r['date']), None
        for k in (cg, cg - 1, cg + 1):
            if (k, ic) in hs.index:
                code = hs.loc[(k, ic)].party_code
                code = code.iloc[0] if hasattr(code, 'iloc') else code
                break
        p = party_of(code)
        if p and p != out['party']: n['party_fixed'] += 1; out['party'] = p
        for c in ['bioname', 'icpsr', 'state', 'district', 'party', 'chamber', 'fp_elite', 'leadership'] + C4:
            W.at[i, c] = str(out[c])
        W.at[i, 'speaker_id'] = f'icpsr:{ic}'
        W.at[i, 'lawmaker'] = display(out['bioname'])
        n['filled'] += 1
    log[f'{name}_members'] = n


def main(outdir, unid=UNID):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    L = Lookups()
    R = pd.read_csv(unid, dtype=str, keep_default_na=False)
    res = {r.uid: r.icpsr for r in R.itertuples() if r.method != 'unresolved' and r.icpsr}
    log = dict(resolved_in_unid_file=len(res), methods=R.method.value_counts().to_dict())
    for name in ('crises', 'wars'):
        W = pd.read_csv(MASTERS / f'NewMedia_{name}_wide_not_coded.csv.gz', dtype=str, keep_default_na=False)
        cols = list(W.columns)
        fill_members(W, res, L, log, name)
        W[cols].to_csv(out / f'unid_{name}_wide.csv.gz', **{k: v for k, v in KW.items() if k != 'quoting'})
        S = pd.read_csv(SIDE[name], dtype=str, keep_default_na=False)
        S = S[S.uid.isin(set(W.uid))].drop_duplicates('uid').set_index('uid')
        miss = sorted(set(W.uid) - set(S.index))
        log[f'{name}_rows'] = len(W); log[f'{name}_no_sidecar'] = len(miss)
        if miss: raise SystemExit(f'{name}: {len(miss)} rows without a sidecar entry, e.g. {miss[:3]}')
        if (S.reindex(W.uid).family != 'first').any(): raise SystemExit(f'{name}: non-first family rows')
        rows = []
        for r in W.to_dict('records'):
            s = S.loc[r['uid']]
            bn = (r.get('bioname') or '').split(',')
            d = dict(speech_id=s['unit'] or r['uid'], date=r['date'], chamber=r['chamber'], lastname=bn[0],
                     firstname=bn[1].strip() if len(bn) > 1 else '', party=r['party'], state=r['state'],
                     speakerid=r['icpsr'], crisis_id=r['uid'].split(':', 1)[0] if name == 'wars' else r['crisis_id'],
                     crisis_name=r['crisis_name'], start_date=r['start_date'], end_date=r['end_date'],
                     document_type=r['document_type'], text=r['text'], prev_context=s['prev_context'], target='',
                     doc_title=s['doc_title'], lawmaker=r['lawmaker'], source=s['source'])
            if name == 'wars':
                d.update(names_war=s['names_war'], in_crisis_file=s['in_crisis_file'])
            rows.append(d)
        C = pd.DataFrame(rows)
        if C.speech_id.duplicated().any(): raise SystemExit(f'{name}: duplicate speech_id')
        if name == 'crises':
            C[CORPUS_COLS].to_csv(out / 'unid_corpus_first.csv', **KW)
            log['corpus'] = {'unid_first': dict(units=len(C), chars=int(C.text.str.len().sum()),
                                                resolved=int((C.speakerid != '').sum()))}
        else:
            for w in WARS:
                c = C[C.crisis_id == w]
                if not len(c): continue
                c[CORPUS_COLS + WAR_EXTRA].to_csv(out / f'warn_corpus_{w}_first.csv', **KW)
                log['corpus'][f'warn_{w}_first'] = dict(units=len(c), chars=int(c.text.str.len().sum()),
                                                        resolved=int((c.speakerid != '').sum()),
                                                        names_war=int(c.names_war.astype(int).sum()))
    json.dump(log, open(out / 'unid_build_log.json', 'w'), indent=1)
    print(json.dumps(log, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], *(sys.argv[2:3]))
