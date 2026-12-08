"""Flag statement rows dated when the attributed lawmaker was not serving in Congress (2026-12-08).

Why: third-person sources (FRUS, CQ) and parsed transcripts can attach a statement by a FORMER lawmaker who had moved
to an executive post (Ford as Vice President/President, Laird as Secretary of Defense, Dulles as Secretary of State,
Humphrey as Vice President) to that person's old ICPSR id. Those are executive-branch statements, not a lawmaker's.

Usage: python3 service_check.py OUT.csv CORPUS.csv [CORPUS.csv ...]
       python3 service_check.py terms TERMS.csv        (write the service table: icpsr,start,end)
  env TERMS      read the service table from TERMS.csv instead of the yaml files
  env LEGIS_DIR  folder with legislators-historical.yaml + legislators-current.yaml
                 (github.com/unitedstates/congress-legislators, CC0; default /home/user/sb/svc)
  env SLACK      days of grace outside a term (default 45: swearing-in gaps between terms, late certification)
Corpus columns used: speech_id, date, speakerid (ICPSR), lastname, firstname, document_type; CSUMF masters
(CR_/Quorum_*_wide.csv) work too: uid, date, icpsr, bioname, document_type.

Service intervals: every term in congress-legislators (plus any Voteview membership in a Congress that no listed
term overlaps, since the YAML misses some whole terms), by ICPSR (bioguide fallback through Voteview's HSall_members.csv,
env MEMBERS). That file records the actual end date for most departures (Dulles 1949-11-08, Humphrey 1964-12-29,
Muskie 1980-05-07) but the scheduled end for some mid-term resignations, so EARLY_EXIT below overrides those with
the date the member left (Bioguide). Add to EARLY_EXIT when a review turns up another case.
Presidential statements (document_type starting 'Presidential') are skipped: they are not lawmaker rows.
Writes OUT.csv: flagged rows (speech_id, date, speakerid, name, document_type, source file, reason, nearest term).
"""
import os, sys, datetime as dt
from pathlib import Path
import pandas as pd
import yaml

LEGIS = Path(os.environ.get('LEGIS_DIR', '/home/user/sb/svc'))
MEMBERS = os.environ.get('MEMBERS', '/home/user/sb/in/08_inputs/HSall_members.csv')
SLACK = dt.timedelta(days=int(os.environ.get('SLACK', '45')))
# icpsr: (left Congress, back in Congress or None); Bioguide dates of mid-term resignations to executive posts
EARLY_EXIT = {
    3268: ('1973-12-06', None),   # Gerald Ford: Vice President 1973-12-06
    5410: ('1969-01-21', None),   # Melvin Laird: Secretary of Defense 1969-01-22
}
EXTRA_TERMS = {8320: [('1941-01-03', '1942-12-07')]}   # James Scrugham's 77th-Congress House term, missing upstream


def legal_start(d):
    # Before the 20th Amendment (terms from 1935) a Congress's term began on March 4 of the odd year, but
    # congress-legislators dates a term from the day Congress first convened (often that December), so a member
    # quoted between March and the first sitting would look out of office.
    return dt.date(d.year, 3, 4) if d.year < 1935 and d.year % 2 == 1 and d > dt.date(d.year, 3, 4) else d


def congress_span(c):
    y = 1787 + 2 * c
    if c >= 74: return dt.date(y, 1, 3), dt.date(y + 2, 1, 3)
    return dt.date(y, 3, 4), (dt.date(1935, 1, 3) if c == 73 else dt.date(y + 2, 3, 4))


