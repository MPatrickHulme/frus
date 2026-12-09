"""Lookups that fill the CSUMF master columns for new-source statement rows (2026-12-07).

Inputs (CSUMF release, staged from Michael's Mac; CSUMF_DIR, default /home/user/sb/in):
  _claude_exports/statements_build/crisis_lut.csv  crisis fields as they appear in CR_/Quorum_crises_wide.csv
  _claude_exports/statements_build/inst_raw.csv    distinct (icpsr, congress, chamber, cmte_*, leadership, fp_elite)
                                                   combinations found in the four masters
  07_aux/committee_assignments.csv (Congresses 1-115), committee_assignments_recent.csv (116-119, name-keyed),
  07_aux/leadership.csv, 08_inputs/HSall_members.csv, 06_code/rebuild/out/dropped_delegates.csv
  and CSUMF_Crises_v2.csv (crises with no CR/Quorum rows; CRISES_CSV).

Rules reproduced from the CSUMF build (06_code/rebuild/step36_committees_leadership.py and the masters themselves):
  crisis_status: pre_crisis if start-90d <= date < start; during_crisis if start <= date <= end (other dates are
                 outside the master's window and go to the outside-window file).
  combat_status: post_combat if us_force_init and date >= us_force_init, else pre_combat.
  committees:    the masters' own value for that (icpsr, congress) when the crisis masters agree on one; else the
                 committee tables (116-119 roster joined by congress, chamber, surname, state, first-name guard).
  leadership:    leadership.csv + the House Majority Leader succession and the date-conditional Congress-107
                 Senate leaders from step36; else Not_Leader.
  fp_elite:      Speaker, Senate Majority Leader, either Minority Leader, Chair or Ranking_Member of any of the four
                 committees, or a Senate Foreign Relations / Armed Services member (99.8% agreement with the
                 masters' own fp_elite; the rest are 'E' Extension-of-Remarks rows).
  identity:      bioname, state, district (0 for senators), party (100 D, 200 R, else I), chamber S/H from Voteview.
"""
import os, re, unicodedata, datetime as dt
from functools import lru_cache
from pathlib import Path
import pandas as pd

CSUMF = Path(os.environ.get('CSUMF_LOOKUPS', '/home/user/sb/in'))
CRISES_CSV = Path(os.environ.get('CSUMF_CRISES', '/mnt/project-files/csumf/CSUMF_Crises_v2.csv'))
DELEGATE_STATES = {'DC', 'AS', 'GU', 'PR', 'VI', 'MP'}
C4 = ['cmte_foreign_affairs_relations', 'cmte_armed_services', 'cmte_appropriations', 'cmte_intelligence']
CRISIS_COLS = ['crisis_name', 'era', 'period', 'start_date', 'end_date', 'us_force_init', 'us_escalation',
               'escalation_label', 'us_deaths', 'continuing_war']

