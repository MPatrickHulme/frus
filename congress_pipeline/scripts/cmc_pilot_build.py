"""Cuban Missile Crisis (crisis 196) pilot of the CSUMF-layout statement dataset across every source (2026-12-07).

Michael (Dec 7): "do CMC for everything as a pilot". One 102-column file in the CR_/Quorum_crises_wide layout with all
the new media for crisis 196, label columns empty, plus one war_batch corpus per prompt family.

Sources and units (window = masters' rule: pre_crisis 1962-07-18..10-15, during_crisis 10-16..11-20):
  Hearings   committee hearing / executive-session / unpublished-transcript turns, from the built hearings file
             (hearings_core_related_csumf.csv, crisis 196 rows; previous turn from the sidecar).        family first
  Tapes      lawmakers' turns in the Kennedy Presidential Recordings (Miller Center vols 2-3, Michael's PDFs),
             re-parsed here in sequence so the previous speaker's turn can be shown.                 family first
  CQ         CQ Almanac 1962 paragraphs that name a lawmaker and a crisis term (cq_statements_crisis.csv), one row
             per article x paragraph x lawmaker; date = the last "Month Day" in the paragraph or before it. family third
  FRUS       FRUS 1961-63 documents dated in the window that mention a sitting member of the 87th Congress
             (title + surname, or a glossary entry describing a Senator / Representative); one row per document x
             lawmaker; passage = the paragraphs naming the lawmaker (editorial notes dropped).          family third
  Presidency Kennedy's public statements in the window that matched the crisis terms (American Presidency Project
             excerpts, presidency_project/replication/raw_harvest/196.json); one row per document.     family pres
Rows under 100 characters are dropped (as for hearings). Newspapers are left out (ProQuest HNP on hold until TDM
Studio).
  Bills      ProQuest Congressional Bill Profiles from the 'Cuba' search (1962-63), introduced in the window; coded once
             per bill (corpus speech_id = 196:bill-<id>), one 102-column row per sponsor/cosponsor.        family bill
  Reports    the 1962 Cuba committee reports (S. Rept. 87-2111, H. Rept. 87-2441) carry no minority/additional views,
             so no report rows for this crisis (report_views.csv).

Usage: python3 cmc_pilot_build.py OUTDIR
"""
import csv, gzip, json, re, sys, html
from pathlib import Path
import pandas as pd
from lxml import etree
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
from csumf_lookups import Lookups, C4
from build_statements_csumf import COLS, clean as hclean, cut as hcut, UNMATCHED_DROP
from statements_hearings_parse import parse_full
import cmc_tapes_parse as TP
csv.field_size_limit(10 ** 9)

CID = '196'
PROJ = Path('/mnt/project-files')
HFILE = Path('/home/user/sb/final/hearings_core_related_csumf.csv')
SIDE = PROJ / 'congress_pipeline/statements_csumf/hearings_core_related/hearings_core_related_sidecar.csv.gz'
TAPES_TXT = Path('/home/user/cmc_full/txt')
FRUS_VOLS = Path('/home/user/frus/volumes')
CQ = PROJ / 'congress_pipeline/cq_all'
APP = PROJ / 'presidency_project/replication/raw_harvest/196.json'
KW = dict(quoting=csv.QUOTE_ALL, doublequote=True, lineterminator='\n')
MONTHS = {m: i for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}
DOC = {'tape': 'White House meeting remarks (recording transcript)',
       'cq': 'CQ Almanac account of a lawmaker (third person)',
       'frus': 'Government record of a lawmaker (FRUS, third person)',
       'pres': 'Presidential public statement',
       'bill': 'Bill or resolution introduced in Congress (text)',
       'bill_sum': 'Bill or resolution introduced in Congress (official summary only)'}
PQP = HERE.parent / 'data' / 'pq_pilots' / 'in'   # ProQuest pilot-crisis searches + bill harvest (pq_pilots_add.py)
L = Lookups()