def intervals():
    L = []
    for f in ('legislators-historical.yaml', 'legislators-current.yaml'):
        L += yaml.load(open(LEGIS / f), Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader))
    T, B = {}, {}
    for p in L:
        tt = [(legal_start(dt.date.fromisoformat(t['start'])), dt.date.fromisoformat(t['end']),
               'House' if t['type'] == 'rep' else 'Senate') for t in p['terms']]
        if p['id'].get('bioguide'): B[p['id']['bioguide']] = tt
        if p['id'].get('icpsr') is not None: T.setdefault(int(p['id']['icpsr']), []).extend(tt)
    # Voteview gives party switchers a new ICPSR (Morse, Riegle, Thurmond, Shelby ...); congress-legislators keeps
    # one, so map every Voteview ICPSR to its bioguide id and take that person's terms.
    M = pd.read_csv(MEMBERS, usecols=['icpsr', 'bioguide_id', 'chamber'], dtype=str).dropna()
    for ic, bg in M[M.chamber != 'President'].drop_duplicates('icpsr')[['icpsr', 'bioguide_id']].itertuples(index=False):
        if int(ic) not in T and bg in B: T[int(ic)] = list(B[bg])
    # congress-legislators also misses some whole terms (Dirksen 1969, Bender 1953-54, Goodell 1967-68, Paul Jones
    # 1967-69): add each Voteview House/Senate membership (one Congress) that no listed term overlaps.
    # Voteview also lists members re-elected who died before the new Congress met (Rivers 1970, Ryan 1978): skip a
    # Congress that starts after the death year, and any Congress a listed term already touches (Truman 1945,
    # Biden 2009 left days into it). Overlap is checked within a chamber: a House Congress is filled even when the
    # member moved to the Senate during it (Bender 1954, Goodell 1968, Mead 1938).
    H = pd.read_csv(MEMBERS, usecols=['congress', 'chamber', 'icpsr', 'died'], dtype=str)
    H = H[(H.chamber != 'President') & H.icpsr.notna()]
    for c, ic, died, chamber in H[['congress', 'icpsr', 'died', 'chamber']].drop_duplicates(
            ['congress', 'icpsr', 'chamber']).itertuples(index=False):
        s, e = congress_span(int(c)); tt = T.setdefault(int(ic), [])
        if isinstance(died, str) and died.strip() and int(float(died)) < s.year: continue
        if not any(ch == chamber and (min(b, e) - max(a, s)).days > 0 for a, b, ch in tt): tt.append((s, e, chamber))
    for ic, tt in EXTRA_TERMS.items():
        T.setdefault(ic, []).extend((dt.date.fromisoformat(a), dt.date.fromisoformat(b), '') for a, b in tt)
    for ic, (left, back) in EARLY_EXIT.items():
        left = dt.date.fromisoformat(left); back = dt.date.fromisoformat(back) if back else None
        new = []
        for s, e, ch in T.get(ic, []):
            if s <= left <= e: new.append((s, left, ch))
            elif back and s >= back: new.append((s, e, ch))
            elif e < left: new.append((s, e, ch))
        T[ic] = new
    return {ic: sorted({(s, e) for s, e, _ in tt}) for ic, tt in T.items()}


def load_terms():
    if os.environ.get('TERMS'):   # table written by `service_check.py terms` (no yaml needed, e.g. on the Mac)
        T = {}
        for ic, s, e in pd.read_csv(os.environ['TERMS'], dtype=str).itertuples(index=False):
            T.setdefault(int(ic), []).append((dt.date.fromisoformat(s), dt.date.fromisoformat(e)))
        return T
    return intervals()


def write_terms(out):
    T = intervals()
    pd.DataFrame([(ic, s, e) for ic, tt in sorted(T.items()) for s, e in sorted(tt)],
                 columns=['icpsr', 'start', 'end']).to_csv(out, index=False)
    print(len(T), 'ICPSR ids ->', out)


KEEP = {'speech_id', 'uid', 'date', 'speakerid', 'icpsr', 'lastname', 'firstname', 'bioname', 'document_type',
        'source', 'crisis_id'}


def main(out, *files):
    if out == 'terms': return write_terms(files[0])
    T = load_terms()
    rows = []
    for f in files:
        d = pd.read_csv(f, dtype=str, keep_default_na=False, usecols=lambda c: c in KEEP)
        # CSUMF masters (CR/Quorum *_wide.csv): uid, icpsr, bioname instead of speech_id, speakerid, names
        if 'speech_id' not in d: d['speech_id'] = d['uid']
        if 'speakerid' not in d: d['speakerid'] = d['icpsr'].str.replace(r'\.0$', '', regex=True)
        if 'lastname' not in d: d['lastname'], d['firstname'] = d.get('bioname', ''), ''
        if 'document_type' not in d: d['document_type'] = ''
        d = d[~d.document_type.str.startswith('Presidential') & d.speakerid.str.fullmatch(r'\d+')]
        for r in d.itertuples(index=False):
            try: day = dt.date.fromisoformat(r.date[:10])
            except ValueError: continue
            terms = T.get(int(r.speakerid))
            if not terms:
                reason, near = 'icpsr not in congress-legislators', ''
            elif any(s - SLACK <= day <= e + SLACK for s, e in terms):
                continue
            else:
                s, e = min(terms, key=lambda t: min(abs((day - t[0]).days), abs((day - t[1]).days)))
                reason = 'after last term' if day > max(e for _, e in terms) else \
                    'before first term' if day < min(s for s, _ in terms) else 'between terms'
                near = f'{s}..{e}'
            rows.append(dict(speech_id=r.speech_id, date=r.date, speakerid=r.speakerid,
                             name=f'{r.firstname} {r.lastname}'.strip(), document_type=r.document_type,
                             source=getattr(r, 'source', ''), file=f, reason=reason, nearest_term=near))
    R = pd.DataFrame(rows, columns=['speech_id', 'date', 'speakerid', 'name', 'document_type', 'source', 'file',
                                    'reason', 'nearest_term'])
    R.to_csv(out, index=False)
    print(len(R), 'rows flagged'); print(R.groupby(['reason']).size().to_string())
    if len(R): print(R.groupby(['name', 'speakerid']).size().sort_values(ascending=False).head(40).to_string())


if __name__ == '__main__':
    main(*sys.argv[1:])
