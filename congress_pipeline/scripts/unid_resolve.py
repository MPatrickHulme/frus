"""Resolve hearing turns whose speaker label could not be tied to one lawmaker (2026-12-09).

Michael typed "OK code unidentified hearing turns $15" (Dec 9 08:50 UTC). These 4,272 turns (masters/
NewMedia_{crises,wars}_wide_not_coded.csv.gz) were left out of coding because the v2.2 matcher found no unique
icpsr: "The Chairman" with no presiding line, surnames shared by two sitting members (BYRD, LONG, WILLIAMS, YOUNG,
SMITH), and OCR-garbled names ("Senator Sxrm"). The matcher already used the hearing text; this pass adds the one
source it did not use, the committee rosters of the CSUMF release (07_aux/committee_assignments*.csv: Chair /
Ranking_Member / Member of the foreign affairs, armed services, appropriations and intelligence committees by
Congress):

  chair     "The Chairman" in a FULL-committee hearing of one of the four committees -> that committee's Chair in
            that Congress and chamber, when exactly one member holds it. Validated against the turns the matcher
            did resolve (see the 'validation' block of the log): the rule is applied only if it agrees with the
            matcher on >= 85% of resolved "The Chairman" turns.
  surname   "Senator X" where X (OCR-normalised as in the matcher) fits several sitting members: keep the ones on
            the hearing's committee; resolved when exactly one is left (state in the label narrows first).
  fuzzy     garbled X with no exact fit: best OCR-normalised similarity >= 0.80 among the committee's members,
            at least 0.10 ahead of the runner-up.
Everything else stays unresolved (blank speaker fields, as the CR masters do for unidentified speakers).

Usage: python3 scripts/unid_resolve.py OUTDIR
Writes OUTDIR/unid_resolved.csv (uid, set, label, method, icpsr, ...) and OUTDIR/unid_resolve_log.json.
"""
import json, re, sys, difflib
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hearing_parse_turns_v2 import canon, canon_label   # same OCR normalisation as the matcher
from csp.ids import congress_of

PF = Path('/mnt/project-files/congress_pipeline')
MASTERS = PF / 'statements_csumf/masters'
AUX = Path('/home/user/sb/in/07_aux')
MEMBERS = Path('/home/user/sb/in/08_inputs/HSall_members.csv')
META = [PF / 'hearings_all/hearing_relevance.csv', Path('/home/user/sb/war_all/war_hearing_relevance_step1.csv'),
        Path('/home/user/sb/war_s2/war_hearing_relevance_step2.csv')]
GROUPS = {'cmte_foreign_affairs_relations': r'Foreign Relations|Foreign Affairs|International Relations',
          'cmte_armed_services': r'Armed Services|Military Affairs|Naval Affairs',
          'cmte_appropriations': r'Appropriations',
          'cmte_intelligence': r'Intelligence'}
STATES = {'alabama': 'AL', 'alaska': 'AK', 'arizona': 'AZ', 'arkansas': 'AR', 'california': 'CA', 'colorado': 'CO',
          'connecticut': 'CT', 'delaware': 'DE', 'florida': 'FL', 'georgia': 'GA', 'hawaii': 'HI', 'idaho': 'ID',
          'illinois': 'IL', 'indiana': 'IN', 'iowa': 'IA', 'kansas': 'KS', 'kentucky': 'KY', 'louisiana': 'LA',
          'maine': 'ME', 'maryland': 'MD', 'massachusetts': 'MA', 'michigan': 'MI', 'minnesota': 'MN',
          'mississippi': 'MS', 'missouri': 'MO', 'montana': 'MT', 'nebraska': 'NE', 'nevada': 'NV',
          'new hampshire': 'NH', 'new jersey': 'NJ', 'new mexico': 'NM', 'new york': 'NY', 'north carolina': 'NC',
          'north dakota': 'ND', 'ohio': 'OH', 'oklahoma': 'OK', 'oregon': 'OR', 'pennsylvania': 'PA',
          'rhode island': 'RI', 'south carolina': 'SC', 'south dakota': 'SD', 'tennessee': 'TN', 'texas': 'TX',
          'utah': 'UT', 'vermont': 'VT', 'virginia': 'VA', 'washington': 'WA', 'west virginia': 'WV',
          'wisconsin': 'WI', 'wyoming': 'WY'}