def base_row(date):
    cf = L.crisis_fields(CID, date)
    row = {k: '' for k in COLS}; row.update(cf)
    row.update(crisis_id=CID, date=date, is_social='False', human_labeled='0')
    return row, cf['crisis_status'] in ('pre_crisis', 'during_crisis')


def person_row(row, icpsr, date, chamber=''):
    pers, src = L.person(int(icpsr), date, chamber)
    if pers is None or pers.pop('_delegate'): return None
    row.update(pers)
    return src


def norm(t):
    return re.sub(r'\s+', ' ', html.unescape(str(t))).strip()


# ------------------------------------------------------------------ hearings (already built)
def hearings():
    side = {}
    with gzip.open(SIDE, 'rt') as f:
        for r in csv.DictReader(f):
            if r['uid'].startswith(CID + ':'): side[r['uid']] = r
    out = []
    for ch in pd.read_csv(HFILE, dtype=str, keep_default_na=False, chunksize=50000):
        for r in ch[ch.crisis_id == CID].to_dict('records'):
            s = side.get(r['uid'], {})
            out.append((r, dict(source='hearings', family='first', doc_id=s.get('hearing_id', ''), doc_title=s.get('hearing_title', ''),
                                prev_context=s.get('prev_text', ''), prev_label=s.get('prev_label', ''), target='', url='',
                                match=s.get('match_method', ''))))
    return out


LOCAL_HEARINGS = [   # hearings missing from the ProQuest collection, OCR of Michael's PDFs (Transcript Evi/Cuba 1962)
    dict(id='hrg-1962-sas-0016', published='1962-09-10', committee='Committee on Armed Services. Senate',
         title='Authorizing the President to order units and members in the Ready Reserve to active duty (S.J.Res. 224)',
         file='HRG-1962-SAS-0016.txt')]


def local_hearings():
    out = []
    for h in LOCAL_HEARINGS:
        h = dict(h, text=(TAPES_TXT / h['file']).read_text())
        for r in parse_full(h):
            if r['icpsr'] == '' and r['label_title'] in UNMATCHED_DROP: continue
            text, cutwhy = hcut(hclean(r['statement_full']))
            if len(text) < 100 or not r['icpsr']: continue
            date = r['session_date']
            row, inw = base_row(date)
            if person_row(row, r['icpsr'], date, r['chamber']) is None: continue
            sid = f"{h['id']}_t{int(r['turn_index']):04d}"
            row.update(uid=f'{CID}:{sid}', corpus='Hearings', speaker_id=f"icpsr:{r['icpsr']}", lawmaker=r['lawmaker_matched'],
                       text=text, document_type='Committee hearing remarks (transcript)')
            out.append((row, dict(source='local_pdf_hearing', family='first', doc_id=h['id'], doc_title=h['title'],
                                  prev_context=hclean(r['prev_text']), prev_label=r['prev_label'], target='', url='',
                                  match=r['match_method'], page=r['page'])))
    return out


# ------------------------------------------------------------------ tapes
def tapes():
    known = pd.read_csv(PROJ / 'cmc_pilot/cmc_full/tapes_lawmaker_turns.csv', dtype=str, keep_default_na=False)
    who = {}
    for r in known.itertuples():
        who[(r.file, r.speaker_label)] = r
    out = []
    for stem, date in TP.FILES.items():
        pg = TP.pages((TAPES_TXT / f'{stem}.txt').read_text())
        buf, starts = '', []
        for no, title, body in pg:
            starts.append((len(buf), no, title)); buf += body + '\n'
        marks = [m for m in TP.LABEL.finditer(buf) if len(m.group('l').split()) <= 3]
        seq = []
        for k, m in enumerate(marks):
            end = marks[k + 1].start() if k + 1 < len(marks) else len(buf)
            body = re.split(r'\n\s*\n(?=[A-Z][a-z])', buf[m.end():end])[0]
            txt = TP.clean(body)
            if not txt: continue
            st = max((s for s in starts if s[0] <= m.start()), key=lambda s: s[0])
            seq.append((m.group('l'), txt, st[1], st[2]))
        for i, (lab, txt, page, meeting) in enumerate(seq):
            p = who.get((stem, lab))
            if p is None or not p.icpsr or len(txt) < 100: continue
            row, inw = base_row(date)
            src = person_row(row, p.icpsr, date, p.chamber)
            if src is None: continue
            prev = f'{seq[i - 1][0]}: {seq[i - 1][1]}' if i else ''
            row.update(uid=f'{CID}:tape-{date}_t{i:04d}', corpus='Tapes', speaker_id=f'icpsr:{p.icpsr}', lawmaker=p.lawmaker,
                       text=txt, document_type=DOC['tape'])
            out.append((row, dict(source='kennedy_tapes', family='first', doc_id=stem, doc_title=meeting, prev_context=prev[-1500:],
                                  prev_label=seq[i - 1][0] if i else '', target='', url='', match=p.match_method, page=page)))
    return out