HOUSE_ML = [
    (56, "PAYNE", "NY", None, None), (57, "PAYNE", "NY", None, None), (58, "PAYNE", "NY", None, None),
    (59, "PAYNE", "NY", None, None), (60, "PAYNE", "NY", None, None), (61, "PAYNE", "NY", None, None),
    (62, "UNDERWOOD", "AL", None, None), (63, "UNDERWOOD", "AL", None, None),
    (64, "KITCHIN", "NC", None, None), (65, "KITCHIN", "NC", None, None),
    (66, "MONDELL", "WY", None, None), (67, "MONDELL", "WY", None, None), (68, "LONGWORTH", "OH", None, None),
    (69, "TILSON", "CT", None, None), (70, "TILSON", "CT", None, None), (71, "TILSON", "CT", None, None),
    (72, "RAINEY", "IL", None, None), (73, "BYRNS", "TN", None, None), (74, "BANKHEAD", "AL", None, "1936-06-04"),
    (75, "RAYBURN", "TX", None, None), (76, "RAYBURN", "TX", None, "1940-09-16"), (76, "MCCORMACK", "MA", "1940-09-25", None),
    (77, "MCCORMACK", "MA", None, None), (78, "MCCORMACK", "MA", None, None), (79, "MCCORMACK", "MA", None, None),
    (80, "HALLECK", "IN", None, None), (81, "MCCORMACK", "MA", None, None), (82, "MCCORMACK", "MA", None, None),
    (83, "HALLECK", "IN", None, None), (84, "MCCORMACK", "MA", None, None), (85, "MCCORMACK", "MA", None, None),
    (86, "MCCORMACK", "MA", None, None), (87, "MCCORMACK", "MA", None, "1962-01-10"), (87, "ALBERT", "OK", "1962-01-10", None),
    (88, "ALBERT", "OK", None, None), (89, "ALBERT", "OK", None, None), (90, "ALBERT", "OK", None, None),
    (91, "ALBERT", "OK", None, None), (92, "BOGGS", "LA", None, None), (93, "ONEILL", "MA", None, None),
    (94, "ONEILL", "MA", None, None), (95, "WRIGHT", "TX", None, None), (96, "WRIGHT", "TX", None, None),
    (97, "WRIGHT", "TX", None, None), (98, "WRIGHT", "TX", None, None), (99, "WRIGHT", "TX", None, None),
    (100, "FOLEY", "WA", None, None), (101, "FOLEY", "WA", None, "1989-06-06"), (101, "GEPHARDT", "MO", "1989-06-14", None),
    (102, "GEPHARDT", "MO", None, None), (116, "HOYER", "MD", None, None), (117, "HOYER", "MD", None, None),
    (118, "SCALISE", "LA", None, None), (119, "SCALISE", "LA", None, None),
]
C107 = [("2001-01-03", "2001-01-20", 14617, "Majority_Leader", 14031, "Minority_Leader"),
        ("2001-01-20", "2001-06-06", 14031, "Majority_Leader", 14617, "Minority_Leader"),
        ("2001-06-06", "2003-01-03", 14617, "Majority_Leader", 14031, "Minority_Leader")]


def congress_of(date):
    y, m, d = int(date[:4]), int(date[5:7]), int(date[8:10])
    n = (y - 1789) // 2 + 1
    if y % 2 == 1 and (m, d) < (1, 3): n -= 1
    return n


