"""Merge the Cuban Missile Crisis all-media coding (2026-12-06) with the earlier-coded CMC pilot rows, verify quotes,
resolve ICPSR, collapse to lawmaker x medium, and compare media. Scope: statements dated 1962-07-18 .. 1962-10-31.

Inputs : /home/user/cmc_full/out/*_positions.jsonl, *_sentiment.jsonl (coders, brief cmc_full_brief.md)
         /home/user/cmc_full/chunks/*.txt (source texts for quote checks)
         cmc_pilot/cmc_merged_lawmaker_positions.csv (FRUS, CQ, hrg-1962-for-0008, hrg-1962-ash-0035, SFRC exec
         sessions 1962, 1 NYT article, roll calls), cmc_pilot/cmc_merged_sentiment_log.csv
Outputs (OUT dir):
  cmc_full_positions.csv        one row per lawmaker x document (all media, incl. unresolved names)
  cmc_full_sentiment.csv        sentiment rows (new media + FRUS/CQ sentiment from the pilot)
  cmc_full_lawmaker_medium.csv  one row per ICPSR x medium (modal non-unclear stance; tie = mixed)
  cmc_full_lawmaker_wide.csv    one row per ICPSR: stance in each medium + votes
  cmc_full_tables.json          comparison numbers used in the write-up
Usage: python3 scripts/cmc_full_merge.py OUT_DIR
"""
import glob, json, re, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp.ids import match_name, members

PILOT = Path('/mnt/project-files/cmc_pilot')
W = Path('/home/user/cmc_full')
END = '1962-10-31'
CAT2 = {'favors_stronger_force': 'hawk', 'critical_admin_too_weak': 'hawk', 'favors_force_as_taken': 'supports_admin',
        'supports_admin_unspecified': 'supports_admin', 'favors_force_conditional': 'supports_admin',
        'opposes_force_prefers_diplomacy': 'dove', 'critical_admin_too_aggressive': 'dove', 'no_clear_position': 'unclear'}
SCORE = {'hawk': 1, 'supports_admin': 0, 'dove': -1}
# medium groups for the comparison
GROUP = {'TAPE': 'private_white_house', 'ARCHIVE_MEMO': 'private_white_house', 'FRUS': 'private_white_house',
         'HEARING': 'closed_committee', 'EXEC': 'closed_committee', 'CR': 'public', 'NEWS': 'public', 'CQ': 'public'}

def canon(s):
    s = str(s).replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"').replace('—', '-').replace('–', '-')
    return re.sub(r'\s+', ' ', s).strip().lower()

def docs_from_chunks():
    D = {}
    for f in glob.glob(str(W / 'chunks' / '*.txt')):
        t = Path(f).read_text()
        for m in re.finditer(r'===== DOC \| (.*?) =====\n(.*?)\n===== END DOC =====', t, re.S):
            did = re.search(r'doc_id=([^ |]+)', m.group(1)).group(1)
            D[did] = canon(re.sub(r'\n', ' ', m.group(2)))
    return D

def norm_name(n):
    n = str(n)
    if ',' in n:  # "KEATING, Kenneth Barnard" -> "Kenneth Keating"
        sur, giv = n.split(',', 1)
        n = f"{giv.strip().split(' ')[0]} {sur.strip().title()}"
    return re.sub(r'\b(Sen|Rep|Senator|Representative|Mr|Mrs)\.?\s+', '', n).strip()