# ------------------------------------------------------------------ CQ Almanac
DATE_RE = re.compile(r'\b(Jan|Feb|March|Mar|April|Apr|May|June|July|Aug|Sept|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})\b')


def last_date(text, year):
    ds = [(MONTHS[m.group(1)[:3].lower()], int(m.group(2))) for m in DATE_RE.finditer(text)]
    ds = [d for d in ds if 1 <= d[1] <= 31]
    return f'{year}-{ds[-1][0]:02d}-{ds[-1][1]:02d}' if ds else None


def cq():
    s = pd.read_csv(CQ / 'cq_statements_crisis.csv', dtype=str, keep_default_na=False)
    s = s[(s.crisno == CID) & s.doc_id.str.startswith('cqal62') & (s.crisis_term_in_para == '1') & (s.icpsr != '')]
    docs = {}
    for l in gzip.open(CQ / 'cq_docs.jsonl.gz', 'rt'):
        d = json.loads(l)
        if d['id'] in set(s.doc_id): docs[d['id']] = d
    out = []
    for (doc, ic, pi), g in s.groupby(['doc_id', 'icpsr', 'para_idx']):
        paras = [p for p in re.split(r'\n\s*\n', docs[doc]['text']) if p.strip()]
        pi = int(pi); para = norm(paras[pi])
        date = None
        for j in range(pi, -1, -1):   # this paragraph's last date, else the nearest earlier paragraph's
            date = last_date(paras[j], 1962)
            if date: break
        date = date or '1962-12-31'
        row, inw = base_row(date)
        src = person_row(row, ic, date, g.chamber.iloc[0])
        if src is None: continue
        prev = norm(paras[pi - 1]) if pi else ''
        row.update(uid=f'{CID}:{doc}_p{pi:03d}_{ic}', corpus='CQ', speaker_id=f'icpsr:{ic}', lawmaker=g.lawmaker_matched.iloc[0],
                   text=para, document_type=DOC['cq'])
        out.append((row, dict(source='cq_almanac', family='third', doc_id=doc, doc_title=docs[doc]['title'], prev_context=prev[-1500:],
                              prev_label='', target=g.lawmaker_matched.iloc[0], target_text=g.lawmaker_text.iloc[0], url='',
                              match=g.match_method.iloc[0], date_source='paragraph' if last_date(paras[pi], 1962) else 'earlier_paragraph')))
    return out


# ------------------------------------------------------------------ FRUS
T = '{http://www.tei-c.org/ns/1.0}'
FX = '{http://history.state.gov/frus/ns/1.0}'
XID = '{http://www.w3.org/XML/1998/namespace}id'
TITLE = re.compile(r"\b(?:Senators?|Sen\.|Congressm[ae]n|Representatives?|Rep\.|Speaker|Chairman)\s+((?:[A-Z][a-z]+\s+)?(?:[A-Z]\.\s*)*(?:Mc|Mac|O')?[A-Z][a-zA-Z'\-]+)")
AND_NAME = re.compile(r"\bSenators\s+[A-Z][a-zA-Z'\-]+((?:\s*,\s*[A-Z][a-zA-Z'\-]+)*\s*,?\s+and\s+[A-Z][a-zA-Z'\-]+)")
STATES = {v: k for k, v in TP.STATES.items()}
NOT_SURNAMES = {'Committee', 'Of', 'The', 'From', 'Elect', 'Fulbright\'s'}