def ascii_key(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode()
    return re.sub(r'[^A-Z]', '', s.upper())


class Lookups:
    def __init__(self):
        sb = CSUMF / '_claude_exports' / 'statements_build'
        self.lut = pd.read_csv(sb / 'crisis_lut.csv', dtype=str, keep_default_na=False)
        self.v2 = pd.read_csv(CRISES_CSV, dtype=str, keep_default_na=False)
        hs = pd.read_csv(CSUMF / '08_inputs' / 'HSall_members.csv', dtype=str, keep_default_na=False)
        hs = hs[hs.chamber.isin(['House', 'Senate'])].copy()
        hs['congress'] = hs.congress.astype(int); hs['icpsr'] = hs.icpsr.astype(int)
        hs['chx'] = hs.chamber.str[0]
        hs['lastn'] = hs.bioname.str.split(',').str[0].map(ascii_key)
        hs['given'] = hs.bioname.str.split(',').str[1].fillna('').str.strip()
        self.hs = hs
        self.hs_idx = {(r.congress, r.icpsr, r.chx): r for r in hs.itertuples()}
        self.hs_any = {}
        for r in hs.itertuples(): self.hs_any.setdefault((r.congress, r.icpsr), r)
        ca = pd.read_csv(CSUMF / '07_aux' / 'committee_assignments.csv', dtype=str, keep_default_na=False)
        self.ca = {(int(r.congress), int(r.icpsr)): {c: getattr(r, c) for c in C4} for r in ca.itertuples()}
        self.recent = self._recent_map()
        ld = pd.read_csv(CSUMF / '07_aux' / 'leadership.csv', dtype=str, keep_default_na=False)
        self.lead = {(int(r.congress), int(r.icpsr)): r.leadership for r in ld.itertuples()}
        self.house_ml = {}
        for cg, sur, st, f, to in HOUSE_ML:
            p = hs[(hs.congress == cg) & (hs.chx == 'H') & (hs.state_abbrev == st) & (hs.lastn == ascii_key(sur))]
            if p.icpsr.nunique() == 1:
                self.house_ml.setdefault((cg, int(p.icpsr.iloc[0])), []).append((f, to))
        inst = pd.read_csv(sb / 'inst_raw.csv', dtype=str, keep_default_na=False)
        inst = inst[(inst.icpsr != '') & (inst.cmte_foreign_affairs_relations != '')]
        self.inst_cmte = {}
        for pri, srcs in ((0, ('CR_crises_wide.csv', 'Quorum_crises_wide.csv')), (1, ('CR_wars_wide.csv', 'Quorum_wars_wide.csv'))):
            sub = inst[inst.src.isin(srcs)]
            for (ic, cg), g in sub.groupby(['icpsr', 'congress']):
                key = (int(cg), int(ic))
                if key in self.inst_cmte: continue
                combos = g[C4].drop_duplicates()
                if len(combos) == 1: self.inst_cmte[key] = combos.iloc[0].to_dict()

    def _recent_map(self):
        rr = pd.read_csv(CSUMF / '07_aux' / 'committee_assignments_recent.csv', dtype=str, keep_default_na=False)
        out = {}
        hs = self.hs[self.hs.congress >= 116]
        for r in rr.itertuples():
            cg = int(r.congress)
            p = hs[(hs.congress == cg) & (hs.chx == r.chamber) & (hs.state_abbrev == r.state)]
            key = ascii_key(r.last)
            c = p[p.lastn == key]
            if len(c) == 0:   # compound roster keys (GLUESENKAMPPEREZ)
                c = p[[(k in key or key in k) and len(k) >= 4 for k in p.lastn]]
            if c.icpsr.nunique() > 1:
                f = ascii_key(r.first)[:3]
                c = c[[ascii_key(g).startswith(f) or f in ascii_key(g) for g in c.given]]
            if c.icpsr.nunique() != 1: continue
            d = {k: (getattr(r, k) or 'Not_Member') for k in C4}
            out[(cg, int(c.icpsr.iloc[0]))] = d
        return out

    @lru_cache(maxsize=None)
    def crisis(self, cid):
        cid = str(cid)
        rows = self.lut[self.lut.crisis_id == cid]
        if len(rows):
            r0 = rows.iloc[0].to_dict()
            d = {k: r0[k] for k in CRISIS_COLS}
            cr = rows[rows.corpus == 'CR']; q = rows[rows.corpus == 'Quorum']
            d['era'] = cr.era.iloc[0] if len(cr) else ''
            d['_periods'] = tuple(sorted(set(q.period))) if len(q) else ()
            d['_src'] = 'masters'
            return d
        v = self.v2[self.v2.crisno == cid]
        if not len(v): return None
        v0 = v.iloc[0]
        return dict(crisis_name=v0.crisname, era=v0.era if v0.corpus == 'CR' else '', period='', start_date=v0.start_date,
                    end_date=v0.end_date, us_force_init=v0.US_force_init, us_escalation=v0.US_high_act,
                    escalation_label=v0.escalation_label, us_deaths='', continuing_war=v0.continuing_war,
                    _periods=tuple(sorted(set(v[v.corpus == 'Quorum'].period))), _src='CSUMF_Crises_v2')

    def crisis_fields(self, cid, date):
        c = self.crisis(cid)
        if c is None: return None
        d = {k: c[k] for k in CRISIS_COLS}
        ps = c['_periods']
        if ps:
            if len(ps) == 1: d['period'] = ps[0]
            else: d['period'] = 'pre_2000' if date < '2000-01-01' else ('post_2022' if date >= '2022-04-01' else '2000_2022')
        else: d['period'] = ''
        s = dt.date.fromisoformat(c['start_date']); e = dt.date.fromisoformat(c['end_date']); x = dt.date.fromisoformat(date)
        if s - dt.timedelta(days=90) <= x < s: d['crisis_status'] = 'pre_crisis'
        elif s <= x <= e: d['crisis_status'] = 'during_crisis'
        elif x < s: d['crisis_status'] = 'before_window'
        else: d['crisis_status'] = 'post_crisis'
        fi = c['us_force_init']
        d['combat_status'] = 'post_combat' if fi and date >= fi else 'pre_combat'
        return d

    def leadership(self, cg, ic, chx, date):
        if cg == 107 and ic in (14031, 14617):
            for f, to, maj, majr, mn, mnr in C107:
                if f <= date < to: return majr if ic == maj else mnr
        role = self.lead.get((cg, ic))
        if role: return role
        for f, to in self.house_ml.get((cg, ic), []):
            if (f is None or date >= f) and (to is None or date < to): return 'Majority_Leader'
        return 'Not_Leader'

    def committees(self, cg, ic):
        if (cg, ic) in self.inst_cmte: return dict(self.inst_cmte[(cg, ic)]), 'masters'
        if cg >= 116:
            if (cg, ic) in self.recent: return dict(self.recent[(cg, ic)]), 'roster_116_119'
            return {c: 'Not_Member' for c in C4}, 'roster_116_119_absent'
        if (cg, ic) in self.ca: return dict(self.ca[(cg, ic)]), 'committee_assignments'
        return {c: 'Not_Member' for c in C4}, 'committee_assignments_absent'

    @staticmethod
    def fp_elite(chx, cm, lead):
        if lead in ('Speaker', 'Minority_Leader') or (lead == 'Majority_Leader' and chx == 'S'): return True
        if any(cm[c] in ('Chair', 'Ranking_Member') for c in C4): return True
        if chx == 'S' and (cm['cmte_foreign_affairs_relations'] == 'Member' or cm['cmte_armed_services'] == 'Member'): return True
        return False

    def person(self, ic, date, chamber_hint=''):
        """Identity + institutional columns for an ICPSR on a date. Returns (dict, note)."""
        cg = congress_of(date)
        chx = {'Senate': 'S', 'House': 'H', 'S': 'S', 'H': 'H'}.get(chamber_hint, '')
        r = self.hs_idx.get((cg, ic, chx)) if chx else None
        if r is None: r = self.hs_any.get((cg, ic))
        if r is None:   # turn dated just outside the member's service (e.g. hearing published after term)
            for k in (cg - 1, cg + 1):
                r = self.hs_idx.get((k, ic, chx)) if chx else None
                r = r or self.hs_any.get((k, ic))
                if r is not None: cg = k; break
        if r is None: return None, 'icpsr_not_in_voteview'
        # HSall stores some codes as '100.0' / '200.0' (Congress 115+); read them as numbers (Dec 9 audit, F1)
        try: pc = int(float(r.party_code))
        except ValueError: pc = None
        party = {100: 'D', 200: 'R'}.get(pc, 'I')
        try: dist = str(int(float(r.district_code)))
        except ValueError: dist = ''
        out = dict(bioname=r.bioname, icpsr=str(ic), state=r.state_abbrev,
                   district='0' if r.chx == 'S' else dist, party=party, chamber=r.chx)
        cm, src = self.committees(cg, ic)
        lead = self.leadership(cg, ic, r.chx, date)
        out.update(cm); out['leadership'] = lead
        out['fp_elite'] = str(self.fp_elite(r.chx, cm, lead))
        out['_delegate'] = r.chx == 'H' and r.state_abbrev in DELEGATE_STATES   # masters drop delegates (step26/32)
        return out, src
