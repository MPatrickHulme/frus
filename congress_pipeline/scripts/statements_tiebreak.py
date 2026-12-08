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
import collections, csv, json, os, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
spb = config = None   # statements_pilot_batch (needs war_batch on CSUMF_CODE) is loaded only to select/submit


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
        if k == 'split3' or (k == 'one_rel' and TB_ONE): pick.add(sid)
    rows = [r for r in csv.DictReader(open(os.path.join(spb.PILOT, f), newline='')) if r['speech_id'] in pick]
    os.makedirs(DATA, exist_ok=True)
    sub = f'{DATA}/tb_{tag}.csv'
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


def man_path(tag): return f'{DATA}/tb_{tag}_manifest.json' if SHORT == 'opus' else f'{DATA}/tb_{tag}_{SHORT}_manifest.json'


def submit(w, client):
    s = select(w)
    if not s or not s[3]: return
    fam, tag, sub, rows = s
    if os.path.exists(man_path(tag)):
        print(f'{w}: already submitted ({man_path(tag)}); delete it to resubmit', flush=True); return
    S = config(fam, tag, sub)['tri']
    system = [{'type': 'text', 'text': S['system'], 'cache_control': {'type': 'ephemeral'}}]
    ids = {}
    reqs = []
    for i, r in enumerate(rows):
        cid = f'u{i:06d}'; ids[cid] = r['speech_id']
        reqs.append({'custom_id': cid, 'params': {
            'model': MODEL, 'max_tokens': 4000, 'system': system,
            'output_config': {'effort': EFFORT},
            'messages': [{'role': 'user', 'content': S['up'](r)}]}})
    b = client.messages.batches.create(requests=reqs)
    json.dump({'batch_id': b.id, 'n': len(reqs), 'ids': ids, 'model': MODEL, 'effort': EFFORT, 'tb_one': TB_ONE,
               'submitted': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}, open(man_path(tag), 'w'))
    print(f'  {w}: batch {b.id} ({len(reqs)} requests)', flush=True)


def status(w, client):
    tag = spb.RUNS[w][1]
    if not os.path.exists(man_path(tag)): print(f'{w}: not submitted', flush=True); return
    m = json.load(open(man_path(tag)))
    b = client.messages.batches.retrieve(m['batch_id'])
    print(f'{w}: {b.processing_status} {b.request_counts}', flush=True)


def retrieve(w, client):
    tag = spb.RUNS[w][1]
    if not os.path.exists(man_path(tag)): print(f'{w}: not submitted', flush=True); return
    m = json.load(open(man_path(tag)))
    b = client.messages.batches.retrieve(m['batch_id'])
    if b.processing_status != 'ended':
        print(f'{w}: {b.processing_status}, not ready', flush=True); return
    n = err = 0
    with open(f'{OUT}/{tag}_{SHORT}_tri.jsonl', 'w') as fh:
        for res in client.messages.batches.results(m['batch_id']):
            sid = m['ids'].get(res.custom_id)
            row = {'speech_id': sid, 'model': f'{SHORT}-{tag}-tri', 'error': None}
            if res.result.type == 'succeeded':
                row['served_model'] = getattr(res.result.message, 'model', '')   # the model Anthropic reports it ran
                p = parse(_text(res.result.message))
                if p: row.update(p); row['relevant'] = p['classification'] != 'irrelevant'
                else: row['error'] = 'unparsed'
            else:
                row['error'] = res.result.type
            err += row['error'] is not None; n += 1
            fh.write(json.dumps(row) + '\n')
    print(f'{w}: {n} results, {err} errors -> {OUT}/{tag}_{SHORT}_tri.jsonl', flush=True)


if __name__ == '__main__':
    _load()
    cmd = sys.argv[1]
    runs = sys.argv[2:] or [w for w in spb.RUNS if os.path.exists(os.path.join(spb.PILOT, spb.RUNS[w][2]))]
    client = None
    if cmd != 'select':
        try:
            from dotenv import load_dotenv; load_dotenv('.env')
        except ImportError:
            pass
        import anthropic
        client = anthropic.Anthropic()
    for w in runs:
        if cmd == 'select': select(w)
        else: globals()[cmd](w, client)