def ptext(p):
    for n in p.iter(T + 'note'):
        n.getparent().remove(n) if n.getparent() is not None else None
    return ' '.join(''.join(p.itertext()).split())


def frus():
    """Lawmakers named in FRUS documents dated in the window. A member counts in a document when (a) the document tags
    a person whose volume glossary entry describes a Senator / Representative of the state, (b) the text gives a title
    and surname ("Senator Russell", "Speaker McCormack") that identify one sitting member, or (c) a bare surname of a
    member who is identified by (a) or (b) somewhere in the same volume, in a document that has congressional terms.
    Surnames shared with non-members in the glossary (e.g. General Taylor, Bertrand Russell) need a title in the
    paragraph. Passage = the paragraphs that name the member (tag, title or surname), notes removed."""
    hs = L.hs[L.hs.congress == 87]
    by_sur = {}
    for r in hs.itertuples():
        by_sur.setdefault(r.lastn, []).append(r)
    out, seen = [], set()
    vols = {}
    for vid in ['frus1961-63v10', 'frus1961-63v10-12mSupp', 'frus1961-63v11', 'frus1961-63v06']:
        tree = etree.parse(str(FRUS_VOLS / f'{vid}.xml'), etree.XMLParser(huge_tree=True, recover=True))
        gl = {}
        for it in tree.iter(T + 'item'):
            p = it.find(f'.//{T}persName')
            if p is not None and p.get(XID):
                gl[p.get(XID)] = ' '.join(''.join(it.itertext()).split())
        nonmember = {L_key(g.split(',')[0].split()[-1]) for g in gl.values()
                     if g and not re.search(r'(?:Democratic|Republican) (?:Senator|Representative|Congressman)', g)}
        gmem = {}   # glossary id -> (icpsr, surname): "Democratic Senator from Georgia" style entries only
        for ref, g in gl.items():
            m = re.search(r'(?:Democratic|Republican)\s+(?:U\.S\.\s+)?(Senator|Representative|Congressman)\b.*?\bfrom ([A-Z][a-z]+(?: [A-Z][a-z]+)?)', g)
            if not m or m.group(2) not in TP.STATES: continue
            sur = g.split(',')[0].split()[-1]
            ch = 'S' if m.group(1) == 'Senator' else 'H'
            pool = [r for r in by_sur.get(L_key(sur), []) if r.chx == ch and r.state_abbrev == TP.STATES[m.group(2)]]
            if len(pool) == 1: gmem[ref] = (pool[0].icpsr, sur)
        alld = []
        for d in tree.iterfind(f'.//{T}div[@type="document"]'):
            dmin = (d.get(FX + 'doc-dateTime-min') or '')[:10]; dmax = (d.get(FX + 'doc-dateTime-max') or '')[:10]
            h = d.find(T + 'head'); head = ' '.join(''.join(h.itertext()).split()) if h is not None else ''
            refs = set(x.lstrip('#') for x in d.xpath('.//t:persName/@corresp', namespaces={'t': T[1:-1]}))
            pel = []
            for p in d.iter(T + 'p'):
                pr = set(x.lstrip('#') for x in p.xpath('.//t:persName/@corresp', namespaces={'t': T[1:-1]}))
                pel.append((ptext(p), pr))
            pel = [(t, r) for t, r in pel if t]
            alld.append((d.get(XID), dmin, dmax, head, refs, pel, ' '.join(t for t, _ in pel)))
        vols[vid] = (gl, nonmember, gmem, alld)
    # members named with a title anywhere in the four volumes (any date) -> may be found by bare surname
    titled = {}
    for vid, (gl, nonmember, gmem, alld) in vols.items():
        for ic, sur in gmem.values(): titled[ic] = sur
        for did, dmin, dmax, head, refs, pel, body in alld:
            for m in TITLE.finditer(body):
                sur = re.sub(r"'s?$", '', m.group(1).split()[-1])
                pool = by_sur.get(L_key(sur), [])
                if sur not in NOT_SURNAMES and len({r.icpsr for r in pool}) == 1: titled[pool[0].icpsr] = sur
            for m in AND_NAME.finditer(body):
                for sur in re.findall(r"[A-Z][a-zA-Z'\-]+", m.group(1)):
                    pool = by_sur.get(L_key(sur), [])
                    if len({r.icpsr for r in pool}) == 1: titled[pool[0].icpsr] = sur
    given = {r.icpsr: set(re.findall(r"[A-Z][a-z]+", r.given)) for r in hs.itertuples()}
    OKPRE = {'Senator', 'Senators', 'Sen', 'Chairman', 'Speaker', 'Congressman', 'Congressmen', 'Representative',
             'Representatives', 'Rep', 'Mr', 'Leader', 'Whip', 'and', 'Messrs'}

    def bare(sur, ic, t):   # surname as a word, not preceded by someone else's first name ("Bertrand Russell")
        for m in re.finditer(r"(?:\b([A-Z][a-z]+)\.?\s+)?\b" + re.escape(sur) + r"\b", t):
            if m.group(1) is None or m.group(1) in OKPRE or m.group(1) in given.get(ic, set()): return True
        return False

    for vid, (gl, nonmember, gmem, alld) in vols.items():
        docs = []
        for did, dmin, dmax, head, refs, pel, body in alld:
            if not ('1962-07-18' <= dmin <= '1962-11-20') or not (dmax and dmax <= '1962-11-20'): continue
            if vid != 'frus1961-63v11' and not re.search(r'Cuba|Castro|missile|quarantine|blockade', body, re.I): continue
            docs.append((did, dmin, head, refs, pel, body))
        volmem = titled
        for did, dmin, head, refs, pel, body in docs:
            cands = {}
            for ref in refs:
                if ref in gmem: cands[gmem[ref][0]] = (gmem[ref][1], 'glossary', ref)
            for m in TITLE.finditer(body):
                sur = re.sub(r"'s?$", '', m.group(1).split()[-1])
                pool = by_sur.get(L_key(sur), [])
                if sur not in NOT_SURNAMES and len({r.icpsr for r in pool}) == 1 and pool[0].icpsr not in cands:
                    cands[pool[0].icpsr] = (sur, 'title_surname', None)
            for m in AND_NAME.finditer(body):
                for sur in re.findall(r"[A-Z][a-zA-Z'\-]+", m.group(1)):
                    pool = by_sur.get(L_key(sur), [])
                    if len({r.icpsr for r in pool}) == 1 and pool[0].icpsr not in cands:
                        cands[pool[0].icpsr] = (sur, 'title_surname', None)
            if B_CONG.search(body):
                for ic, sur in volmem.items():
                    if ic in cands or L_key(sur) in nonmember: continue
                    if bare(sur, ic, body): cands[ic] = (sur, 'volume_surname', None)
            for ic, (sur, how, ref) in cands.items():
                amb = L_key(sur) in nonmember
                titled_re = re.compile(r"\b(?:Senators?|Sen\.|Congressm[ae]n|Representatives?|Rep\.|Speaker|Chairman)\s+(?:[A-Z][a-z]+\s+)?(?:[A-Z]\.\s*)*" + re.escape(sur) + r"\b")
                hit = [i for i, (t, pr) in enumerate(pel)
                       if (ref and ref in pr) or (titled_re.search(t)) or (not amb and bare(sur, ic, t))]
                if not hit: continue
                parts, last = [], None
                for i in hit:
                    if last is not None and i > last + 1: parts.append('[...]')
                    parts.append(pel[i][0]); last = i
                text = ' '.join(parts)
                if len(text) < 100 or (vid, did, ic) in seen: continue
                seen.add((vid, did, ic))
                row, inw = base_row(dmin)
                if person_row(row, ic, dmin) is None: continue
                row.update(uid=f'{CID}:{vid}-{did}_{ic}', corpus='FRUS', speaker_id=f'icpsr:{ic}', lawmaker=name_of(ic), text=text,
                           document_type=DOC['frus'])
                out.append((row, dict(source='frus', family='third', doc_id=f'{vid}/{did}', doc_title=head, prev_context='', prev_label='',
                                      target=name_of(ic), target_text=sur, url=f'https://history.state.gov/historicaldocuments/{vid}/{did}',
                                      match=how)))
    return out


