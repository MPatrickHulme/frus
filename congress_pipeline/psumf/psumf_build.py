#!/usr/bin/env python3
"""PSUMF: Presidential Support for the Use of Military Force. Companion to CSUMF (Congress only).

One row per presidential statement x crisis (or war), in EXACTLY the column layout of the final CSUMF files
(final_20261210b): crises full 153 / analysis 152 columns, wars full 137 / analysis 136. The headers are read from
csumf_headers/ (copied from the Mac release) and the output is checked against them.

Usage: psumf_build.py OUTDIR            (env: MASTERS, SIDECARS_CRISES, SIDECARS_WARS, CRISES_V2 to override inputs;
       TB_ONE_LABELS = Opus one_rel labels; PUBLIC_EXTRA_CRISES / SIDE_EXTRA_CRISES = ':'-separated extra UCSB files
       (102 columns + _labels_sidecar) and their title sidecars, e.g. the Dec 10 gap units from psumf_ucsb_gap_build.py)

Inputs (all already coded with the CSUMF instruments; nothing is re-coded here):
  Presidents_public_{crises,wars}_wide.csv.gz   UCSB American Presidency Project units (102 cols) + _labels_sidecar (Opus)
  Presidents_private_{crises,wars}_wide.csv.gz  FRUS units naming the sitting President (102 cols) + _labels_sidecar
  all_sidecar.csv.gz / war_sidecar.csv.gz       UCSB document titles and URLs (family pres)
  CSUMF_Crises_v2.csv                           crisis end dates (CSUMF F5 rule)
  psumf_presidents.csv                          Voteview president ICPSR codes and terms (make_presidents_table.py)
  psumf_medium_crosswalk.csv                    medium / pool / priority per (corpus, document_type)

Rules (CSUMF rule names where the rule is CSUMF's own):
  P1 speaker: every row is assigned the president in office on its date (Voteview ICPSR 99886-99913). Rows whose source
     names someone else (candidates, the Vice President, a former president; UCSB files their documents under the later
     presidency) are REMOVED from both files and listed in PSUMF_<set>_excluded_not_sitting.csv (CSUMF S1 analogue).
     Identity columns: speaker_id icpsr:<n>, lawmaker = common name, bioname = Voteview bioname, state USA,
     chamber P, party from Voteview; district, fp_elite, cmte_* blank (not applicable); leadership President.
     orig_bioname keeps the source's own speaker label.
  P2 medium: crosswalk; UCSB rows get a finer medium from the document title (address, remarks, press conference or
     interview, written statement/letter/message, White House press briefing or statement, digest or pool report).
     voice: own words / third person (as CSUMF) and 'spokesperson' (press secretary, White House or NSC statements).
     setting: public (UCSB) / private (FRUS).
  CSUMF cell rules F3 (combat_status), F4 (8-item ensemble), F5 (crisis end_date), F7 (ftfy), T1 (text repair).
  Dedupe: CSUMF medium_dedupe_v4.py unchanged (copy within source; copy of higher-priority source in the same pool:
     a FRUS letter by the President that UCSB publishes is a copy of the public text), then F10 near_date_copy_1d,
     E1 empty_text, chains re-pointed; analysis = kept rows with n_copies / also_in.
  Tiebreak columns as CSUMF (final_20261210b tb_assemble.kinds): tri_split_kind (split3 = three different labels,
     one_rel = exactly one stance), opus_tri_class, ensemble_tb (Opus on split3 + one_rel), ensemble_tb3 (split3 only).
     Opus labels: the masters' sidecars (split3), TB_ONE_LABELS (one_rel, 2026-12-10), the gap files' sidecars (both).
  Flags as CSUMF: near_date_copy_3d, multi_crisis_stance, pre_trigger, date_precision; the Congress-only flags
     (junk_caption, witness_suspect, is_retweet, record_inside, cp_matches_post22_terms, icpsr_proposed, orig_icpsr,
     speaker_check, recheck_*) are present and blank.
Outputs: OUTDIR/PSUMF_<set>_{full,analysis}.csv.gz, _dedupe_map.csv.gz, _excluded_not_sitting.csv, _build_log.json."""
import hashlib, html, json, os, re, subprocess, sys, time
import numpy as np, pandas as pd
import ftfy

