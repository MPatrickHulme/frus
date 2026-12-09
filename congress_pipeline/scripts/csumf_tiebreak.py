"""Opus tiebreak on last summer's four CSUMF master files (Congressional Record + Quorum, crises + wars).

Round 1, TB_SET=split3 (the default; Dec 8): three-way splits only. Michael chose "Opus, three-way splits only" on the
tiebreak card (Dec 8 14:27 UTC). Basis: the human-code test (tb_human/tb_human_results.md): on three-way splits Opus agrees
with the human coders more than Sonnet (kappa .148 vs .043). 5,123 units, retrieved and applied (csumf_tb_labels.csv).

Round 2, TB_SET=one (Dec 9): the statements where exactly ONE of the three models gives a position (support, oppose or
mixed) and the other two say irrelevant. Michael (Dec 9 11:37 UTC): "send Opus every statement where the three models split
three ways or only one model called it relevant"; approved 11:55 UTC: "OK Opus tiebreak up to $500" (this round plus the
new-media one-model round run with statements_tiebreak.py; both share the cap through tb_ledger.py). He was told first
that in the Dec 8 human-code test Opus on these cases agreed with the hand coders less often than leaving them irrelevant
(.58 vs .76). TB_ADD_SPLIT3=1 also sends three-way splits that have no round-1 label.

Units: rows of CR_crises_wide, Quorum_crises_wide, CR_wars_wide, Quorum_wars_wide (01_masters) with all three tripartite
labels. Each goes to claude-opus-5-5 (Message Batches, effort low) with the SAME instrument that produced its stored labels:
  CR_crises      06_code/tripartite_clean_run: SYSTEM + user_prompt (per-crisis context; pre-1945 contexts from
                 crisis_context_preWWII.csv are added when the file is found, as the codebook says)
  Quorum_crises  06_code/quorum_tri_pilot.SYSTEM (= codebook B.1) with
                   crisis_id < 20000: the user message WITH the injected crisis context (codebook B.3). TB_QCTX=FILE.py:FUNC
                                      names the original builder if it is found; otherwise quorum_ctx_prompt() below
                                      rebuilds the B.3 template exactly (checked against the codebook's rendered example)
                   crisis_id >= 20000: quorum_tri_pilot.user_prompt (crisis name + window, no context), as in the summer run
                 (round 1 sent every Quorum crisis row with quorum_tri_pilot.user_prompt)
  CR_wars        06_code/<war>_war_prompt: SYSTEM_<X> + user_prompt_<x> (timeline), war from crisis_name
  Quorum_wars    06_code/iraq_quorum_prompt / afghan_quorum_prompt
The masters are NOT modified. apply writes csumf_tb[_one]_labels.csv (uid, file, war, crisis_id, kind, luna, gemini, grok,
ens, opus, opus_tri_class, ens_tb) for the tiebroken rows: the TB_LABELS input of final_merge.py.

Pilot and cap: TB_SAMPLE=N makes submit send a stratified random N of the units not yet submitted (seed TB_SEED); the next
submit without TB_SAMPLE sends the rest. retrieve keeps the token usage of every answer; cost prints the measured spend per
file and projects the rest. submit refuses when measured spend + open batches + this submission would pass TB_CAP_USD
(ledger shared with statements_tiebreak.py, see tb_ledger.py). TB_DRY=1 writes the requests to a JSONL instead of sending.

Run from ~/css-relabel (its .venv; ANTHROPIC_API_KEY in the environment), 06_code on CSUMF_CODE:
  caffeinate -i env CSUMF_CODE=~/Documents/CSUMF_WARS_RELEASE/06_code TB_SET=one .venv/bin/python THIS select   # free
  ... TB_SAMPLE=800 TB_CAP_USD=500 THIS submit      # pilot
  ... THIS status | retrieve | cost
  ... TB_CAP_USD=500 THIS submit                    # the rest, if cost projects under the cap
  ... THIS apply
Files go next to this script (TB_DIR to change)."""
import collections, json, math, os, random, re, sys, time
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
import tb_ledger