B_CONG = re.compile(r"\b(Congress\w*|Senat\w+|Representatives?|Rep\.|Sen\.|lawmakers?|Capitol Hill|legislat\w+|Committee|House of Representatives|Speaker|bipartisan|joint resolution|congressional|leadership|the leaders|Majority Leader|Minority Leader)\b")


def L_key(s):
    from csumf_lookups import ascii_key
    return ascii_key(s)


def name_of_row(row):
    bn = (row.get('bioname') or '').split(',')
    last = bn[0].strip().title().replace("Mcc", "McC").replace("Mcd", "McD").replace("Mcg", "McG")
    given = bn[1].strip() if len(bn) > 1 else ''
    given = re.sub(r'\s*\(([^)]+)\)', '', given).split()  # drop nicknames in parentheses
    return f"{given[0] if given else ''} {last}".strip()


def name_of(ic):
    r = L.hs[(L.hs.congress == 87) & (L.hs.icpsr == int(ic))].iloc[0]
    last, given = r.bioname.split(',')[0].title(), r.given
    return f'{given} {last}'.strip()


# ------------------------------------------------------------------ bills and resolutions
def bills():
    """One coded unit per bill (corpus row speech_id = 196:bill-<id>); one 102-column row per bill x sponsor/cosponsor
    (uid = 196:bill-<id>-<icpsr>) carrying the same text. Text = earliest ProQuest bill-text version (pdf.js OCR layer);
    the ProQuest summary when no text was collected (only war-relevant bills were fetched). Date = introduced."""
    from csp import ids
    S = json.load(open(PQP / 'pq_pilots_bills_reports_search.json'))
    H = json.load(open(PQP / 'pq_pilots_cosponsors.json'))['b']
    TT = json.load(open(PQP / 'pq_pilots_billtext.json'))['t']
    m = ids.members(); m['bio'] = m.bioguide_id.astype(str).str.upper()
    mk = m.drop_duplicates(['bio', 'congress']).set_index(['bio', 'congress'])
    out = []
    for r in S['recs']['bill|196|Cuba']:
        uri, date = r['uri'], r['pub']
        bid = uri.rsplit('/', 1)[1]
        vs = sorted([v for v in (TT.get(uri) or {}).get('versions', []) if v.get('text')], key=lambda v: v.get('pubDate') or '')
        if vs:
            text, dt, ver = norm(vs[0]['text'].replace('\f', ' ')), DOC['bill'], vs[0].get('title', '')
        else:
            text, dt, ver = f"{r.get('cite')}: {norm(r.get('summary') or '')}", DOC['bill_sum'], 'summary'
        h = H.get(uri) or {}
        people = ([('sponsor', h['p'])] if h.get('p') else [('sponsor', [r.get('spBio') or '', r.get('sp') or ''])]) + \
                 [('cosponsor', c) for c in (h.get('c') or [])]
        cg = int(r['congress'])
        for role, pp in people:
            bio = (pp[0] or '').upper()
            if not bio or (bio, cg) not in mk.index: continue
            ic = int(mk.loc[(bio, cg)].icpsr)
            row, inw = base_row(date)
            if person_row(row, ic, date) is None: continue
            row.update(uid=f'{CID}:bill-{bid}-{ic}', corpus='Bills', speaker_id=f'icpsr:{ic}', lawmaker=pp[1],
                       text=text, document_type=dt)
            out.append((row, dict(source='proquest_bills', family='bill', doc_id=bid, doc_title=r.get('cite'), url=uri,
                                  target=role, match='bioguide+congress', page=ver, prev_context='', prev_label='',
                                  unit=f'{CID}:bill-{bid}')))
    return out


