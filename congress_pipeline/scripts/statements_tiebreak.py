"""Opus tiebreaker for the three-model tripartite ensemble (Dec 8, after the CMC and Vietnam pilots).

CSUMF's ensemble takes the 2-of-3 majority and codes a three-way split as irrelevant. The pilots showed two ways this
loses real positions:
  split3   the three models give three different labels (e.g. support / oppose / irrelevant);
  one_rel  exactly one model says the statement takes a position and the other two say irrelevant -- most of the
           ensemble's misses against the Opus-coded FRUS positions were of this kind (Vietnam: 387 units, 343 of
           them Luna-only).
Only these units go to a fourth coder, claude-opus-5-5, through the Anthropic Message Batches API, with the SAME
system prompt and user prompt the three models saw (statements_pilot_prompts.config, tripartite). The CSUMF ensemble
label is kept unchanged; the tiebreak label is an extra column (ens_tb), so results stay comparable with CSUMF.

  ens     = 2-of-3 majority, else irrelevant (CSUMF rule)
  ens_tb  = ens, except split3 and one_rel units take Opus's label (falls back to ens if Opus has no answer)

Run on the Mac from the summer run folder after the three models' results are retrieved (needs ANTHROPIC_API_KEY in
.env and the anthropic package), with the same PILOT_DIR / CSUMF_CODE as statements_pilot_batch.py:

  caffeinate -i env CSUMF_CODE=~/css-relabel PILOT_DIR=~/css-relabel/dbp_pilot \
      .venv/bin/python dbp_pilot/statements_tiebreak.py select   [runs]   # counts + data/tb_<tag>.csv, free
  ...                                                  submit   [runs]   # one Anthropic batch per run
  ...                                                  status   [runs]
  ...                                                  retrieve [runs]   # writes out/<tag>_opus_tri.jsonl

TB_ONE=0 limits the tiebreak to three-way splits. TB_EFFORT (default low) sets the effort. TB_MODEL picks another
tiebreaker (claude-sonnet-5-5 / claude-haiku-5-5) for the model test: same units, outputs out/<tag>_<sonnet|haiku>_tri.jsonl.
"""
import collections, csv, json, math, os, random, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
spb = config = None   # statements_pilot_batch (needs war_batch on CSUMF_CODE) is loaded only to select/submit
import tb_ledger


def _load():
    global spb, config
    if spb is None:
        import importlib   # TB_BATCH=statements_war_batch for the war files (RUNS + config_for there)
        _spb = importlib.import_module(os.environ.get('TB_BATCH', 'statements_pilot_batch'))   # RUNS, PILOT, war_batch path setup
        _cfg = getattr(_spb, 'config_for', None)
        if _cfg is None: from statements_pilot_prompts import config as _cfg
        spb, config = _spb, _cfg

MODEL = os.environ.get('TB_MODEL', 'claude-opus-5-5')   # tiebreaker model test: claude-sonnet-5-5, claude-haiku-5-5
SHORT = {'claude-opus-5-5': 'opus', 'claude-sonnet-5-5': 'sonnet', 'claude-haiku-5-5': 'haiku'}.get(MODEL, MODEL.replace('claude-', '').split('-')[0])
PROVS = ('luna', 'gemini', 'grok')
LABELS = ('support', 'oppose', 'mixed', 'irrelevant')
TB_ONE = os.environ.get('TB_ONE', '1') != '0'
EFFORT = os.environ.get('TB_EFFORT', 'low')
OUT, DATA = os.environ.get('TB_OUT', 'out'), os.environ.get('TB_DATA', 'data')
# Dec 9 round 2 (one-model-relevant statements of runs whose three-way splits already have Opus labels):
#   TB_ONLY=one_rel      kinds to send (comma list of split3, one_rel); default split3 + one_rel (TB_ONE=0: split3)
#   TB_ROUND=one         suffix for the selection, manifest and output files, so round-1 files are never touched
#   TB_SAMPLE_FRAC=0.01  pilot: send this share of each run's units; the next submit sends the rest
#   TB_CAP_USD / TB_LEDGER / TB_FIT / TB_EST_PER_1K   shared spend cap (tb_ledger.py), as in csumf_tiebreak.py
ONLY = [k.strip() for k in os.environ.get('TB_ONLY', 'split3,one_rel' if TB_ONE else 'split3').split(',') if k.strip()]
ROUND = os.environ.get('TB_ROUND', '')
SFX = f'_{ROUND}' if ROUND else ''
FRAC = float(os.environ.get('TB_SAMPLE_FRAC', '0') or 0)
FIT = os.environ.get('TB_FIT', '0') == '1'
EST_PER_1K = float(os.environ.get('TB_EST_PER_1K', '0') or 0)


def norm(c):
    c = (c or '').strip().lower()
    return 'mixed' if c == 'equivocal' else c if c in LABELS else ''


def read_labels(path):
    d = {}
    if not os.path.exists(path): return d
    for line in open(path):
        try: j = json.loads(line)
        except ValueError: continue
        c = norm(j.get('classification'))
        if c and not j.get('error'): d[str(j['speech_id'])] = c
    return d