CODE = os.path.expanduser(os.environ.get('CSUMF_CODE', '~/Documents/CSUMF_WARS_RELEASE/06_code'))
MASTERS = os.path.expanduser(os.environ.get('TB_MASTERS', os.path.join(os.path.dirname(CODE), '01_masters')))
FILES = ['CR_crises_wide', 'Quorum_crises_wide', 'CR_wars_wide', 'Quorum_wars_wide']
MODEL = os.environ.get('TB_MODEL', 'claude-opus-5-5')
EFFORT = os.environ.get('TB_EFFORT', 'low')
SET = os.environ.get('TB_SET', 'split3')
if SET not in ('split3', 'one'): sys.exit('TB_SET must be split3 or one')
OUTDIR = os.path.expanduser(os.environ.get('TB_DIR', HERE))
PFX = 'csumf_tb' if SET == 'split3' else 'csumf_tb_one'
UNITS = os.path.join(OUTDIR, f'{PFX}_units.csv')
MAN = os.path.join(OUTDIR, f'{PFX}_manifest.json')
RES = os.path.join(OUTDIR, f'{PFX}_opus.jsonl')
R1_UNITS, R1_RES = os.path.join(OUTDIR, 'csumf_tb_units.csv'), os.path.join(OUTDIR, 'csumf_tb_opus.jsonl')
PER_BATCH = int(os.environ.get('TB_PER_BATCH', '2000'))
SEED = int(os.environ.get('TB_SEED', '20261209'))
EST_OUT = float(os.environ.get('TB_EST_OUT', '250'))   # output tokens per answer before anything is measured (Dec 8: ~151)
EST_PER_1K = float(os.environ.get('TB_EST_PER_1K', '0'))   # $ per 1,000 answers for unmeasured files (Dec 8 split3 run measured 5.6)
ORDER = [f.strip() for f in os.environ.get('TB_FILES', ','.join(['CR_crises_wide', 'CR_wars_wide', 'Quorum_crises_wide', 'Quorum_wars_wide'])).split(',') if f.strip()]
FIT = os.environ.get('TB_FIT', '0') == '1'   # send only as many units (in TB_FILES order) as fit under the cap, instead of refusing
LABELS = ('support', 'oppose', 'mixed', 'irrelevant')
COLS = ['uid', 'crisis_id', 'crisis_name', 'start_date', 'end_date', 'date', 'chamber', 'document_type', 'text',
        'luna_tri_class', 'gemini_tri_class', 'grok_tri_class', 'ensemble_tri_class']
WAR_OF = [(r'^World War II', 'wwii'), (r'^World War I\b', 'wwi'), (r'^Korea', 'korea'), (r'^Vietnam', 'vietnam'),
          (r'^Persian Gulf', 'gulf'), (r'^Afghanistan', 'afghanistan'), (r'^Iraq', 'iraq')]
CR_WAR = {'wwi': ('wwi_war_prompt', 'SYSTEM_WW1', 'user_prompt_ww1'), 'wwii': ('wwii_war_prompt', 'SYSTEM_WW2', 'user_prompt_ww2'),
          'korea': ('korea_war_prompt', 'SYSTEM_KW', 'user_prompt_kw'), 'vietnam': ('vietnam_war_prompt', 'SYSTEM_VW', 'user_prompt_vw'),
          'gulf': ('gulf_war_prompt', 'SYSTEM_GW', 'user_prompt_gw'), 'afghanistan': ('afghan_war_prompt', 'SYSTEM_AW', 'user_prompt_aw'),
          'iraq': ('iraq_war_prompt', 'SYSTEM_IW', 'user_prompt_iw')}
Q_WAR = {'iraq': ('iraq_quorum_prompt', 'SYSTEM_IQ', 'user_prompt_iq'), 'afghanistan': ('afghan_quorum_prompt', 'SYSTEM_AQ', 'user_prompt_aq')}

# codebook appendix B.3 (rendered Quorum crisis user message, tripartite, with injected context), verbatim
QCTX_HEAD = ("WHAT THE UNITED STATES WAS ACTUALLY CONSIDERING/DOING IN THIS CRISIS (use the statement's date together with the "
             "timeline below to determine what action was under debate AT THE TIME OF THIS STATEMENT, and judge the speaker's "
             "support for THAT action):")
