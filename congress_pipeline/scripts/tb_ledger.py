"""Shared spend ledger for Opus tiebreak rounds (csumf_tiebreak.py and statements_tiebreak.py).

Every submitted batch is recorded with its estimated cost; retrieve replaces the estimate with the measured cost from the
token usage Anthropic reports. submit refuses when measured spend + estimates of open batches + the new submission would
pass TB_CAP_USD, so several scripts and run folders can share one approved cap.

  TB_LEDGER   path of the JSON ledger (default ~/css-relabel/tb_ledger_20261209.json)
  TB_CAP_USD  the approved cap in dollars (no default: submit refuses without it)
  TB_PRICE    $ per million tokens: input, output, cache write, cache read
              (default 2,10,5,0.2 = Opus 5.5 Batches input/output; cache at standard rates, an upper bound)
"""
import json, os, time

LEDGER = os.path.expanduser(os.environ.get('TB_LEDGER', '~/css-relabel/tb_ledger_20261209.json'))
PRICE = [float(x) for x in os.environ.get('TB_PRICE', '2,10,5,0.2').split(',')]


def usd(inp=0, out=0, cw=0, cr=0):
    """Cost of one request from its usage token counts."""
    return (inp * PRICE[0] + out * PRICE[1] + cw * PRICE[2] + cr * PRICE[3]) / 1e6


def usage_of(msg):
    u = getattr(msg, 'usage', None)
    if u is None: return {}
    return dict(inp=int(getattr(u, 'input_tokens', 0) or 0), out=int(getattr(u, 'output_tokens', 0) or 0),
                cw=int(getattr(u, 'cache_creation_input_tokens', 0) or 0), cr=int(getattr(u, 'cache_read_input_tokens', 0) or 0))


def load():
    if os.path.exists(LEDGER):
        return json.load(open(LEDGER))
    return {'batches': {}}


def save(L):
    os.makedirs(os.path.dirname(LEDGER) or '.', exist_ok=True)
    tmp = LEDGER + '.tmp'
    json.dump(L, open(tmp, 'w'), indent=1)
    os.replace(tmp, LEDGER)


def committed(L=None):
    """(measured spend of settled batches, estimate of open batches, number of open batches)"""
    L = L or load()
    spent = sum(b['actual_usd'] for b in L['batches'].values() if b.get('actual_usd') is not None)
    open_est = sum(b['est_usd'] for b in L['batches'].values() if b.get('actual_usd') is None)
    return spent, open_est, sum(b.get('actual_usd') is None for b in L['batches'].values())


def check(new_est, what=''):
    """Exit (no submission) if the new submission could pass the cap."""
    cap = os.environ.get('TB_CAP_USD')
    if not cap:
        raise SystemExit('TB_CAP_USD is not set: refusing to submit (set it to the amount Michael approved)')
    cap = float(cap)
    spent, open_est, n_open = committed()
    total = spent + open_est + new_est
    print(f'cap check {what}: measured ${spent:.2f} + open batches ~${open_est:.2f} ({n_open}) + this ~${new_est:.2f} '
          f'= ${total:.2f} of ${cap:.2f}', flush=True)
    if total > cap:
        raise SystemExit(f'STOP: ${total:.2f} would pass the ${cap:.2f} cap; nothing submitted')


def add(batch_id, n, est_usd, **meta):
    L = load()
    L['batches'][batch_id] = dict(n=n, est_usd=round(est_usd, 4), actual_usd=None,
                                  submitted=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), **meta)
    save(L)


def settle(batch_id, actual_usd, n_results, tokens):
    L = load()
    b = L['batches'].setdefault(batch_id, dict(n=n_results, est_usd=0.0))
    b.update(actual_usd=round(actual_usd, 4), n_results=n_results, tokens=tokens,
             settled=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
    save(L)


def report():
    L = load()
    spent, open_est, n_open = committed(L)
    by = {}
    for b in L['batches'].values():
        k = b.get('part', '?')
        d = by.setdefault(k, dict(batches=0, units=0, settled_units=0, spent=0.0, open_est=0.0))
        d['batches'] += 1; d['units'] += b.get('n', 0)
        if b.get('actual_usd') is None: d['open_est'] += b['est_usd']
        else: d['spent'] += b['actual_usd']; d['settled_units'] += b.get('n_results', 0)
    for k, d in sorted(by.items()):
        per = d['spent'] / d['settled_units'] * 1000 if d['settled_units'] else float('nan')
        print(f"{k}: {d['batches']} batches, {d['units']:,} units; measured ${d['spent']:.2f} on {d['settled_units']:,} "
              f"units (${per:.2f}/1k); open ~${d['open_est']:.2f}")
    print(f'TOTAL measured ${spent:.2f}; open batches ~${open_est:.2f} ({n_open}); ledger {LEDGER}')
    return spent, open_est


if __name__ == '__main__':
    report()
