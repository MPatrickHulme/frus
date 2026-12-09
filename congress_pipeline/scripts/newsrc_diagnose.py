#!/usr/bin/env python3
"""Why do so many Congress Press releases have no Quorum copy? (Michael, Dec 9 2026 11:47 UTC: "why are there so many
Quorum missed?!") Read-only diagnosis of newsrc_resource.py's 'new' items, crises and wars.

For every new (to-code) release it asks:
  fragment     is it a release Quorum DOES have, only cut short (press_fragment_map: Quorum shorter)?
  unit group   post-2022 crisis (crisis_id >= 20001, selected by our stand-in pattern or the post-2022 terms) or not
  match rule   csumf_terms / post22_terms / bill_pattern / war rule (sidecar match_rule)
  member       does Quorum hold any press release by this member in this unit? any within +-3 days (any unit)?
               any in the same calendar year (any unit)? -- separates Quorum coverage gaps from search differences
  hits         how often the crisis terms occur, whether in the title, and how far into the text the first one is
               (one passing mention deep in a long release points to a broader search than Quorum's)
plus the same counts by year, and a random sample of releases for reading.

Usage: python3 newsrc_diagnose.py FULL_DIR RESOURCE_DIR OUTDIR [N_SAMPLE=25]
  FULL_DIR      final_20261209 (CSUMF_{crises,wars}_full.csv.gz), for Quorum's press releases
  RESOURCE_DIR  newsrc_resource.py output (cpress_{set}_new_wide/_sidecar, press_fragment_map_{set}.csv)
Writes OUTDIR/newsrc_diagnose.json and OUTDIR/newsrc_diagnose_sample_{set}.csv (text snippets: keep private).
"""
import json, re, sys
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cpress_build import terms_regex


def rd(p, **kw):
    return pd.read_csv(p, dtype=str, keep_default_na=False, low_memory=False, **kw)


def quorum_press(path):
    parts = []
    for ch in pd.read_csv(path, dtype=str, keep_default_na=False, chunksize=100_000,
                          usecols=['uid', 'corpus', 'crisis_id', 'crisis_name', 'date', 'icpsr', 'document_type', 'text']):
        q = ch[ch.corpus.str.startswith('Quorum') & (ch.document_type.str.lower() == 'press release')
               & (ch.icpsr.str.strip() != '')]
        parts.append(q)
    return pd.concat(parts, ignore_index=True)


def share(x):
    return round(float(np.mean(x)), 4) if len(x) else None