TASK = ("Classify this speaker's overall position on American military force in THIS crisis as exactly ONE of: "
        "support, oppose, mixed, irrelevant.")


def norm(c):
    c = (c or '').strip().lower()
    return 'mixed' if c == 'equivocal' else c if c in LABELS else ''


def war_of(name):
    for rx, w in WAR_OF:
        if re.search(rx, name or ''): return w
    return ''


def _fmtdate(v):
    try: return pd.to_datetime(v).strftime('%Y-%m-%d')
    except Exception: return str(v)


def quorum_ctx_prompt(r, ctx):
    """Codebook B.3: the historical Quorum crisis user message. ctx = the crisis's ACTION/TIMELINE/BEFORE CONGRESS block;
    a crisis with no block gets no context paragraph (codebook A.3)."""
    head = (f"CRISIS: {r['crisis_name']}  (U.S. debate spanning {r['start_date']} to {r['end_date']}).\n"
            f"This statement's date: {_fmtdate(r['date'])}.  Document type: {r['document_type']}.\n\n")
    block = f"{QCTX_HEAD}\n{ctx}\n\n" if str(ctx).strip() else ''
    return head + block + f"{TASK}\n\nSTATEMENT:\n{r['text']}"


def kinds(ch):
    L = [ch[f'{m}_tri_class'].map(norm) for m in ('luna', 'gemini', 'grok')]
    full = (L[0] != '') & (L[1] != '') & (L[2] != '')
    s3 = full & (L[0] != L[1]) & (L[0] != L[2]) & (L[1] != L[2])
    one = full & (((L[0] != 'irrelevant').astype(int) + (L[1] != 'irrelevant').astype(int) + (L[2] != 'irrelevant').astype(int)) == 1)
    return s3, one


def round1_labelled():
    """uids that already have a round-1 (three-way split) Opus label"""
    if not (os.path.exists(R1_UNITS) and os.path.exists(R1_RES)): return set()
    cid2uid = pd.read_csv(R1_UNITS, dtype=str, keep_default_na=False, usecols=['cid', 'uid']).set_index('cid').uid.to_dict()
    out = set()
    for l in open(R1_RES):
        j = json.loads(l)
        if norm(j.get('classification')): out.add(cid2uid.get(j['cid']))
    return out - {None}


def select():
    add3 = SET == 'one' and os.environ.get('TB_ADD_SPLIT3', '0') == '1'
    redo_q = SET == 'one' and os.environ.get('TB_REDO_QHIST3', '0') == '1'   # Dec 8 sent these without the context block
    done3 = round1_labelled() if add3 else set()
    out, cnt = [], collections.Counter()
    for f in FILES:
        p = os.path.join(MASTERS, f + '.csv')
        for ch in pd.read_csv(p, usecols=COLS, dtype=str, keep_default_na=False, chunksize=100000):
            s3, one = kinds(ch)
            cnt[(f, 'rows')] += len(ch); cnt[(f, 'split3')] += int(s3.sum()); cnt[(f, 'one_rel')] += int(one.sum())
            if SET == 'split3': pick = s3; k = pd.Series('split3', index=ch.index)
            else:
                hist = pd.to_numeric(ch.crisis_id, errors='coerce').fillna(0) < 20000
                redo = s3 & hist if (redo_q and f == 'Quorum_crises_wide') else pd.Series(False, index=ch.index)
                pick = one | (s3 & ~ch.uid.isin(done3) if add3 else False) | redo
                k = pd.Series('one_rel', index=ch.index).where(one, 'split3').where(~redo, 'split3_redo')
            x = ch[pick].copy(); x['file'] = f; x['kind'] = k[pick]
            out.append(x)
        print(f"{f}: {cnt[(f, 'rows')]:,} rows; three-way splits {cnt[(f, 'split3')]:,}; one model relevant {cnt[(f, 'one_rel')]:,}", flush=True)
    U = pd.concat(out, ignore_index=True)
    dup = U.duplicated(['file', 'uid']).sum()
    if dup: sys.exit(f'{int(dup)} duplicate uids within a master file')
    if U.uid.duplicated().any():   # the same statement in a crisis file and a war file (different instruments): keep both
        print(f'note: {int(U.uid.duplicated().sum())} uids appear in both a crises and a wars master; labels are written per file group', flush=True)
    U['war'] = [war_of(n) if 'wars' in f else '' for f, n in zip(U.file, U.crisis_name)]
    terms = pd.read_csv(os.path.join(MASTERS, 'CSUMF_Crises_v2.csv'), dtype=str, keep_default_na=False)
    terms = terms.drop_duplicates('crisno').set_index('crisno')['Terms'].to_dict()
    U['crisis_terms'] = U.crisis_id.map(terms).fillna('')
    U['cid'] = [f'{"u" if SET == "split3" else "o"}{i:06d}' for i in range(len(U))]
    U.to_csv(UNITS, index=False)
    ch = U.text.str.len()
    print(f'\n{PFX}: units {len(U):,}; by file and kind {U.groupby(["file", "kind"]).size().to_dict()}')
    if add3: print(f'three-way splits already labelled in round 1 (skipped): {len(done3):,}')
    print(f'text chars mean {int(ch.mean())}, max {int(ch.max())}, total {ch.sum() / 1e6:.1f}M -> {UNITS}')