HERE = os.path.dirname(os.path.abspath(__file__))
PF = '/mnt/project-files/congress_pipeline/statements_csumf'
MASTERS = os.environ.get('MASTERS', f'{PF}/masters')
SIDE = {'crises': os.environ.get('SIDECARS_CRISES', f'{PF}/full_run/data/all_sidecar.csv.gz'),
        'wars': os.environ.get('SIDECARS_WARS', f'{PF}/war_run/data/war_sidecar.csv.gz')}
CRISES_V2 = os.environ.get('CRISES_V2', '/mnt/user-data/uploads/CSUMF_WARS_RELEASE/01_masters/CSUMF_Crises_v2.csv')
XWALK = os.path.join(HERE, 'psumf_medium_crosswalk.csv')
PRES = os.path.join(HERE, 'psumf_presidents.csv')
DEDUPE = os.path.join(HERE, 'csumf_code', 'medium_dedupe_v4.py')
GZ = {'method': 'gzip', 'mtime': 0}
NUM = {'support': '1.0', 'oppose': '0.0', 'mixed': '0.5'}
LABS = ['grok', 'luna', 'gemini']; IT = ['GenSupp', 'GrdSupp', 'AirSupp', 'NavSupp', 'GenOpp', 'GrdOpp', 'AirOpp', 'NavOpp']
INT_PAT = re.compile(r'(_8_(GenSupp|GrdSupp|AirSupp|NavSupp|GenOpp|GrdOpp|AirOpp|NavOpp|conf)$|_tri_conf$|^human_|^icpsr$|^district$)')
NOKEEPER = ('misdated', 'empty_text')
T0 = time.time()


def say(*a): print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


def norm_x(t):   # CSUMF F2 normalisation
    return re.sub(r'[^a-z0-9]+', ' ', re.sub(r'https?://\S+', ' ', str(t).lower())).strip()


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def header(name):
    return open(os.path.join(HERE, 'csumf_headers', f'CSUMF_{name}.header.csv')).read().strip().split(',')


# ---- P2: UCSB document title -> medium, voice (first match wins)
TITLE_RULES = [
    (r'^(Digest of Other|Checklist of White House|Pool Reports?|The Week Ahead|Nominations? (Sent|Submitted)|Appointments and Nominations|Acts Approved|Statement on Signing Order)', 'White House digest or pool report', 'third person'),
    (r'^(Press Briefing|Press Gaggle|Background (Press )?(Briefing|Call)|On-the-Record (Press )?(Briefing|Call)|White House Press|Statement by (the )?(Press Secretary|Principal Deputy|Deputy Press|NSC|National Security Council|White House|Assistant to the President)|Statement by Press Secretary|White House Statement|Readout|Statement of Administration Policy|Fact Sheet|Press Release|Memorandum for the Press)', 'White House press briefing or statement', 'spokesperson'),
    (r"(News Conference|Press Conference|^Exchange With Reporters|Question-and-Answer|^Informal Exchange|^Interview|Written Responses|^Remarks and an? (Question|Exchange)|^Remarks and a Question)", 'Press conference or interview', 'own words'),
    (r'^(Address|Radio Address|The President\'s Radio Address|Radio and Television|Annual Message|Inaugural Address|Farewell Address|Fireside Chat)', 'Address', 'own words'),
    (r'^(Special Message|Message|Letter|Memorandum|Executive Order|Proclamation|Statement|Joint Statement|Joint Declaration|Joint Communiqu|Veto Message|Telegram)', 'Written statement, letter or message', 'own words'),
    (r'^(Remarks|Toast|Toasts|Excerpts|Statement and Remarks|Opening Remarks|Closing Remarks)', 'Remarks', 'own words'),
    # second pass: keywords anywhere in the title (titles that open with a place name, an event or a subject)
    (r'(Truth Social|Twitter|Tweets?\b|X Posts)', 'Social media post', 'own words'),
    (r'(^WHAT THEY ARE SAYING|^President Donald J\. Trump|^The Biden-Harris Administration|Conference Call by|^Background)', 'White House press briefing or statement', 'spokesperson'),
    (r'(Informal Exchange|Exchange With Reporters|Debate Between|A Conversation With)', 'Press conference or interview', 'own words'),
    (r'(Annual Message|State of the Union|Budget Message|Address)', 'Address', 'own words'),
    (r'(Exchange of (Messages|Letters)|^Notice|Presidential Determination|^Veto|Message|Letter|Memorandum)', 'Written statement, letter or message', 'own words'),
    (r'(Remarks|Toast)', 'Remarks', 'own words'),
]
TITLE_RX = [(re.compile(rx, re.I), m, v) for rx, m, v in TITLE_RULES]