def hearing_meta():
    out = {}
    for f in META:
        if not f.exists():
            continue
        d = pd.read_csv(f, low_memory=False)
        idc = 'hearing_id' if 'hearing_id' in d.columns else [c for c in d.columns if 'hearing' in c and 'id' in c][0]
        for r in d[[idc] + [c for c in ('committee', 'title') if c in d.columns]].drop_duplicates(idc).itertuples(index=False):
            out.setdefault(r[0], (str(getattr(r, 'committee', '') or ''), str(getattr(r, 'title', '') or '')))
    return out


def group_of(committee):
    for g, pat in GROUPS.items():
        if re.search(pat, committee or '', re.I):
            return g
    return None


def rosters():
    m = pd.read_csv(MEMBERS, usecols=['congress', 'chamber', 'icpsr', 'bioname', 'state_abbrev'])
    m = m[m.chamber.isin(['Senate', 'House'])].copy()
    m['ch'] = m.chamber.map({'Senate': 'S', 'House': 'H'})
    m['surname'] = m.bioname.str.split(',').str[0].str.strip()
    m['canon'] = m.surname.map(canon)
    ca = pd.read_csv(AUX / 'committee_assignments.csv')
    ca = ca.melt(id_vars=['congress', 'icpsr'], var_name='group', value_name='role')
    ca = ca[ca.role.isin(['Chair', 'Ranking_Member', 'Member'])]
    return m, ca