def _ctx_tables():
    """crisis_id -> context block: crisis_context.csv (post-1945) + crisis_context_preWWII.csv, as the codebook A.3 says"""
    ctx = {}
    root = os.path.dirname(CODE)
    for name in ('crisis_context.csv', 'crisis_context_preWWII.csv'):
        for d in ('data', '08_inputs', os.path.join(root, 'data'), os.path.join(root, '08_inputs')):
            p = os.path.join(d, name)
            if os.path.exists(p):
                t = pd.read_csv(p)
                for k, v in zip(t.crisis_id, t.context):
                    ctx.setdefault(int(k), v)
                print(f'context blocks: {p} ({len(t)})', flush=True)
                break
    return ctx


def prompts():
    sys.path.insert(0, CODE)
    cwd = os.getcwd()
    if not os.path.exists('data/crisis_context.csv'): os.chdir(os.path.dirname(CODE))
    import tripartite_clean_run as TC
    import quorum_tri_pilot as QT
    os.chdir(cwd)
    import importlib
    ctx = _ctx_tables()
    added = 0
    for k, v in ctx.items():
        if k not in TC.CTX: TC.CTX[k] = v; added += 1
    if added: print(f'CR crisis prompts: {added} context blocks added that tripartite_clean_run had not loaded (pre-1945 file)', flush=True)
    qctx = None
    if os.environ.get('TB_QCTX'):
        path, func = os.environ['TB_QCTX'].rsplit(':', 1)
        spec = importlib.util.spec_from_file_location('qctx_orig', os.path.expanduser(path))
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        qctx = getattr(mod, func)
        print(f'Quorum crisis context prompt: original {path}:{func}', flush=True)

    def q_pilot(r):
        return QT.user_prompt({'Content': r['text'], 'crisis': r['crisis_name'], 'crisis_start': r['start_date'],
                               'crisis_end': r['end_date'], 'Date': r['date'], 'Document Type': r['document_type']})

    def q_crisis(r):
        cid = int(float(r['crisis_id']))
        if cid >= 20000: return q_pilot(r)
        if qctx is not None:
            row = dict(r, Content=r['text'], crisis=r['crisis_name'], crisis_start=r['start_date'], crisis_end=r['end_date'],
                       Date=r['date'], **{'Document Type': r['document_type']})
            return qctx(row)
        return quorum_ctx_prompt(r, ctx.get(cid, ''))

    P = {'CR_crises_wide': (TC.SYSTEM, TC.user_prompt), 'Quorum_crises_wide': (QT.SYSTEM, q_crisis)}
    for w, (mod, s, u) in CR_WAR.items():
        m = importlib.import_module(mod); P[('CR_wars_wide', w)] = (getattr(m, s), getattr(m, u))
    for w, (mod, s, u) in Q_WAR.items():
        m = importlib.import_module(mod); P[('Quorum_wars_wide', w)] = (getattr(m, s), getattr(m, u))
    return P