def ens(labels):
    """CSUMF rule: 2-of-3 majority, else irrelevant. Missing model answers count as irrelevant."""
    top, n = collections.Counter(labels).most_common(1)[0]
    return top if n >= 2 else 'irrelevant'


def kind(labels):
    if len(set(labels)) == 3: return 'split3'
    if sum(x != 'irrelevant' for x in labels) == 1: return 'one_rel'
    return ''


def ens_tb(labels, opus=None, one=True):
    k = kind(labels)
    if k == 'split3' or (k == 'one_rel' and one):
        return opus or ens(labels)
    return ens(labels)


def model_labels(tag):
    return {p: read_labels(f'{OUT}/{tag}_{p}_tri.jsonl') for p in PROVS}


def select(w):
    fam, tag, f, _ = spb.RUNS[w]
    L = model_labels(tag)
    if not all(L.values()):
        print(f'{w}: missing tri results for {[p for p in PROVS if not L[p]]}, skipped', flush=True); return None
    ids = set().union(*[set(v) for v in L.values()])
    pick, c = set(), collections.Counter()
    for sid in ids:
        k = kind([L[p].get(sid, 'irrelevant') for p in PROVS])
        if k: c[k] += 1
        if k in ONLY: pick.add(sid)
    if SFX:   # round 2: never resend a unit that already has a round-1 label from this tiebreaker
        had = set(read_labels(f'{OUT}/{tag}_{SHORT}_tri.jsonl'))
        if had & pick: print(f'{w}: {len(had & pick):,} already labelled in round 1, skipped', flush=True)
        pick -= had
    rows = [r for r in csv.DictReader(open(os.path.join(spb.PILOT, f), newline='')) if r['speech_id'] in pick]
    os.makedirs(DATA, exist_ok=True)
    sub = f'{DATA}/tb_{tag}{SFX}.csv'
    with open(sub, 'w', newline='') as fh:
        if rows:
            wr = csv.DictWriter(fh, list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)
    print(f'{w} ({tag}): {len(ids):,} units; split3 {c["split3"]}, one_rel {c["one_rel"]}; to Opus {len(rows):,}', flush=True)
    return fam, tag, sub, rows


def _text(msg):
    return ''.join(b.text for b in msg.content if getattr(b, 'type', '') == 'text')


def parse(txt):
    m = re.search(r'\{.*\}', txt or '', re.S)
    if not m: return None
    try: j = json.loads(m.group(0))
    except ValueError: return None
    c = norm(j.get('classification'))
    return dict(classification=c, key_quote=str(j.get('key_quote', ''))[:500],
                confidence=j.get('confidence')) if c else None


def man_path(tag): return f'{DATA}/tb_{tag}{SFX}_manifest.json' if SHORT == 'opus' else f'{DATA}/tb_{tag}_{SHORT}{SFX}_manifest.json'


def out_path(tag): return f'{OUT}/{tag}_{SHORT}{SFX}_tri.jsonl'


def _jobs(m):
    """manifest jobs; a round-1 manifest holds one batch at the top level"""
    if 'jobs' in m: return m['jobs']
    return [dict(batch_id=m['batch_id'], n=m['n'], ids=m['ids'], legacy=True)]


def _measured_rate():
    """mean measured $ per answer over every settled batch of this part in the ledger (None below 50 answers)"""
    L = tb_ledger.load()
    got = [b for b in L['batches'].values() if b.get('part') == f'newmedia{SFX}' and b.get('actual_usd') is not None]
    n = sum(b.get('n_results', 0) for b in got)
    return sum(b['actual_usd'] for b in got) / n if n >= 50 else None


def _est(S, rows):
    r = _measured_rate()
    if r is not None: return len(rows) * r * 1.10
    if EST_PER_1K: return len(rows) * EST_PER_1K / 1000
    return sum(tb_ledger.usd(inp=len(S['up'](x)) / 3.5, out=250, cr=len(S['system']) / 3.5) for x in rows)