def main(outdir):
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    meta = hearing_meta()
    mem, ca = rosters()
    cols = ['uid', 'date', 'chamber', 'speaker_id', 'document_type', 'crisis_name']
    rows = pd.concat([pd.read_csv(MASTERS / f'NewMedia_{s}_wide_not_coded.csv.gz', usecols=cols, low_memory=False)
                      .assign(set=s) for s in ('crises', 'wars')], ignore_index=True)
    rows['doc'] = rows.uid.str.split(':', n=1).str[1].str.replace(r'_t\d+$', '', regex=True)

    def ctx(doc, date, chamber):
        committee, title = meta.get(doc, ('', ''))
        cg = congress_of(date)
        return committee, title, cg, group_of(committee), bool(re.search(r'subcommittee', committee + ' ' + title, re.I))

    def roster(cg, ch, grp):
        if not grp:
            return mem.iloc[0:0]
        ids = ca[(ca.congress == cg) & (ca.group == grp)]
        return mem[(mem.congress == cg) & (mem.ch == ch)].merge(ids[['icpsr', 'role']], on='icpsr')

    def chair_of(cg, ch, grp):
        r = roster(cg, ch, grp)
        r = r[r.role == 'Chair']
        return int(r.icpsr.iloc[0]) if r.icpsr.nunique() == 1 else None

    # validation: "The Chairman" turns the matcher DID resolve (hearings_all/hearing_turns_lawmakers.csv.gz),
    # full-committee hearings of the four committees: share whose icpsr equals the roster Chair
    val = []
    t = pd.read_csv(PF / 'hearings_all/hearing_turns_lawmakers.csv.gz', low_memory=False,
                    usecols=['hearing_id', 'published', 'committee', 'label', 'icpsr', 'chamber', 'match_method'])
    t = t[t.label.str.startswith('The Chairman', na=False) & t.match_method.isin(['chair_paren', 'chair_roster', 'chair_present'])
          & t.icpsr.notna() & t.published.notna()]
    for doc, g in t.groupby('hearing_id'):
        committee = str(g.committee.iloc[0]); title = meta.get(doc, ('', ''))[1]
        grp = group_of(committee); sub = bool(re.search(r'subcommittee', committee + ' ' + title, re.I))
        ch = 'S' if 'Senate' in committee else ('H' if 'House' in committee else str(g.chamber.iloc[0]))
        if grp and not sub:
            c = chair_of(congress_of(g.published.iloc[0]), ch, grp)
            if c is not None:
                val.append(dict(doc=doc, n=len(g), agree=int((g.icpsr.astype(int) == c).sum()),
                                method=g.match_method.mode().iloc[0]))
    val = pd.DataFrame(val)
    agree = float(val.agree.sum() / val.n.sum()) if len(val) else 0.0
    use_chair = agree >= 0.85

    out = []
    for r in rows.itertuples(index=False):
        label = r.speaker_id.replace('hearing_label:', '').strip()
        committee, title, cg, grp, sub = ctx(r.doc, r.date, r.chamber)
        res = dict(uid=r.uid, set=r.set, doc=r.doc, label=label, congress=cg, committee=committee, group=grp or '',
                   subcommittee=int(sub), method='unresolved', icpsr=None, candidates=0, score=None)
        m = re.match(r"^(The Chairman|Chairman|Senators?|Congressman|Congresswoman|Representative)\s*(.*)$", label)
        title_w, name = (m.group(1), m.group(2).strip(' .,')) if m else ('', label)
        ch = 'S' if title_w.startswith('Senator') else ('H' if title_w in ('Congressman', 'Congresswoman', 'Representative') else r.chamber)
        if title_w == 'The Chairman' or (title_w == 'Chairman' and not name):
            if use_chair and grp and not sub:
                c = chair_of(cg, ch, grp)
                if c is not None:
                    res.update(method='chair', icpsr=c, candidates=1)
            out.append(res); continue
        state = None
        sm = re.search(r'\bof\s+([A-Z][A-Za-z .]+)$', name)
        if sm:   # "of Virginia"; OCR-damaged state names ("Virgnia", "Dakota") matched to the closest state name(s)
            st = sm.group(1).strip().lower(); name = name[:sm.start()].strip()
            if st in STATES:
                state = [STATES[st]]
            else:
                close = difflib.get_close_matches(st, list(STATES), n=3, cutoff=0.75)
                close = close or [k for k in STATES if k.endswith(' ' + st)]
                state = [STATES[k] for k in close] or ['??']
        name = name.split()[-1] if name else ''
        if not name:
            out.append(res); continue
        pool = mem[(mem.congress == cg) & (mem.ch == ch)]
        if state:
            pool = pool[pool.state_abbrev.isin(state)]
        cands = pool[pool.canon.isin(canon_label(name))]
        ros = roster(cg, ch, grp)
        if len(cands) > 1 and len(ros):
            cands = cands[cands.icpsr.isin(ros.icpsr)]
        if cands.icpsr.nunique() == 1:
            res.update(method='surname' if pool[pool.canon.isin(canon_label(name))].icpsr.nunique() > 1 or state
                       else 'surname_unique', icpsr=int(cands.icpsr.iloc[0]), candidates=1)
        elif cands.empty and len(ros):
            rp = ros[(ros.ch == ch)] if not state else ros[(ros.ch == ch) & (ros.state_abbrev.isin(state))]
            sc = sorted(((max(difflib.SequenceMatcher(None, v, c).ratio() for v in canon_label(name)), int(i))
                         for c, i in zip(rp.canon, rp.icpsr)), reverse=True)
            if sc and sc[0][0] >= 0.80 and (len(sc) == 1 or sc[0][0] - sc[1][0] >= 0.10):
                res.update(method='fuzzy', icpsr=sc[0][1], candidates=len(sc), score=round(sc[0][0], 3))
        else:
            res['candidates'] = int(cands.icpsr.nunique())
        out.append(res)
    out = pd.DataFrame(out)
    out = out.merge(mem[['congress', 'icpsr', 'bioname']].drop_duplicates(['congress', 'icpsr']),
                    on=['congress', 'icpsr'], how='left')
    out.to_csv(outdir / 'unid_resolved.csv', index=False)
    log = dict(rows=len(out), by_method=out.method.value_counts().to_dict(),
               by_set_method=out.groupby(['set', 'method']).size().rename('n').reset_index().to_dict('records'),
               chair_validation=dict(hearings=len(val), turns=int(val.n.sum()) if len(val) else 0,
                                     agree_share=round(agree, 4), rule_applied=use_chair),
               no_committee_meta=int((out.committee == '').sum()),
               no_group=int((out.group == '').sum()))
    (outdir / 'unid_resolve_log.json').write_text(json.dumps(log, indent=1))
    print(json.dumps(log, indent=1))


if __name__ == '__main__':
    main(sys.argv[1])