def client():
    import anthropic
    return anthropic.Anthropic()


def _manifest():
    if os.path.exists(MAN): return json.load(open(MAN))
    return dict(model=MODEL, set=SET, effort=EFFORT, jobs=[])


def _measured():
    """per-file mean measured cost per answer, from retrieved results"""
    if not os.path.exists(RES): return {}, 0
    U = pd.read_csv(UNITS, dtype=str, keep_default_na=False, usecols=['cid', 'file']).set_index('cid').file.to_dict()
    s, n = collections.Counter(), collections.Counter()
    for l in open(RES):
        j = json.loads(l)
        u = j.get('usage')
        if not u: continue
        f = U.get(j['cid'], '?'); s[f] += tb_ledger.usd(**u); n[f] += 1
    return {f: s[f] / n[f] for f in n if n[f] >= 50}, sum(n.values())


def _est(rows, P, measured):
    """estimated $ for these requests: measured per-file mean x 1.10 when >= 50 answers exist, else from prompt length"""
    tot = 0.0
    for key, system, up, f in rows:
        if f in measured: tot += measured[f] * 1.10; continue
        if EST_PER_1K: tot += EST_PER_1K / 1000; continue
        tot += tb_ledger.usd(inp=len(up) / 3.5, out=EST_OUT, cr=len(system) / 3.5)
    return tot


def submit():
    U = pd.read_csv(UNITS, dtype=str, keep_default_na=False)
    M = _manifest()
    sent = {c for j in M['jobs'] for c in j.get('cids', [])}
    if SET == 'split3' and M['jobs'] and not sent: print('round 1 already submitted:', MAN); return
    pend = U[~U.cid.isin(sent) & U.file.isin(ORDER)]
    n_s = os.environ.get('TB_SAMPLE')
    if n_s:
        n_s = min(int(n_s), len(pend))
        rng = random.Random(SEED)
        share = pend.file.value_counts()
        pick = []
        for f, n in share.items():
            k = max(1, round(n_s * n / len(pend)))
            ids = sorted(pend.cid[pend.file == f]); rng.shuffle(ids); pick += ids[:k]
        pend = pend[pend.cid.isin(set(pick))]
        print(f'pilot: {len(pend):,} of the units not yet sent, by file {pend.file.value_counts().to_dict()}', flush=True)
    if pend.empty: print('nothing left to submit'); return
    P = prompts()
    reqs, miss = [], collections.Counter()
    for r in pend.to_dict('records'):
        key = r['file'] if 'crises' in r['file'] else (r['file'], r['war'])
        if key not in P: miss[str(key)] += 1; continue
        system, up = P[key]
        reqs.append((str(key), system, up(r), r['file'], r['cid']))
    if miss: print('no instrument for', dict(miss))
    reqs.sort(key=lambda x: (ORDER.index(x[3]), x[0]))   # files in TB_FILES order; same system prompt together (cache)
    measured, _ = _measured()
    if FIT:
        cap = float(os.environ.get('TB_CAP_USD') or 0)
        spent, open_est, _n = tb_ledger.committed()
        room, keep, run = cap - spent - open_est, [], 0.0
        for q in reqs:
            e1 = _est([(q[0], q[1], q[2], q[3])], P, measured)
            if run + e1 > room: break
            keep.append(q); run += e1
        if len(keep) < len(reqs):
            print(f'TB_FIT: room ${room:.2f} under the cap; sending {len(keep):,} of {len(reqs):,} requests now', flush=True)
        reqs = keep
        if not reqs: print('no room under the cap; nothing sent'); return
    est = _est([(k, s, u, f) for k, s, u, f, _ in reqs], P, measured)
    print(f'{len(reqs):,} requests, estimated ${est:.2f} ({"measured per-file rates" if measured else (f"${EST_PER_1K}/1k" if EST_PER_1K else "prompt-length estimate")})', flush=True)
    if os.environ.get('TB_DRY') == '1':
        p = os.path.join(OUTDIR, f'{PFX}_dry_requests.jsonl')
        with open(p, 'w') as fh:
            for k, s, u, f, c in reqs: fh.write(json.dumps(dict(cid=c, key=k, system_chars=len(s), user=u)) + '\n')
        print('TB_DRY=1: nothing sent; requests in', p); return
    tb_ledger.check(est, PFX)
    c = client()
    for i in range(0, len(reqs), PER_BATCH):
        part = reqs[i:i + PER_BATCH]
        body = [{'custom_id': cid, 'params': {'model': MODEL, 'max_tokens': 4000,
                 'system': [{'type': 'text', 'text': s, 'cache_control': {'type': 'ephemeral'}}],
                 'output_config': {'effort': EFFORT}, 'messages': [{'role': 'user', 'content': u}]}}
                for k, s, u, f, cid in part]
        e = _est([(k, s, u, f) for k, s, u, f, _ in part], P, measured)
        b = c.messages.batches.create(requests=body)
        M['jobs'].append(dict(batch_id=b.id, n=len(part), cids=[x[4] for x in part], est_usd=round(e, 4),
                              submitted=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())))
        json.dump(M, open(MAN, 'w'))
        tb_ledger.add(b.id, len(part), e, part=PFX, model=MODEL)
        print(f'batch {b.id} ({len(part)} requests, ~${e:.2f})', flush=True)
    print(f'{len(reqs):,} requests sent; manifest {MAN}')