def main(out):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    D = docs_from_chunks()
    P = pd.concat([pd.read_json(f, lines=True, dtype=False).assign(chunk=Path(f).name.split('_')[0])
                   for f in sorted(glob.glob(str(W / 'out' / '*_positions.jsonl')))], ignore_index=True)
    S = pd.concat([pd.read_json(f, lines=True, dtype=False).assign(chunk=Path(f).name.split('_')[0])
                   for f in sorted(glob.glob(str(W / 'out' / '*_sentiment.jsonl')))], ignore_index=True)
    for X in (P, S):
        X['quote_verified'] = [canon(q) in D.get(d, '') if isinstance(q, str) and q.strip() else False
                               for q, d in zip(X.quote, X.doc_id)]
        X['source_pass'] = 'cmc_full_2026-12-06'
    # ICPSR
    P['icpsr'] = P.icpsr.astype(str).str.replace(r'\.0$', '', regex=True).replace({'nan': '', 'None': ''})
    mm, ic = [], []
    for r in P.itertuples():
        if r.icpsr and r.icpsr.isdigit():
            ic.append(r.icpsr); mm.append('cr_header'); continue
        if 'UNIDENTIFIED' in str(r.lawmaker).upper() or not str(r.lawmaker).strip():
            ic.append(''); mm.append('unidentified'); continue
        m = match_name(norm_name(r.lawmaker), r.date if re.match(r'\d{4}-\d\d-\d\d', str(r.date)) else '1962-10-01',
                       state=r.state if isinstance(r.state, str) and len(r.state) == 2 else None,
                       chamber=r.chamber if r.chamber in ('Senate', 'House') else None)
        ic.append(str(m.get('icpsr', ''))); mm.append(m.get('match_method', 'none'))
    P['icpsr'] = ic; P['match_method'] = mm
    P['stance'] = P.position_category.map(CAT2).fillna(P.force_stance)
    P['stance_mismatch'] = P.stance != P.force_stance
    # earlier-coded pilot rows
    O = pd.read_csv(PILOT / 'cmc_merged_lawmaker_positions.csv', dtype=str)
    fam = {'frus': 'FRUS', 'cq': 'CQ', 'newspaper': 'NEWS', 'rollcall': 'VOTE'}
    O['medium'] = O.source_family.map(fam)
    O.loc[O.source_id.isin(['hrg-1962-for-0008', 'hrg-1962-ash-0035']), 'medium'] = 'HEARING'
    O.loc[O.source_id == 'sfrc-exec-1962-cuba', 'medium'] = 'EXEC'
    O = O.rename(columns={'source_id': 'doc_id', 'source_title': 'doc_title'})
    O['source_pass'] = 'cmc_pilot_2026-12-05'
    O['quote_verified'] = O.quote_verified.map({'True': True, 'False': False})
    keep = ['medium', 'doc_id', 'doc_title', 'lawmaker', 'icpsr', 'party', 'state', 'chamber', 'date', 'contact_type', 'stance',
            'position_category', 'quote', 'summary', 'uncertain', 'uncertainty_note', 'quote_verified', 'match_method', 'source_pass']
    ALL = pd.concat([P.reindex(columns=keep + ['chunk', 'stance_mismatch']), O.reindex(columns=keep)], ignore_index=True)
    ALL['icpsr'] = ALL.icpsr.fillna('').astype(str).str.replace(r'\.0$', '', regex=True)
    ALL['in_scope'] = (ALL.date.fillna('') >= '1962-07-18') & (ALL.date.fillna('') <= END)
    # party/state/chamber from Voteview (coder labels vary: 'Republican', 'Democrat', ...)
    _M = members(); _M = _M[_M.congress == 87].drop_duplicates('icpsr'); _M['icpsr'] = _M.icpsr.astype(int).astype(str)
    _I = _M.set_index('icpsr')
    _k = ALL.icpsr.isin(_I.index)
    ALL.loc[_k, 'party'] = ALL.loc[_k, 'icpsr'].map(_I.party)
    ALL.loc[_k, 'state'] = ALL.loc[_k, 'icpsr'].map(_I.state_abbrev)
    ALL.loc[_k, 'chamber'] = ALL.loc[_k, 'icpsr'].map(_I.chamber)
    ALL['group'] = ALL.medium.map(GROUP).fillna('vote')
    ALL['phase'] = ALL.date.fillna('').map(lambda d: 'oct16_31' if d >= '1962-10-16' else 'pre_oct16')
    # roll calls: no votes on the Cuba resolution came from members who found it too weak (NYT 27 Sep; CR); recode
    v = (ALL.medium == 'VOTE') & ALL.doc_title.str.contains('S.J.Res. 230', na=False) & ~ALL.doc_title.str.contains('recommit', na=False) \
        & (ALL.position_category == 'voted_against_force')
    ALL.loc[v, 'stance'] = 'hawk'; ALL.loc[v, 'uncertainty_note'] = 'voted no on S.J.Res. 230 because it was too weak (NYT 27 Sep 1962, CR); recoded hawk 2026-12-06'
    # Wording-fight rule (Michael, 2026-12-06, decision card): code the direction of the change a lawmaker proposes or
    # argues for, relative to the administration-cleared draft. Contested amendments (put to a vote or reserved for the
    # floor) are the primary signal; consensus edits adopted without division ('offensive' dropped, 'whatever means may be
    # necessary') only break ties. Defending the draft = supports_admin whatever the rationale. Applied to both records of
    # the Sep 19 1962 SFRC/SASC mark-up of S.J.Res. 230.
    WF = {'52': 'supports_admin', '1329': 'supports_admin', '1569': 'hawk', '1721': 'supports_admin', '2636': 'hawk',
          '2987': 'supports_admin', '3658': 'supports_admin', '3704': 'dove', '4382': 'supports_admin', '4728': 'hawk',
          '4851': 'hawk', '5767': 'dove', '5967': 'supports_admin', '8138': 'hawk', '8185': 'supports_admin',
          '8764': 'supports_admin', '8883': 'hawk', '9141': 'hawk', '99369': 'hawk'}
    WF_NOTE = {'5767': 'proposed narrowing (b) with "seriously" and (a) to "extending its control", though he also urged US forces if a government were about to fall',
               '1721': 'defended the force qualifier (against broadening) for self-determination reasons; coded as defending the draft',
               '2987': 'defended the force qualifier (against broadening); coded as defending the draft',
               '8138': 'pushed "by whatever means may be necessary" (adopted) and opposed Long\'s narrowing',
               '9141': 'argued for dropping "offensive" (adopted); no stated position on the Jackson amendment'}
    sep19 = (ALL.doc_id == 'hrg-1962-sas-0063') | ((ALL.doc_id == 'sfrc-exec-1962-cuba') & (ALL.date == '1962-09-19'))
    ALL['stance_orig'] = ALL.stance
    ALL['stance_rule'] = ''
    k = sep19 & ALL.icpsr.isin(list(WF))
    ALL.loc[k, 'stance'] = ALL.loc[k, 'icpsr'].map(WF)
    ALL.loc[k, 'stance_rule'] = 'wording_fight_direction_2026-12-06'
    for ic, note in WF_NOTE.items():
        m = k & (ALL.icpsr == ic)
        ALL.loc[m, 'uncertainty_note'] = (ALL.loc[m, 'uncertainty_note'].fillna('') + ' | wording rule: ' + note).str.lstrip(' |')
        ALL.loc[m & (ic == '5767'), 'uncertain'] = True
    assert k.sum() == sep19.sum(), (k.sum(), sep19.sum())
    ALL.to_csv(out / 'cmc_full_positions.csv', index=False)
    # sentiment: new + pilot
    OS = pd.read_csv(PILOT / 'cmc_merged_sentiment_log.csv', dtype=str)
    OS['medium'] = OS.get('source_family', pd.Series(dtype=str)).map({'frus': 'FRUS', 'cq': 'CQ', 'newspaper': 'NEWS', 'hearing': 'HEARING'})
    OS.loc[OS.source_id == 'sfrc-exec-1962-cuba', 'medium'] = 'EXEC'
    assert OS.medium.notna().all(), OS[OS.medium.isna()].source_family.unique()
    OS = OS.rename(columns={'source_id': 'doc_id', 'source_title': 'doc_title'})
    SS = pd.concat([S, OS], ignore_index=True)
    SS = SS[(SS.date.fillna('') >= '1962-07-18') & (SS.date.fillna('') <= END)]
    SS.to_csv(out / 'cmc_full_sentiment.csv', index=False)
    # lawmaker x medium (statements only, in scope, resolved ICPSR)
    st = ALL[ALL.in_scope & (ALL.medium != 'VOTE') & ALL.icpsr.str.fullmatch(r'\d+')]
    def modal(s):
        s = [x for x in s if x in SCORE]
        if not s: return 'unclear'
        vc = pd.Series(s).value_counts()
        return vc.index[0] if (len(vc) == 1 or vc.iloc[0] > vc.iloc[1]) else 'mixed'
    LM = st.groupby(['icpsr', 'medium']).agg(stance=('stance', modal), n_rows=('stance', 'size'),
                                             n_hawk=('stance', lambda s: (s == 'hawk').sum()),
                                             n_support=('stance', lambda s: (s == 'supports_admin').sum()),
                                             n_dove=('stance', lambda s: (s == 'dove').sum()),
                                             first=('date', 'min'), last=('date', 'max')).reset_index()
    LG = st.groupby(['icpsr', 'group']).agg(stance=('stance', modal), n_rows=('stance', 'size')).reset_index()
    M = members(); M = M[M.congress == 87].drop_duplicates('icpsr')
    M['icpsr'] = M.icpsr.astype(int).astype(str)
    info = M.set_index('icpsr')[['display', 'party', 'state_abbrev', 'chamber']]
    LM = LM.join(info, on='icpsr'); LM.to_csv(out / 'cmc_full_lawmaker_medium.csv', index=False)
    wide = LM.pivot(index='icpsr', columns='medium', values='stance')
    wideg = LG.pivot(index='icpsr', columns='group', values='stance').add_prefix('grp_')
    votes = ALL[ALL.medium == 'VOTE'].copy()
    votes['vote'] = votes.doc_title.map(lambda t: 'v_recommit_broomfield' if 'recommit' in str(t) else
                                        ('v_cuba_res' if 'S.J.Res. 230' in str(t) else 'v_callup'))
    vw = votes.pivot_table(index='icpsr', columns='vote', values='position_category', aggfunc='first')
    WIDE = wide.join(wideg, how='left').join(vw, how='left').join(info, how='left').reset_index()
    leaders = set(ALL[ALL.medium.isin(['TAPE', 'ARCHIVE_MEMO'])].icpsr) - {''}
    WIDE['white_house_leader'] = WIDE.icpsr.isin(leaders)
    WIDE.to_csv(out / 'cmc_full_lawmaker_wide.csv', index=False)
    # comparison numbers
    T = {}
    T['rows_by_medium'] = ALL[ALL.in_scope].groupby('medium').size().to_dict()
    T['quote_verified_new'] = {k: [int(v.sum()), int(len(v))] for k, v in P.groupby('chunk').quote_verified}
    T['unresolved_new'] = P[~P.match_method.isin(['cr_header', 'surname_unique', 'surname+state', 'exact'])].groupby('match_method').size().to_dict()
    T['lawmakers_by_medium'] = LM.groupby('medium').icpsr.nunique().to_dict()
    T['stance_by_medium'] = {m: g.stance.value_counts().to_dict() for m, g in LM.groupby('medium')}
    T['stance_by_group'] = {m: g.stance.value_counts().to_dict() for m, g in LG.groupby('group')}
    # pairwise agreement among lawmakers coded in both media (definite stances only)
    pairs = {}
    meds = [m for m in ['FRUS', 'TAPE', 'HEARING', 'EXEC', 'CR', 'NEWS', 'CQ'] if m in wide.columns]
    for i, a in enumerate(meds):
        for b in meds[i + 1:]:
            x = wide[[a, b]].dropna()
            x = x[x[a].isin(SCORE) & x[b].isin(SCORE)]
            if len(x) == 0: continue
            pairs[f'{a}~{b}'] = dict(n=int(len(x)), same=round(float((x[a] == x[b]).mean()), 3),
                                    mean_diff=round(float((x[a].map(SCORE) - x[b].map(SCORE)).mean()), 3))
    T['pairwise'] = pairs
    gp = {}
    gw = LG.pivot(index='icpsr', columns='group', values='stance')
    for a, b in [('private_white_house', 'public'), ('closed_committee', 'public'), ('private_white_house', 'closed_committee')]:
        if a in gw and b in gw:
            x = gw[[a, b]].dropna(); x = x[x[a].isin(SCORE) & x[b].isin(SCORE)]
            gp[f'{a}~{b}'] = dict(n=int(len(x)), same=round(float((x[a] == x[b]).mean()), 3) if len(x) else None,
                                 mean_diff=round(float((x[a].map(SCORE) - x[b].map(SCORE)).mean()), 3) if len(x) else None,
                                 lawmakers=sorted(info.reindex(x.index).display.fillna('').tolist()))
    T['group_pairs'] = gp
    # phase
    ph = st[st.stance.isin(SCORE)].groupby(['phase', 'group']).stance.value_counts().unstack(fill_value=0)
    T['phase_group'] = {f'{k[0]}|{k[1]}': v for k, v in ph.to_dict('index').items()}
    # speech hawks vs votes
    cr = wide['CR'] if 'CR' in wide else pd.Series(dtype=str)
    vv = vw.reindex(cr.index)
    T['cr_vs_cuba_res_vote'] = pd.crosstab(cr, vv.get('v_cuba_res')).to_dict() if 'v_cuba_res' in vv else {}
    T['cr_vs_recommit_vote'] = pd.crosstab(cr, vv.get('v_recommit_broomfield')).to_dict() if 'v_recommit_broomfield' in vv else {}
    T['sentiment_by_medium'] = {m: g.direction.value_counts().to_dict() for m, g in SS.groupby('medium')}
    T['leaders'] = sorted(info.reindex(list(leaders)).display.fillna('').tolist())
    json.dump(T, open(out / 'cmc_full_tables.json', 'w'), indent=1, default=str)
    print(json.dumps({k: T[k] for k in ['rows_by_medium', 'quote_verified_new', 'unresolved_new', 'lawmakers_by_medium', 'stance_by_medium', 'stance_by_group']}, indent=0, default=str))

if __name__ == '__main__':
    main(sys.argv[1])