def submit(w, client):
    s = select(w)
    if not s or not s[3]: return
    fam, tag, sub, rows = s
    m = json.load(open(man_path(tag))) if os.path.exists(man_path(tag)) else None
    if m is not None and 'jobs' not in m:
        print(f'{w}: already submitted ({man_path(tag)}); delete it to resubmit', flush=True); return
    m = m or {'jobs': [], 'model': MODEL, 'effort': EFFORT, 'kinds': ONLY}
    index = {r['speech_id']: i for i, r in enumerate(rows)}   # cid = position in this round's selection (stable)
    sent = {sid for j in m['jobs'] for sid in j['ids'].values()}
    todo = [r for r in rows if r['speech_id'] not in sent]
    if FRAC and not m['jobs']:
        rng = random.Random(20261209)
        k = max(1, math.ceil(len(todo) * FRAC)); todo = rng.sample(todo, min(k, len(todo)))
    if not todo: print(f'{w}: nothing left to submit', flush=True); return
    S = config(fam, tag, sub)['tri']
    if FIT:
        cap = float(os.environ.get('TB_CAP_USD') or 0)
        spent, open_est, _n = tb_ledger.committed()
        room = cap - spent - open_est
        per = _est(S, todo) / len(todo)
        k = int(room // per) if per > 0 else len(todo)
        if k < len(todo):
            print(f'{w}: TB_FIT: room ${room:.2f}; sending {max(k, 0):,} of {len(todo):,}', flush=True)
            todo = todo[:max(k, 0)]
        if not todo: return
    est = _est(S, todo)
    if os.environ.get('TB_DRY') == '1':
        print(f'  {w}: TB_DRY=1, would send {len(todo):,} (~${est:.2f})', flush=True); return
    tb_ledger.check(est, f'{w} ({tag})')
    system = [{'type': 'text', 'text': S['system'], 'cache_control': {'type': 'ephemeral'}}]
    ids, reqs = {}, []
    for r in todo:
        cid = f'u{index[r["speech_id"]]:06d}'; ids[cid] = r['speech_id']
        reqs.append({'custom_id': cid, 'params': {
            'model': MODEL, 'max_tokens': 4000, 'system': system,
            'output_config': {'effort': EFFORT},
            'messages': [{'role': 'user', 'content': S['up'](r)}]}})
    b = client.messages.batches.create(requests=reqs)
    m['jobs'].append({'batch_id': b.id, 'n': len(reqs), 'ids': ids, 'est_usd': round(est, 4),
                      'submitted': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
    json.dump(m, open(man_path(tag), 'w'))
    tb_ledger.add(b.id, len(reqs), est, part=f'newmedia{SFX}', tag=tag, model=MODEL)
    print(f'  {w}: batch {b.id} ({len(reqs)} requests, ~${est:.2f})', flush=True)


def status(w, client):
    tag = spb.RUNS[w][1]
    if not os.path.exists(man_path(tag)): print(f'{w}: not submitted', flush=True); return
    for j in _jobs(json.load(open(man_path(tag)))):
        b = client.messages.batches.retrieve(j['batch_id'])
        print(f'{w}: {j["batch_id"]} {b.processing_status} {b.request_counts}', flush=True)


def retrieve(w, client):
    tag = spb.RUNS[w][1]
    if not os.path.exists(man_path(tag)): print(f'{w}: not submitted', flush=True); return
    jobs = _jobs(json.load(open(man_path(tag))))
    legacy = any(j.get('legacy') for j in jobs)
    done = set()
    if not legacy and os.path.exists(out_path(tag)):
        done = {json.loads(l).get('batch_id') for l in open(out_path(tag))}
    for j in jobs:
        if j['batch_id'] in done: continue
        b = client.messages.batches.retrieve(j['batch_id'])
        if b.processing_status != 'ended':
            print(f'{w}: {j["batch_id"]} {b.processing_status}, not ready', flush=True); continue
        n = err = 0; cost = 0.0; tk = collections.Counter()
        with open(out_path(tag), 'w' if legacy else 'a') as fh:
            for res in client.messages.batches.results(j['batch_id']):
                sid = j['ids'].get(res.custom_id)
                row = {'speech_id': sid, 'model': f'{SHORT}-{tag}-tri', 'batch_id': j['batch_id'], 'error': None}
                if res.result.type == 'succeeded':
                    row['served_model'] = getattr(res.result.message, 'model', '')   # the model Anthropic reports it ran
                    u = tb_ledger.usage_of(res.result.message); row['usage'] = u; cost += tb_ledger.usd(**u); tk.update(u)
                    p = parse(_text(res.result.message))
                    if p: row.update(p); row['relevant'] = p['classification'] != 'irrelevant'
                    else: row['error'] = 'unparsed'
                else:
                    row['error'] = res.result.type
                err += row['error'] is not None; n += 1
                fh.write(json.dumps(row) + '\n')
        if not legacy: tb_ledger.settle(j['batch_id'], cost, n, dict(tk))
        print(f'{w}: {j["batch_id"]} {n} results, {err} errors, ${cost:.2f} -> {out_path(tag)}', flush=True)


def cost(w, client=None):
    tag = spb.RUNS[w][1]
    if not os.path.exists(out_path(tag)): print(f'{w}: no results yet', flush=True); return
    n = 0; c = 0.0
    for l in open(out_path(tag)):
        u = json.loads(l).get('usage')
        if u: n += 1; c += tb_ledger.usd(**u)
    print(f'{w} ({tag}{SFX}): {n:,} answers with usage, ${c:.2f}' + (f' (${c / n * 1000:.2f}/1k)' if n else ''), flush=True)


if __name__ == '__main__':
    _load()
    cmd = sys.argv[1]
    runs = sys.argv[2:] or [w for w in spb.RUNS if os.path.exists(os.path.join(spb.PILOT, spb.RUNS[w][2]))]
    client = None
    if cmd not in ('select', 'cost') and not (cmd == 'submit' and os.environ.get('TB_DRY') == '1'):
        try:
            from dotenv import load_dotenv; load_dotenv('.env')
        except ImportError:
            pass
        import anthropic
        client = anthropic.Anthropic()
    for w in runs:
        if cmd == 'select': select(w)
        else: globals()[cmd](w, client)