def status():
    c = client(); M = json.load(open(MAN))
    for j in M['jobs']:
        b = c.messages.batches.retrieve(j['batch_id']); print(j['batch_id'], b.processing_status, b.request_counts)


def retrieve():
    c = client(); M = json.load(open(MAN))
    done = set()
    if os.path.exists(RES):
        done = {json.loads(l)['batch_id'] for l in open(RES)}
    tot = collections.Counter()
    for j in M['jobs']:
        if j['batch_id'] in done: continue
        b = c.messages.batches.retrieve(j['batch_id'])
        if b.processing_status != 'ended': print(j['batch_id'], b.processing_status, 'not ready'); continue
        n = err = 0; cost = 0.0; tk = collections.Counter()
        with open(RES, 'a') as fh:
            for res in c.messages.batches.results(j['batch_id']):
                row = {'cid': res.custom_id, 'batch_id': j['batch_id'], 'error': None}
                if res.result.type == 'succeeded':
                    msg = res.result.message; row['served_model'] = msg.model
                    u = tb_ledger.usage_of(msg); row['usage'] = u; cost += tb_ledger.usd(**u); tk.update(u)
                    txt = ''.join(x.text for x in msg.content if getattr(x, 'type', '') == 'text')
                    m = re.search(r'\{.*\}', txt, re.S)
                    try:
                        o = json.loads(m.group(0)) if m else {}
                        row['classification'] = norm(o.get('classification'))
                        row['key_quote'] = str(o.get('key_quote', ''))[:500]; row['confidence'] = o.get('confidence')
                    except ValueError: row['classification'] = ''
                    if not row['classification']: row['error'] = 'unparsed'
                else: row['error'] = res.result.type
                n += 1; err += row['error'] is not None; fh.write(json.dumps(row) + '\n')
        tb_ledger.settle(j['batch_id'], cost, n, dict(tk))
        tot.update(tk)
        print(f"{j['batch_id']}: {n} results, {err} errors, ${cost:.2f}", flush=True)
    print(f'tokens this call: {dict(tot)}')