def main(full_dir, res_dir, outdir, n_sample='25'):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    res = Path(res_dir); rep = {}
    rng = np.random.default_rng(1)
    for s in ('crises', 'wars'):
        nw = res / f'cpress_{s}_new_wide.csv.gz'
        if not nw.exists(): continue
        N = rd(nw, usecols=['uid', 'crisis_id', 'crisis_name', 'date', 'icpsr', 'lawmaker', 'text'])
        side = rd(res / f'cpress_{s}_new_sidecar.csv.gz').drop_duplicates('uid').set_index('uid')
        for c in ('title', 'match_rule', 'terms', 'domain'):
            N[c] = N.uid.map(side[c]).fillna('') if c in side.columns else ''
        fm = res / f'press_fragment_map_{s}.csv'
        F = rd(fm) if fm.exists() else pd.DataFrame(columns=['cpress_uid', 'shorter'])
        frag = set(F.cpress_uid[F.shorter == 'quorum'])
        N['fragment_of_quorum'] = N.uid.isin(frag)
        Q = quorum_press(Path(full_dir) / f'CSUMF_{s}_full.csv.gz')
        unit = 'crisis_name' if s == 'wars' else 'crisis_id'
        N['unit'], Q['unit'] = N[unit], Q[unit]
        qd = pd.to_datetime(Q.date, errors='coerce'); nd = pd.to_datetime(N.date, errors='coerce')
        q_mu = set(zip(Q.icpsr, Q.unit))
        q_my = set(zip(Q.icpsr, qd.dt.year))
        q_days = {}
        for ic, d in zip(Q.icpsr, qd):
            if pd.notna(d): q_days.setdefault(ic, []).append(d.toordinal())
        q_days = {k: np.sort(np.array(v)) for k, v in q_days.items()}
        Qt = Q.assign(o=qd.map(lambda d: d.toordinal() if pd.notna(d) else -1))

        def near_days(ic, d, k=3):
            a = q_days.get(ic)
            if a is None or pd.isna(d): return False
            o = d.toordinal(); i = np.searchsorted(a, o - k)
            return i < len(a) and a[i] <= o + k
        N['q_member_in_unit'] = [(i, u) in q_mu for i, u in zip(N.icpsr, N.unit)]
        N['q_member_pm3d'] = [near_days(i, d) for i, d in zip(N.icpsr, nd)]
        N['q_member_same_year'] = [(i, d.year) in q_my if pd.notna(d) else False for i, d in zip(N.icpsr, nd)]
        hits, in_title, first_pos, words = [], [], [], []
        for t, ti, terms in zip(N.text, N.title, N.terms):
            if not terms:
                hits.append(np.nan); in_title.append(False); first_pos.append(np.nan); words.append(len(t.split())); continue
            rx = terms_regex(terms)
            ms = list(rx.finditer(t))
            hits.append(len(ms)); in_title.append(bool(rx.search(ti)))
            first_pos.append(ms[0].start() / max(1, len(t)) if ms else np.nan); words.append(len(t.split()))
        N['term_hits'], N['term_in_title'], N['first_hit_pos'], N['words'] = hits, in_title, first_pos, words
        post22 = N.crisis_id.str.match(r'^2\d{4}$') if s == 'crises' else pd.Series(False, index=N.index)
        nf = N[~N.fragment_of_quorum]
        rep[s] = dict(
            new_items=len(N),
            fragment_of_quorum=int(N.fragment_of_quorum.sum()),
            post2022_crises=int(post22.sum()), post2022_crises_not_fragment=int((post22 & ~N.fragment_of_quorum).sum()),
            match_rule=dict(Counter(N.match_rule)),
            not_fragment=dict(
                n=len(nf),
                quorum_has_member_in_unit=share(nf.q_member_in_unit),
                quorum_has_member_within_3_days=share(nf.q_member_pm3d),
                quorum_has_member_same_year=share(nf.q_member_same_year),
                term_in_title=share(nf.term_in_title),
                one_hit_only=share(nf.term_hits == 1),
                one_hit_after_first_quarter=share((nf.term_hits == 1) & (nf.first_hit_pos > .25)),
                median_hits=float(nf.term_hits.median()) if len(nf) else None,
                median_words=float(nf.words.median()) if len(nf) else None),
            quorum_press_rows=len(Q),
            quorum_median_words=float(Q.text.str.split().str.len().median()) if len(Q) else None,
            new_by_year=dict(sorted(Counter(N.date.str[:4]).items())),
            new_not_fragment_by_year=dict(sorted(Counter(nf.date.str[:4]).items())),
            quorum_by_year=dict(sorted(Counter(Q.date.str[:4]).items())),
            top_units_not_fragment=nf.unit.value_counts().head(15).to_dict(),
            top_domains_not_fragment=nf.domain.value_counts().head(10).to_dict())
        # reading sample: releases that are not fragments
        k = min(int(n_sample), len(nf))
        smp = nf.iloc[rng.choice(len(nf), k, replace=False)] if k else nf
        rows = []
        for r in smp.itertuples():
            rx = terms_regex(r.terms) if r.terms else None
            m = rx.search(r.text) if rx else None
            ctx = r.text[max(0, m.start() - 90): m.end() + 90].replace('\n', ' ') if m else ''
            d = pd.to_datetime(r.date, errors='coerce')
            qq = Qt[(Qt.icpsr == r.icpsr) & (Qt.o.sub(d.toordinal() if pd.notna(d) else -10**6).abs() <= 1)]
            rows.append(dict(uid=r.uid, unit=r.unit, date=r.date, lawmaker=r.lawmaker, match_rule=r.match_rule,
                             terms=r.terms, title=r.title[:160], words=r.words, term_hits=r.term_hits,
                             term_in_title=r.term_in_title, first_hit_context=ctx,
                             quorum_member_in_unit=r.q_member_in_unit, quorum_member_pm3d=r.q_member_pm3d,
                             quorum_same_member_pm1d=' || '.join(t[:120].replace('\n', ' ') for t in qq.text.head(3))))
        pd.DataFrame(rows).to_csv(out / f'newsrc_diagnose_sample_{s}.csv', index=False)
        print(s, json.dumps(rep[s])[:1500], flush=True)
    json.dump(rep, open(out / 'newsrc_diagnose.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    main(*sys.argv[1:5])