# ------------------------------------------------------------------ presidential statements
def presidency():
    d = json.load(open(APP))
    out = []
    for x in d['docs']:
        date = x['iso_date'][:10]
        text = norm(x['excerpt'])
        if len(text) < 100: continue
        row, inw = base_row(date)
        row.update(uid=f"{CID}:app-{x['node']}", corpus='Presidency', speaker_id='president:Kennedy', lawmaker=x['person'],
                   party='D', text=text, document_type=DOC['pres'])
        out.append((row, dict(source='presidency_project', family='pres', doc_id=x['node'], doc_title=x['title'], prev_context='',
                              prev_label='', target='', url=x['url'], match='', excerpt_is_full=x.get('excerpt_is_full', ''))))
    return out


SIDECOLS = ['uid', 'unit', 'source', 'family', 'doc_id', 'doc_title', 'url', 'target', 'target_text', 'match', 'date_source', 'page',
            'excerpt_is_full', 'in_window', 'prev_label', 'prev_context']


def main(outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    allrows = []
    for name, fn in [('hearings', hearings), ('local_hearings', local_hearings), ('tapes', tapes), ('cq', cq), ('frus', frus), ('presidency', presidency), ('bills', bills)]:
        rs = fn(); print(name, len(rs), flush=True); allrows += rs
    fm = open(out / 'cmc_pilot_csumf.csv', 'w', newline='', encoding='utf-8')
    fo = open(out / 'cmc_pilot_csumf_outside_window.csv', 'w', newline='', encoding='utf-8')
    wm, wo = csv.writer(fm, **KW), csv.writer(fo, **KW)
    wm.writerow(COLS); wo.writerow(COLS)
    side = open(out / 'cmc_pilot_sidecar.csv', 'w', newline='', encoding='utf-8')
    ws = csv.DictWriter(side, SIDECOLS, extrasaction='ignore', **KW); ws.writeheader()
    corp = {}
    n = dict(main=0, outside=0)
    for row, s in allrows:
        inw = row['crisis_status'] in ('pre_crisis', 'during_crisis')
        (wm if inw else wo).writerow([row[k] for k in COLS]); n['main' if inw else 'outside'] += 1
        s = dict(s, uid=row['uid'], in_window=int(inw)); ws.writerow(s)
        if not inw: continue
        bn = (row.get('bioname') or '').split(',')
        if s['family'] == 'bill':   # coded once per bill: first row of the bill carries the unit; the rest share its label
            if any(c['speech_id'] == s['unit'] for c in corp.get('bill', [])): continue
        tgt = s.get('target', '')
        if s['family'] == 'third':  # name the target with a title, as the passage would ("Sen. Kenneth Keating")
            tgt = f"{'Sen.' if row['chamber'] == 'S' else 'Rep.'} {name_of_row(row)}"
        corp.setdefault(s['family'], []).append(dict(
            speech_id=s.get('unit') or row['uid'], date=row['date'], chamber=row['chamber'], lastname=bn[0], firstname=bn[1].strip() if len(bn) > 1 else '',
            party=row['party'], state=row['state'], speakerid=row['icpsr'], crisis_id=CID, crisis_name=row['crisis_name'],
            start_date=row['start_date'], end_date=row['end_date'], document_type=row['document_type'], text=row['text'],
            prev_context=s.get('prev_context', ''), target=tgt, doc_title=s.get('doc_title', ''),
            lawmaker=row['lawmaker'], source=s['source']))
    for f in (fm, fo, side): f.close()
    for fam, rows in corp.items():
        pd.DataFrame(rows).to_csv(out / f'cmc_corpus_{fam}.csv', index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
        print('corpus', fam, len(rows))
    print(n)


if __name__ == '__main__':
    main(sys.argv[1])