def cost():
    U = pd.read_csv(UNITS, dtype=str, keep_default_na=False, usecols=['cid', 'file'])
    M = _manifest()
    sent = {c for j in M['jobs'] for c in j.get('cids', [])}
    got, s, n, tk = set(), collections.Counter(), collections.Counter(), {}
    f_of = U.set_index('cid').file.to_dict()
    if os.path.exists(RES):
        for l in open(RES):
            j = json.loads(l); got.add(j['cid'])
            u = j.get('usage')
            if not u: continue
            f = f_of.get(j['cid'], '?'); s[f] += tb_ledger.usd(**u); n[f] += 1
            tk.setdefault(f, collections.Counter()).update(u)
    allm = sum(s.values()) / max(1, sum(n.values()))
    out = dict(set=SET, measured_usd=round(sum(s.values()), 2), answers=sum(n.values()), files={})
    proj = sum(s.values())
    for f, g in U.groupby('file'):
        rest = int((~g.cid.isin(got)).sum())
        per = s[f] / n[f] if n[f] else allm
        proj += rest * per
        t = tk.get(f, {})
        out['files'][f] = dict(units=len(g), answered=n[f], usd=round(s[f], 2), usd_per_1k=round(per * 1000, 2),
                               mean_tokens={k: round(v / max(1, n[f])) for k, v in t.items()}, not_yet_answered=rest)
        print(f"{f}: {len(g):,} units, {n[f]:,} answered ${s[f]:.2f} (${per * 1000:.2f}/1k; mean tokens "
              f"{ {k: round(v / max(1, n[f])) for k, v in t.items()} }), {rest:,} to go")
    out['projected_total_usd'] = round(proj, 2)
    print(f"{PFX}: measured ${sum(s.values()):.2f} on {sum(n.values()):,} answers; projected total for all "
          f"{len(U):,} units ${proj:.2f}; sent {len(sent):,}")
    json.dump(out, open(os.path.join(OUTDIR, f'{PFX}_cost.json'), 'w'), indent=1)


def apply():
    U = pd.read_csv(UNITS, dtype=str, keep_default_na=False)
    R = {}
    for l in open(RES):
        j = json.loads(l)
        if j.get('classification'): R[j['cid']] = j['classification']
    U['opus'] = U.cid.map(R).fillna('')
    if 'kind' not in U.columns: U['kind'] = 'split3'
    for m in ('luna', 'gemini', 'grok'): U[m] = U[f'{m}_tri_class'].map(norm)
    U['ens'] = U.ensemble_tri_class.map(norm).replace('', 'irrelevant')
    U['ens_tb'] = [o or e for o, e in zip(U.opus, U.ens)]
    U['opus_tri_class'] = U.opus
    U[['uid', 'file', 'war', 'crisis_id', 'crisis_name', 'date', 'kind', 'luna', 'gemini', 'grok', 'ens', 'opus',
       'opus_tri_class', 'ens_tb']].to_csv(os.path.join(OUTDIR, f'{PFX}_labels.csv'), index=False)
    for grp in ('crises', 'wars'):   # TB_LABELS for final_merge: crises labels for the crises files, wars labels for the wars files
        g = U[U.file.str.contains(grp) & (U.opus != '')]
        g[['uid', 'file', 'kind', 'opus_tri_class']].to_csv(os.path.join(OUTDIR, f'{PFX}_labels_{grp}.csv'), index=False)
    title = 'three-way splits' if SET == 'split3' else 'one-model-relevant statements'
    out = [f'# Opus tiebreak on CSUMF {title}', '', f'model {MODEL}; {len(U):,} units, {int((U.opus != "").sum()):,} labelled', '',
           '| file | kind | units | Opus support | oppose | mixed | irrelevant | ens before -> after: positions |',
           '|---|---|---|---|---|---|---|---|']
    for (f, k), g in U.groupby(['file', 'kind']):
        v = g.opus.value_counts()
        out.append(f"| {f} | {k} | {len(g):,} | {v.get('support', 0)} | {v.get('oppose', 0)} | {v.get('mixed', 0)} | "
                   f"{v.get('irrelevant', 0)} | {int((g.ens != 'irrelevant').sum())} -> {int((g.ens_tb != 'irrelevant').sum())} |")
    open(os.path.join(OUTDIR, f'{PFX}_summary.md'), 'w').write('\n'.join(out)); print('\n'.join(out))


if __name__ == '__main__':
    globals()[sys.argv[1]]()