def title_medium(t):
    t = re.sub(r'\s+', ' ', str(t)).strip()
    for rx, m, v in TITLE_RX:
        if rx.search(t): return m, v
    return 'Other presidential document', 'own words'


MEDIUM_SHORT = {'Presidency': 'Presidential public statement',
                'Letter or memorandum written by the President (FRUS)': 'Presidential private letter or memorandum',
                "President's remarks in a meeting or call (FRUS transcript)": 'Presidential private remarks',
                'Government record of the President (FRUS, third person)': 'Executive branch record'}
SOURCE_COLLECTION = {'Presidency': 'American Presidency Project (UCSB)', 'FRUS': 'Foreign Relations of the United States'}


def run(setname, outdir):
    log = {'set': setname, 'inputs': {}}
    unit = 'crisis_id' if setname == 'crises' else 'crisis_name'
    frames = []
    for side in ('public', 'private'):
        p = f'{MASTERS}/Presidents_{side}_{setname}_wide.csv.gz'
        d = pd.read_csv(p, dtype=str, keep_default_na=False)
        s = pd.read_csv(p.replace('.csv.gz', '_labels_sidecar.csv.gz'), dtype=str, keep_default_na=False)
        if len(d.columns) != 102: sys.exit(f'{p}: {len(d.columns)} columns')
        d = d.merge(s[['uid', 'tb_tri_class']].drop_duplicates('uid'), on='uid', how='left').fillna({'tb_tri_class': ''})
        log['inputs'][os.path.basename(p)] = dict(rows=len(d), sha256=sha(p), sidecar_sha256=sha(p.replace('.csv.gz', '_labels_sidecar.csv.gz')))
        frames.append(d)
    # Dec 10 UCSB gap units (psumf_ucsb_gap_build.py + coded run apg/apc), 102 columns + _labels_sidecar like the masters
    for p in [x for x in os.environ.get(f'PUBLIC_EXTRA_{setname.upper()}', '').split(':') if x]:
        d = pd.read_csv(p, dtype=str, keep_default_na=False)
        s = pd.read_csv(p.replace('.csv.gz', '_labels_sidecar.csv.gz'), dtype=str, keep_default_na=False)
        if len(d.columns) != 102 or list(d.columns) != list(frames[0].columns[:102]): sys.exit(f'{p}: columns differ from the masters')
        d = d.merge(s[['uid', 'tb_tri_class']].drop_duplicates('uid'), on='uid', how='left').fillna({'tb_tri_class': ''})
        log['inputs'][os.path.basename(p)] = dict(rows=len(d), sha256=sha(p), sidecar_sha256=sha(p.replace('.csv.gz', '_labels_sidecar.csv.gz')))
        frames.append(d)
    cols102 = [c for c in frames[0].columns if c != 'tb_tri_class']
    W = pd.concat(frames, ignore_index=True)
    if not W.uid.is_unique: sys.exit('duplicate uid')
    say(setname, 'rows', len(W))

    # ---- P1 sitting president by date
    P = pd.read_csv(PRES, dtype=str)
    P['s'] = pd.to_datetime(P.term_start); P['e'] = pd.to_datetime(P.term_end)
    P['sur'] = P.bioname.str.split(',').str[0].str.lower()
    dno = pd.to_datetime(W.date, errors='coerce')
    if dno.isna().any(): sys.exit(f'{int(dno.isna().sum())} undated rows')
    src_name = W.lawmaker.copy()
    sur = src_name.str.replace(r'\(.*?\)|, Jr\.|^President ', '', regex=True).str.strip().str.split().str[-1].str.lower()
    pick, why = [], []
    for d, s in zip(dno, sur):
        c = P[(P.s <= d) & (P.e >= d)]
        m = c[c.sur == s]
        if len(m): pick.append(m.index[0]); why.append('')
        else: pick.append(c.index[0] if len(c) else -1); why.append('not_sitting_president')
    W['_p'] = pick; W['_why'] = why
    X = W[W._why != ''].copy()
    X['sitting_president'] = X._p.map(P.display_name)
    X[['uid', 'corpus', unit, 'date', 'lawmaker', 'sitting_president', 'document_type']].assign(reason='not_sitting_president').to_csv(
        f'{outdir}/PSUMF_{setname}_excluded_not_sitting.csv', index=False)
    log['P1_excluded_not_sitting'] = dict(rows=len(X), by_source_name=X.lawmaker.value_counts().to_dict())
    W = W[W._why == ''].reset_index(drop=True)
    pr = P.loc[W._p]
    W['orig_bioname'] = W.lawmaker.values   # the source's own speaker label
    W['speaker_id'] = 'icpsr:' + pr.icpsr.values
    W['lawmaker'] = pr.display_name.values; W['bioname'] = pr.bioname.values; W['icpsr'] = pr.icpsr.values
    W['party'] = pr.party.values; W['state'] = 'USA'; W['district'] = ''; W['chamber'] = 'P'; W['fp_elite'] = ''
    for c in ['cmte_foreign_affairs_relations', 'cmte_armed_services', 'cmte_appropriations', 'cmte_intelligence']: W[c] = ''
    W['leadership'] = 'President'
    log['P1_rows_by_president'] = W.lawmaker.value_counts().to_dict()
    say('P1 excluded', len(X), 'kept', len(W))

    # ---- formatting + CSUMF cell rules F3, F4, F5, F7, T1
    for c in cols102:
        if INT_PAT.search(c): W[c] = W[c].str.replace(r'^(-?\d+)\.0+$', r'\1', regex=True)
    n = {}
    dt = pd.to_datetime(W.date, errors='coerce'); uf = pd.to_datetime(W.us_force_init.replace('', np.nan), errors='coerce')
    cb = pd.Series(np.where(uf.notna() & (dt >= uf), 'post_combat', 'pre_combat'), index=W.index)
    ch = (cb != W.combat_status) & W.us_force_init.ne(''); n['F3_combat_status'] = int(ch.sum()); W.loc[ch, 'combat_status'] = cb[ch]
    n4 = 0
    for i in IT:
        c = W[[f'{p}_8_{i}' for p in LABS]].apply(lambda s: pd.to_numeric(s.replace('', np.nan), errors='coerce'))
        r = ((c == 1).sum(axis=1) >= 2).astype(int).astype(str).where(c.notna().sum(axis=1) >= 2, '')
        ch = r != W[f'ensemble_8_{i}']; n4 += int(ch.sum()); W.loc[ch, f'ensemble_8_{i}'] = r[ch]
    n['F4_ensemble8_cells'] = n4
    if setname == 'crises':
        CRS = pd.read_csv(CRISES_V2, dtype=str).drop_duplicates('crisno').set_index('crisno')
        miss = sorted(set(W.crisis_id) - set(CRS.index))
        if miss: sys.exit(f'crises not in CSUMF_Crises_v2: {miss}')
        e = W.crisis_id.map(CRS.end_date); ch = e.notna() & (e != W.end_date); n['F5_end_date'] = int(ch.sum()); W.loc[ch, 'end_date'] = e[ch]
        log['crises_v2_sha256'] = sha(CRISES_V2)
    m = W.text.str.contains('Ã|â€|Â', regex=True)
    fx = W.text[m].map(ftfy.fix_text); ch = fx != W.text[m]; W.loc[fx.index[ch], 'text'] = fx[ch]; n['F7_text'] = int(ch.sum())
    t0 = W.text.copy()
    W['text'] = W.text.str.replace(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', ' ', regex=True)
    he = W.text.str.contains(r'&(?:amp|lt|gt|quot|apos|nbsp|#\d{2,5}|#x[0-9a-fA-F]{2,4}|[a-z]{2,8});', regex=True)
    W.loc[he, 'text'] = W.text[he].map(html.unescape).str.replace('\xa0', ' ', regex=False)
    W['text'] = W.text.str.replace(r'</?(?:p|br|b|i|em|strong|div|span|a)(?:\s[^<>]{0,300})?/?>', ' ', regex=True, flags=re.I)
    n['T1_text_repair'] = int((W.text != t0).sum())
    log['cell_fixes'] = n
    say('cell fixes', n)

    # ---- P2 medium labels
    XW = pd.read_csv(XWALK, dtype=str, keep_default_na=False)
    base = W.corpus.str.replace(r'_war$', '', regex=True)   # war files keep CSUMF corpus names (Presidency_war, FRUS_war)
    key = base + '|' + W.document_type
    XW.index = XW.corpus + '|' + XW.document_type
    if (~key.isin(XW.index)).any(): sys.exit(f'unmapped: {key[~key.isin(XW.index)].unique()}')
    W['source_collection'] = base.map(SOURCE_COLLECTION)
    W['source_detail'] = key.map(XW.source_label)
    W['medium'] = key.map(XW.medium); W['medium_group'] = key.map(XW.medium_group)
    W['setting'] = key.map(XW.setting); W['voice'] = key.map(XW.voice)
    W['medium_short'] = W.document_type.map(MEDIUM_SHORT).where(base != 'Presidency', MEDIUM_SHORT['Presidency'])
    S = pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False, usecols=['uid', 'family', 'doc_id', 'doc_title', 'url'])
                   for f in [SIDE[setname]] + [x for x in os.environ.get(f'SIDE_EXTRA_{setname.upper()}', '').split(':') if x]])
    S = S[S.family == 'pres'].drop_duplicates('uid').set_index('uid')
    pub = base.eq('Presidency')
    nos = pub & ~W.uid.isin(S.index)
    if nos.any(): sys.exit(f'{int(nos.sum())} UCSB rows without a sidecar title')
    tm = W.uid[pub].map(S.doc_title).map(title_medium)
    W.loc[pub, 'medium'] = tm.str[0].values; W.loc[pub, 'voice'] = tm.str[1].values
    log['P2_medium'] = W.groupby(['setting', 'medium', 'voice']).size().rename('n').reset_index().to_dict('records')
    log['sidecar_sha256'] = sha(SIDE[setname])
    for x in [x for x in os.environ.get(f'SIDE_EXTRA_{setname.upper()}', '').split(':') if x]: log[f'sidecar_extra_sha256:{os.path.basename(x)}'] = sha(x)

    # ---- source pointers (CSUMF link columns)
    W['labels_from_uid'] = ''
    W['source_doc_id'] = ''; W['source_turn'] = ''; W['source_char_start'] = ''; W['source_url'] = ''
    W.loc[pub, 'source_doc_id'] = 'app-' + W.uid[pub].map(S.doc_id)
    W.loc[pub, 'source_url'] = W.uid[pub].map(S.url)
    fr = base.eq('FRUS')
    mm = W.uid[fr].str.split(':', n=1).str[-1].str.extract(r'^(frus.+?)-(d\d+[a-z]?(?:-\d+)?)_pres$')
    if mm[0].isna().any(): sys.exit('unparsed FRUS uid')
    W.loc[fr, 'source_doc_id'] = (mm[0] + '-' + mm[1]).values
    W.loc[fr, 'source_url'] = ('https://history.state.gov/historicaldocuments/' + mm[0] + '/' + mm[1]).values
    W['source_access'] = 'public'

    # ---- dedupe: CSUMF medium_dedupe_v4.py, unchanged, on a 102-column copy
    wd = f'{outdir}/work_{setname}'; os.makedirs(wd, exist_ok=True)
    W[cols102].to_csv(f'{wd}/psumf_{setname}_102.csv.gz', index=False, compression=GZ)
    env = dict(os.environ, CROSSWALK=XWALK)
    for k in ('DROP_UIDS', 'LIVE_UIDS', 'SPK_REMAP'): env.pop(k, None)
    r = subprocess.run([sys.executable, '-I', DEDUPE, f'{wd}/dedupe', f'{setname}={wd}/psumf_{setname}_102.csv.gz'], env=env, capture_output=True, text=True)
    if r.returncode: sys.exit(r.stdout + r.stderr)
    M = pd.read_csv(f'{wd}/dedupe/medium_rows.csv.gz', dtype=str, keep_default_na=False).drop_duplicates('uid').set_index('uid')
    log['medium_dedupe'] = dict(script_sha256=sha(DEDUPE), crosswalk_sha256=sha(XWALK), unmapped=int(M.medium.eq('UNMAPPED').sum()))
    W['dedupe_keep'] = W.uid.map(M.keep).astype(str); W['dedupe_reason'] = W.uid.map(M.reason).fillna(''); W['dedupe_dup_of'] = W.uid.map(M.dup_of).fillna('')
    log['medium_dedupe']['dropped_by_reason'] = W[W.dedupe_keep == '0'].dedupe_reason.value_counts().to_dict()
    # E1 empty text
    em = W.text.map(norm_x).eq('')
    e1 = em & (W.dedupe_keep == '1'); W.loc[e1, ['dedupe_keep', 'dedupe_reason', 'dedupe_dup_of']] = ['0', 'empty_text', '']
    log['E1_empty_text'] = int(e1.sum())
    # F10 near_date_copy_1d
    ntx = W.text.map(norm_x); dno = pd.to_datetime(W.date, errors='coerce')
    cand = W[(W.dedupe_keep == '1') & (ntx.str.len() >= 100)].assign(nt=ntx, dn=dno).sort_values(['dn', 'uid'])
    nd = []
    for _, g in cand.groupby(['source_detail', unit, 'icpsr', 'nt'], sort=False):
        a = None
        for u, d in zip(g.uid, g.dn):
            if a is not None and (d - a[1]).days <= 1: nd.append((u, a[0]))
            else: a = (u, d)
    if nd:
        ND = pd.DataFrame(nd, columns=['d', 'k']); ix = W.uid.isin(ND.d)
        W.loc[ix, 'dedupe_keep'] = '0'; W.loc[ix, 'dedupe_reason'] = 'near_date_copy_1d'; W.loc[ix, 'dedupe_dup_of'] = W.uid[ix].map(ND.set_index('d').k)
    log['F10_near_date_copy_1d'] = len(nd)
    drp = W.dedupe_keep == '0'
    for _ in range(10):
        bad = drp & W.dedupe_dup_of.isin(set(W.uid[drp]))
        if not bad.any(): break
        W.loc[bad, 'dedupe_dup_of'] = W.dedupe_dup_of[bad].map(W.set_index('uid').dedupe_dup_of)
    orph = drp & (W.dedupe_dup_of == '') & ~W.dedupe_reason.isin(NOKEEPER)
    if orph.any(): sys.exit(f'{int(orph.sum())} dropped rows without a kept row')
    Dr = W[drp]
    MP = pd.DataFrame({'dropped_uid': Dr.uid.values, 'kept_uid': Dr.dedupe_dup_of.values, 'reason': Dr.dedupe_reason.values,
                       'containment': Dr.uid.map(M.containment).fillna('').values, 'days_apart': Dr.uid.map(M.days_apart).fillna('').values,
                       'dropped_source': Dr.source_detail.values, 'dropped_medium': Dr.medium.values})
    MP['kept_source'] = MP.kept_uid.map(W.set_index('uid').source_detail).fillna('')
    gm = MP[~MP.reason.isin(NOKEEPER)].groupby('kept_uid')
    W['n_copies'] = W.uid.map(gm.size()).fillna(0).astype(int).astype(str)
    W['also_in'] = W.uid.map(gm.dropped_source.agg(lambda s: ';'.join(sorted(set(s))))).fillna('')

    # ---- tiebreak columns (CSUMF definitions)
    # exactly as final_20261210b code/tb_assemble.kinds: labels normalised (equivocal -> mixed), missing -> irrelevant;
    # split3 = the three labels all differ (irrelevant counts as a label); one_rel = exactly one is support/oppose/mixed.
    # (v1/v1b required all three to be relevant for split3, which left support/oppose/irrelevant rows without Opus.)
    def _n(c):
        c = c.str.strip().str.lower().replace('equivocal', 'mixed')
        return c.where(c.isin(['support', 'oppose', 'mixed', 'irrelevant']), 'irrelevant')
    Lq, Lg, Lk = (_n(W[f'{p}_tri_class']) for p in ('luna', 'gemini', 'grok'))
    s3 = (Lq != Lg) & (Lq != Lk) & (Lg != Lk)
    one = ((Lq != 'irrelevant').astype(int) + (Lg != 'irrelevant').astype(int) + (Lk != 'irrelevant').astype(int)) == 1
    W['tri_split_kind'] = np.where(s3, 'split3', np.where(one, 'one_rel', ''))
    # Opus labels for one_rel rows (round 2, 2026-12-10): TB_ONE_LABELS = csv with uid, opus_tri_class (labels of the
    # split3 run stay as they are; a one_rel row takes its round-2 label)
    tb1 = os.environ.get('TB_ONE_LABELS', '')
    if tb1:
        L1 = pd.read_csv(tb1, dtype=str, keep_default_na=False)
        L1 = L1[L1.opus_tri_class.isin(['support', 'oppose', 'mixed', 'irrelevant'])].drop_duplicates('uid').set_index('uid').opus_tri_class
        o1 = W.tri_split_kind.eq('one_rel') & W.uid.isin(L1.index)
        W.loc[o1, 'tb_tri_class'] = W.uid[o1].map(L1)
        log['tb_one_labels'] = dict(file=tb1, sha256=sha(tb1), labels=len(L1), applied=int(o1.sum()))
    W['opus_tri_class'] = W.tb_tri_class.where(W.tri_split_kind != '', '')
    use = (W.tri_split_kind != '') & (W.opus_tri_class != '')
    W['ensemble_tb_class'] = W.ensemble_tri_class.where(~use, W.opus_tri_class)
    W['ensemble_tb_num'] = W.ensemble_tri_num.where(~use, W.opus_tri_class.map(NUM).fillna(''))
    use3 = use & (W.tri_split_kind == 'split3')
    W['ensemble_tb3_class'] = W.ensemble_tri_class.where(~use3, W.opus_tri_class)
    W['ensemble_tb3_num'] = W.ensemble_tri_num.where(~use3, W.opus_tri_class.map(NUM).fillna(''))
    log['tiebreak'] = dict(kind_counts=W.tri_split_kind.value_counts().to_dict(),
                           kind_with_opus=W[use].tri_split_kind.value_counts().to_dict(),
                           split_rows_without_opus=W[(W.tri_split_kind != '') & ~use].groupby(['setting', 'tri_split_kind']).size().rename('n').reset_index().to_dict('records'),
                           rows_changed_tb_vs_tri=int((W.ensemble_tb_class != W.ensemble_tri_class).sum()))
    W['cp_matches_post22_terms'] = ''

    # ---- flags
    k3 = W[(W.dedupe_keep == '1') & (ntx.str.len() >= 100)].assign(nt=ntx, dn=dno).sort_values(['dn', 'uid'])
    fl3 = {}
    for _, g in k3.groupby([unit, 'icpsr', 'nt'], sort=False):
        prev = []
        for u, d, sd in zip(g.uid, g.dn, g.source_detail):
            c3 = [p for p in prev if 2 <= (d - p[1]).days <= 3 and p[2] == sd]
            if c3: fl3[u] = c3[-1][0]
            prev.append((u, d, sd))
    W['near_date_copy_3d'] = W.uid.map(fl3).fillna('')
    for c in ['junk_caption', 'witness_suspect', 'is_retweet', 'speaker_check', 'icpsr_proposed', 'orig_icpsr', 'record_inside']: W[c] = ''
    W['date_precision'] = 'day'
    st_ = W.ensemble_tb_class.isin(['support', 'oppose', 'mixed'])
    key_ = W.text.map(lambda t: hashlib.sha1(norm_x(t).encode()).hexdigest())
    nk = key_.map(W[st_].assign(k=key_[st_]).groupby('k')[unit].nunique()).fillna(0).astype(int)
    W['multi_crisis_stance'] = ''
    W.loc[st_ & nk.ge(2), 'multi_crisis_stance'] = '2'; W.loc[st_ & nk.ge(3), 'multi_crisis_stance'] = '3+'
    W['pre_trigger'] = ''
    if setname == 'crises':
        sd_ = pd.to_datetime(W.start_date, errors='coerce'); cid_ = pd.to_numeric(W.crisis_id, errors='coerce')
        trig = sd_.where(cid_ < 20000, sd_ + pd.Timedelta(days=90))
        W.loc[dno.notna() & trig.notna() & (dno < trig), 'pre_trigger'] = '1'
    log['flags'] = {c: W[c].value_counts().to_dict() for c in ['near_date_copy_3d', 'multi_crisis_stance', 'pre_trigger'] if c != 'near_date_copy_3d'}
    log['flags']['near_date_copy_3d_rows'] = len(fl3)

    # ---- write in the exact CSUMF column order
    fullc, anac = header(f'{setname}_full'), header(f'{setname}_analysis')
    for c in set(fullc + anac) - set(W.columns): W[c] = ''   # recheck_* (crises): no post-release re-codes in PSUMF
    W = W.sort_values([unit, 'date', 'uid'], key=lambda s: pd.to_numeric(s, errors='coerce').fillna(-1) if s.name == 'crisis_id' else s, kind='stable')
    F = W[fullc]; A = W.loc[W.dedupe_keep == '1', anac]
    F.to_csv(f'{outdir}/PSUMF_{setname}_full.csv.gz', index=False, compression=GZ)
    A.to_csv(f'{outdir}/PSUMF_{setname}_analysis.csv.gz', index=False, compression=GZ)
    MP.to_csv(f'{outdir}/PSUMF_{setname}_dedupe_map.csv.gz', index=False, compression=GZ)
    # verify: header identical to CSUMF, analysis = full - dropped, dup_of -> kept
    F2 = pd.read_csv(f'{outdir}/PSUMF_{setname}_full.csv.gz', dtype=str, keep_default_na=False, nrows=5)
    A2 = pd.read_csv(f'{outdir}/PSUMF_{setname}_analysis.csv.gz', dtype=str, keep_default_na=False, nrows=5)
    kept = set(W.uid[W.dedupe_keep == '1'])
    log['verify'] = dict(full_columns_identical_to_csumf=list(F2.columns) == fullc, analysis_columns_identical_to_csumf=list(A2.columns) == anac,
                         n_full_columns=len(fullc), n_analysis_columns=len(anac),
                         analysis_eq_full_minus_dropped=len(A) == len(F) - int((W.dedupe_keep == '0').sum()),
                         dup_of_points_to_kept=bool(MP[~MP.reason.isin(NOKEEPER)].kept_uid.isin(kept).all()),
                         uid_unique=bool(F.uid.is_unique))
    log['rows'] = dict(full=len(F), analysis=len(A), excluded_not_sitting=len(X),
                       units=int(F[unit].nunique()), analysis_by_setting=A.setting.value_counts().to_dict(),
                       analysis_by_medium=A.medium.value_counts().to_dict(),
                       analysis_stance_tb=A.ensemble_tb_class.value_counts().to_dict())
    json.dump(log, open(f'{outdir}/PSUMF_{setname}_build_log.json', 'w'), indent=1, default=str)
    say(setname, log['rows'], log['verify'])
    if not all(v for k, v in log['verify'].items() if not k.startswith('n_')): sys.exit('verification failed')


if __name__ == '__main__':
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    for s in os.environ.get('SETS', 'crises wars').split():
        run(s, out)
