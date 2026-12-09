"""All-sources pilots of the CSUMF-layout statement dataset (2026-12-07): one 102-column file in the CR_/Quorum_crises_wide
layout per pilot, label columns empty, plus one war_batch corpus per prompt family. Generalises cmc_pilot_build.py
(Cuban Missile Crisis) to any set of crises; `python3 pilot_build.py cmc OUTDIR` reproduces the CMC files.

Pilots:
  cmc  196 Cuban Missiles (1962)
  vn   210 Vietnam (1964) [Tonkin Gulf], 213 Pleiku (1965), 10121 Vietnam Escalation (1965)   (Michael, Dec 7)

Sources and units (window = masters' rule per crisis: pre_crisis = 90 days before start, during = start..end; rows
outside every window go to *_outside_window.csv). A document that falls in several crises' windows gets one row per
crisis (uid prefix = crisis id), as in the masters.
  Hearings   committee hearing / executive-session / unpublished-transcript turns from the built hearings file
             (hearings_core_related_csumf.csv rows of the pilot crises; previous turn from the sidecar).   family first
  Tapes      (cmc only) lawmakers' turns in the Kennedy Presidential Recordings, re-parsed in sequence.       family first
  CQ         CQ Almanac paragraphs that name a lawmaker and a crisis term (cq_statements_crisis.csv rows of the
             pilot crises), one row per crisis x article x paragraph x lawmaker; date = the last "Month Day" in the
             paragraph or an earlier one.                                                                 family third
  FRUS       documents of the pilot's FRUS volumes dated inside a crisis window that name a sitting member of
             Congress (glossary entry, title + surname, or a volume-identified surname in a document with
             congressional terms); passage = the paragraphs naming the member.                            family third
  Presidency the President's public statements matched to the crisis (American Presidency Project harvest).
                                                                                                         family pres
  Bills      ProQuest Bill Profiles from the pilot searches, introduced in a window; one coded unit per crisis x
             bill; one 102-column row per sponsor / cosponsor.                                            family bill
  Reports    minority / additional / dissenting / supplemental views sections of committee reports linked to the
             crisis (reports_all); one unit per crisis x section, one row per matched signer.             family report
Rows under 100 characters are dropped. Newspapers are left out (ProQuest HNP on hold until TDM Studio).

Usage: python3 pilot_build.py cmc|vn OUTDIR
"""
import os, collections, csv, gzip, json, re, sys, html
from pathlib import Path
import pandas as pd
from lxml import etree
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
from csumf_lookups import Lookups, ascii_key
from build_statements_csumf import COLS, clean as hclean, cut as hcut, UNMATCHED_DROP
from statements_hearings_parse import parse_full
import cmc_tapes_parse as TP
csv.field_size_limit(10 ** 9)

PROJ = Path('/mnt/project-files')
DATA = HERE.parent / 'data'
HFILE = Path(os.environ.get('HFILE', '/home/user/sb/final23/hearings_core_related_csumf.csv'))   # v2.3 hearing build
SIDE = Path(os.environ.get('HSIDE', '/home/user/sb/final23/hearings_core_related_sidecar.csv.gz'))
TAPES_TXT = Path('/home/user/cmc_full/txt')
FRUS_VOLS = Path('/home/user/frus/volumes')
CQ = PROJ / 'congress_pipeline/cq_all'
APP_DIRS = [PROJ / 'presidency_project/replication/raw_harvest', PROJ / 'presidency_project/replication/full_run/raw_harvest']
PQP = DATA / 'pq_pilots' / 'in'
KW = dict(quoting=csv.QUOTE_ALL, doublequote=True, lineterminator='\n')
MONTHS = {m: i for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}
DOC = {'tape': 'White House meeting remarks (recording transcript)',
       'cq': 'CQ Almanac account of a lawmaker (third person)',
       'frus': 'Government record of a lawmaker (FRUS, third person)',
       'frus_auth': 'Letter or memorandum written by a lawmaker (FRUS)',
       'frus_recip': 'Letter or memorandum sent to a lawmaker (FRUS)',
       'pres': 'Presidential public statement',
       'bill': 'Bill or resolution introduced in Congress (text)',
       'bill_sum': 'Bill or resolution introduced in Congress (official summary only)',
       'report': 'Committee report, {kind} views'}
LOCAL_HEARINGS = [   # hearings missing from the ProQuest collection, OCR of Michael's PDFs (Transcript Evi/Cuba 1962)
    dict(cid='196', id='hrg-1962-sas-0016', published='1962-09-10', committee='Committee on Armed Services. Senate',
         title='Authorizing the President to order units and members in the Ready Reserve to active duty (S.J.Res. 224)',
         file='HRG-1962-SAS-0016.txt')]
PILOTS = {
    'cmc': dict(cids=['196'], president='Kennedy', tapes=True, local=LOCAL_HEARINGS, cq_prefix=('cqal62',), cq_terms=r'Cuba|Castro|missile|quarantine|blockade',
                frus_vols=['frus1961-63v10', 'frus1961-63v10-12mSupp', 'frus1961-63v11', 'frus1961-63v06'],
                frus_core={'frus1961-63v11'}, frus_terms=r'Cuba|Castro|missile|quarantine|blockade',
                pres_terms=r'Cuba|Castro|[Qq]uarantine|Havana'),
    'vn': dict(cids=['210', '213', '10121'], president='Johnson', tapes=False, local=[], cq_prefix=('cqal64', 'cqal65'), cq_terms=r'Viet|Tonkin|Southeast Asia|Indochin|Hanoi|Saigon|Pleiku|SEATO',
               frus_vols=['frus1964-68v01', 'frus1964-68v02', 'frus1964-68v03', 'frus1964-68v27', 'frus1964-68v28'],
               frus_core={'frus1964-68v01', 'frus1964-68v02', 'frus1964-68v03'},
               frus_terms=r'Viet|Indochin|Tonkin|Southeast Asia|Pleiku|Hanoi|Saigon',
               pres_terms=r'Viet|VIET|Indochin|Tonkin|Southeast Asia|Pleiku|Hanoi|Saigon|SEATO'),
    # Gulf War 1990-91 (crisis 393). No FRUS (1989-92 not published); bills from bills_all/.
    'gulf': dict(cids=['393'], president='Bush', tapes=False, local=[], cq_prefix=('cqal90', 'cqal91'),
                 cq_terms=r'Persian Gulf|Kuwait|Iraq|Saddam|Desert Shield|Desert Storm',
                 frus_vols=[], frus_core=set(), frus_terms=r'Iraq|Kuwait', bills_all=True,
                 pres_terms=r'Iraq|IRAQ|Kuwait|KUWAIT|Persian Gulf|PERSIAN GULF|Saddam|Desert Shield|Desert Storm'),
    # Dien Bien Phu 1954 (crisis 145): "united action" and the April 3 leadership meeting. FRUS 1952-54 Indochina
    # volume (two parts) is the core; East Asia and Geneva volumes as secondary. Bills from bills_all/.
    'dbp': dict(cids=['145'], president='Eisenhower', tapes=False, local=[], cq_prefix=('cqal54',),
                cq_terms=r'Indochin|Indo-China|Dien ?Bien ?Phu|Dienbienphu|Viet|Geneva|Southeast Asia|united action',
                frus_vols=['frus1952-54v13p1', 'frus1952-54v13p2', 'frus1952-54v12p1', 'frus1952-54v16'],
                frus_core={'frus1952-54v13p1', 'frus1952-54v13p2'},
                frus_terms=r'Indochin|Indo-China|Dien ?Bien ?Phu|Dienbienphu|Viet|Tonkin|Southeast Asia|united action',
                bills_all=True, nonmember_union=True,
                pres_terms=r'Indochin|INDOCHIN|Indo-China|INDO-CHINA|Dien ?Bien ?Phu|DIEN ?BIEN ?PHU|Dienbienphu|Viet|VIET|Southeast Asia|SOUTHEAST ASIA'),
    # Lebanon 1983-84 (Marines in the multinational force; War Powers resolution fight). No FRUS volume released yet.
    'leb': dict(cids=['10104'], president='Reagan', tapes=False, local=[], cq_prefix=('cqal83', 'cqal84'),
                cq_terms=r'Leban|Beirut|multinational force|Marines|War Powers|Gemayel',
                frus_vols=[], frus_core=set(), frus_terms=r'Leban|Beirut',
                pres_terms=r'Leban|LEBAN|Beirut|BEIRUT|[Mm]ultinational [Ff]orce'),
}
L = Lookups()
CFG = None
GIVEN_ALL = set()


def base_row(cid, date):
    cf = L.crisis_fields(cid, date)
    row = {k: '' for k in COLS}; row.update(cf)
    row.update(crisis_id=cid, date=date, is_social='False', human_labeled='0')
    return row, cf['crisis_status'] in ('pre_crisis', 'during_crisis')


def window(cid):
    import datetime as dt
    c = L.crisis(cid)
    return (str(dt.date.fromisoformat(c['start_date']) - dt.timedelta(days=90)), c['end_date'])


def person_row(row, icpsr, date, chamber=''):
    pers, src = L.person(int(icpsr), date, chamber)
    if pers is None or pers.pop('_delegate'): return None
    row.update(pers)
    return src


def norm(t):
    return re.sub(r'\s+', ' ', html.unescape(str(t))).strip()


def congress_of(date):
    y = int(date[:4]); cg = (y - 1789) // 2 + 1
    return cg - 1 if y % 2 == 1 and date[5:] < '01-03' else cg


# ------------------------------------------------------------------ hearings (already built)
def htitle(s):
    """Hearing title, plus the sitting's printed heading in multi-session volumes when it says something new."""
    t, st = (s.get('hearing_title') or '').strip().rstrip(' ,;:-'), (s.get('sitting_title') or '').strip()
    if st and not re.fullmatch(r"(?:EXECUTIVE SESSION|MINUTES|HEARINGS?)\W*", st) and st.lower()[:25] not in t.lower():
        t = f"{t} -- session: {st}" if t else st
    return t


def hearings():
    cids = set(CFG['cids'])
    side = {}
    with gzip.open(SIDE, 'rt') as f:
        for r in csv.DictReader(f):
            if r['uid'].split(':', 1)[0] in cids: side[r['uid']] = r
    out = []
    for ch in pd.read_csv(HFILE, dtype=str, keep_default_na=False, chunksize=50000):
        for r in ch[ch.crisis_id.isin(cids)].to_dict('records'):
            s = side.get(r['uid'], {})
            out.append((r, dict(source='hearings', family='first', doc_id=s.get('hearing_id', ''), doc_title=htitle(s),
                                prev_context=s.get('prev_text', ''), prev_label=s.get('prev_label', ''), target='', url='',
                                match=s.get('match_method', ''))))
    return out


def local_hearings():
    out = []
    for h in CFG['local']:
        cid = h['cid']
        h = dict(h, text=(TAPES_TXT / h['file']).read_text())
        for r in parse_full(h):
            if r['icpsr'] == '' and r['label_title'] in UNMATCHED_DROP: continue
            text, cutwhy = hcut(hclean(r['statement_full']))
            if len(text) < 100 or not r['icpsr']: continue
            date = r['session_date']
            row, inw = base_row(cid, date)
            if person_row(row, r['icpsr'], date, r['chamber']) is None: continue
            sid = f"{h['id']}_t{int(r['turn_index']):04d}"
            row.update(uid=f'{cid}:{sid}', corpus='Hearings', speaker_id=f"icpsr:{r['icpsr']}", lawmaker=r['lawmaker_matched'],
                       text=text, document_type='Committee hearing remarks (transcript)')
            out.append((row, dict(source='local_pdf_hearing', family='first', doc_id=h['id'], doc_title=h['title'],
                                  prev_context=hclean(r['prev_text']), prev_label=r['prev_label'], target='', url='',
                                  match=r['match_method'], page=r['page'])))
    return out


def tapes():
    if not CFG['tapes']: return []
    cid = CFG['cids'][0]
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
            row, inw = base_row(cid, date)
            src = person_row(row, p.icpsr, date, p.chamber)
            if src is None: continue
            prev = f'{seq[i - 1][0]}: {seq[i - 1][1]}' if i else ''
            row.update(uid=f'{cid}:tape-{date}_t{i:04d}', corpus='Tapes', speaker_id=f'icpsr:{p.icpsr}', lawmaker=p.lawmaker,
                       text=txt, document_type=DOC['tape'])
            out.append((row, dict(source='kennedy_tapes', family='first', doc_id=stem, doc_title=meeting, prev_context=prev[-1500:],
                                  prev_label=seq[i - 1][0] if i else '', target='', url='', match=p.match_method, page=page)))
    return out


# ------------------------------------------------------------------ CQ Almanac
DATE_RE = re.compile(r'\b(Jan|Feb|March|Mar|April|Apr|May|June|July|Aug|Sept|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})\b')


def last_date(text, year):
    ds = [(MONTHS[m.group(1)[:3].lower()], int(m.group(2))) for m in DATE_RE.finditer(text)]
    import datetime as _dt
    ok = []
    for mo, dy in ds:
        try: _dt.date(int(year), mo, dy); ok.append((mo, dy))
        except ValueError: pass       # "Feb. 30" (OCR) is not a date
    return f'{year}-{ok[-1][0]:02d}-{ok[-1][1]:02d}' if ok else None


CQNAME = re.compile(r"((?:[A-Z][\w.]*\.?\s+){0,3}?(?:Mc|Mac|O')?[A-Z][a-zA-Z'\-]+)\s*\(([DR])[\s.-]+([A-Z][A-Za-z.]*(?:\s[A-Z][A-Za-z.]*)?)\)")
# 1970s-on CQ style: "Clement J. Zablocki, D-Wis.", "Howard H. Baker Jr., R-Tenn.", "Rudy Boschwitz R-Minn."
CQNAME2 = re.compile(r"((?:[A-Z][\w.'\-]*\.?\s+){0,3}?(?:Mc|Mac|O')?[A-Z][a-zA-Z'\-]+)(?:,?\s+Jr\.)?[,.]?\s+([DR])-((?:[A-Z][A-Za-z]*\.(?:[A-Z][a-z]*\.)?)|[A-Z][a-z]+)")
CQTITLE = re.compile(r"\b(Sens?\.|Senators?|Reps?\.|Representatives?|Speaker|Rep)\s*$")


_CQDOCS = None
_CQCG = {}


def cq_year(doc):
    """Almanac year from the doc id ("cqal65-..." = 1965, "cqal03-..." = 2003). Dec 8 fix: the full run read every id
    as 19xx, so the 2000-2010 almanacs (146 article links, 18 crises) were matched against 1900s rosters and gave no rows."""
    yy = int(doc[4:6])
    return (1900 if yy >= 40 else 2000) + yy


def cq():
    """CQ Almanac paragraphs naming a lawmaker, in the crisis articles of the pilot's almanac years. A lawmaker is
    identified by CQ's "Name (D State.)" form (surname + state + party resolve to one member of the Congress then
    sitting; chamber from a preceding "Sen./Rep." when given), and later in the same article by surname alone (with
    "Sen./Rep." or given name when the surname is a common word or shared). A paragraph counts when the article title
    names the crisis or the paragraph has a crisis term. Passage = that paragraph; date = its last date, else the
    nearest earlier paragraph's. (The all-crises CQ statement table keeps only sentences with a verb of saying;
    this scan also keeps sponsorships, votes and lists, as the Opus pilots coded.)"""
    if CFG.get('cq_links') is not None:   # war files (war_build.py): articles chosen by date and war terms
        links = CFG['cq_links']
    else:
        links = pd.read_csv(CQ / 'cq_crisis_docs.csv', dtype=str, keep_default_na=False)
        links = links[links.crisno.isin(CFG['cids']) & links.doc_id.str[:6].isin(CFG['cq_prefix'])].drop_duplicates(['crisno', 'doc_id'])
    want = set(links.doc_id)
    global _CQDOCS
    if _CQDOCS is None:   # all-crises builds call cq() once per crisis: read the almanac once
        _CQDOCS = {}
        for l in gzip.open(CQ / 'cq_docs.jsonl.gz', 'rt'):
            d = json.loads(l); _CQDOCS[d['id']] = d
    docs = {k: _CQDOCS[k] for k in want if k in _CQDOCS}
    tre = re.compile(CFG['cq_terms'], re.I)
    hs = L.hs
    global GIVEN_ALL
    GIVEN_ALL = {g for x in hs.given.dropna() for g in re.findall(r"[A-Z][a-z]+", str(x))[:1]} - {'The', 'In', 'On', 'At', 'But', 'And'}
    out, seen = [], set()
    for cid, doc in zip(links.crisno, links.doc_id):
        if doc not in docs: continue
        year = cq_year(doc); cg = congress_of(f'{year}-06-30')
        if cg not in _CQCG:   # per-Congress member tables, built once
            H0 = hs[hs.congress == cg]
            _CQCG[cg] = (H0, {r.icpsr: set(re.findall(r"[A-Z][a-z]+", r.given)) for r in H0.itertuples()}, dict(zip(H0.icpsr, H0.chx)),
                         {k: g for k, g in H0.groupby(['lastn', 'state_abbrev'])})
        H, given, chx, HIX = _CQCG[cg]
        title_rel = bool(tre.search(docs[doc]['title']))
        paras = [norm(p) for p in re.split(r'\n\s*\n', docs[doc]['text']) if p.strip()]
        found = {}   # icpsr -> surname, in article order
        per = []
        for pi, para in enumerate(paras):
            here = {}
            for m in [*CQNAME.finditer(para), *CQNAME2.finditer(para)]:
                nm = m.group(1).split(); sur = nm[-1]
                st = TP.STATES.get(m.group(3).strip()) or AP_STATES.get(m.group(3).replace(' ', ''))
                if not st: continue
                pre = CQTITLE.search(para[:m.start()][-14:])
                ch = title_chamber(pre.group(1)) if pre else None
                tin = [w for w in nm[:-1] if re.fullmatch(r"Sens?\.|Senators?|Reps?\.|Representatives?|Speaker", w)]
                if ch is None and tin: ch = title_chamber(tin[-1])
                pl = HIX.get((L_key(sur), st), H.iloc[0:0])
                if ch: pl = pl[pl.chx == ch] if (pl.chx == ch).any() else pl
                if pl.icpsr.nunique() > 1: pl = pl[[bool(set(nm[:-1]) & given.get(i, set())) for i in pl.icpsr]]
                if pl.icpsr.nunique() == 1:
                    ic = pl.icpsr.iloc[0]; here[ic] = sur; found.setdefault(ic, sur)
            per.append(here)
        sur_n = collections.Counter(L_key(v) for v in found.values())
        for pi, para in enumerate(paras):
            here = dict(per[pi])
            for ic, sur in found.items():   # later mentions by surname
                if ic in here: continue
                strict = sur in COMMON or sur_n[L_key(sur)] > 1
                tw = {'Sen', 'Sens', 'Senator', 'Senators'} if chx.get(ic) == 'S' else {'Rep', 'Reps', 'Representative', 'Representatives', 'Speaker'}
                ms = list(re.finditer(r"(?:\b([A-Z][a-z]+)\.?\s+)?\b" + re.escape(sur) + r"\b", para))
                # another person with this surname in the paragraph ("columnist Paul Scott"): bare mentions are theirs
                other = any(m.group(1) in GIVEN_ALL and m.group(1) not in given.get(ic, set()) and m.group(1) not in tw
                            and m.group(1) not in OKPRE for m in ms)
                for m in ms:
                    g = m.group(1)
                    if g in tw or g in given.get(ic, set()) or (not strict and not other and (g is None or g in ('Mr', 'Chairman', 'Leader', 'Whip', 'and'))):
                        here[ic] = sur; break
            if not here or not (title_rel or tre.search(para)): continue
            date = None
            for j in range(pi, -1, -1):
                date = last_date(paras[j], year)
                if date: break
            date = date or f'{year}-12-31'
            for ic, sur in here.items():
                if (cid, doc, pi, ic) in seen: continue
                seen.add((cid, doc, pi, ic))
                row, inw = base_row(cid, date)
                if person_row(row, ic, date) is None: continue
                row.update(uid=f'{cid}:{doc}_p{pi:03d}_{ic}', corpus='CQ', speaker_id=f'icpsr:{ic}', lawmaker=name_of(ic),
                           text=para, document_type=DOC['cq'])
                out.append((row, dict(source='cq_almanac', family='third', doc_id=doc, doc_title=docs[doc]['title'],
                                      prev_context=(paras[pi - 1] if pi else '')[-1500:], prev_label='', target=name_of(ic),
                                      target_text=sur, url='', match='name_state' if ic in per[pi] else 'surname_in_article',
                                      date_source='paragraph' if last_date(para, year) else 'earlier_paragraph')))
    return out


# ------------------------------------------------------------------ FRUS
T = '{http://www.tei-c.org/ns/1.0}'
FX = '{http://history.state.gov/frus/ns/1.0}'
XID = '{http://www.w3.org/XML/1998/namespace}id'
TITLE = re.compile(r"\b(?:Senators?|Sen\.|Congressm[ae]n|Representatives?|Rep\.|Speaker|Chairman)\s+((?:[A-Z][a-z]+\s+)?(?:[A-Z]\.\s*)*(?:Mc|Mac|O')?[A-Z][a-zA-Z'\-]+)")
AND_NAME = re.compile(r"\bSenators\s+[A-Z][a-zA-Z'\-]+((?:\s*,\s*[A-Z][a-zA-Z'\-]+)*\s*,?\s+and\s+[A-Z][a-zA-Z'\-]+)")
STATES = {v: k for k, v in TP.STATES.items()}
NOT_SURNAMES = {'Committee', 'Of', 'The', 'From', 'Elect', 'Fulbright\'s'}
B_CONG = re.compile(r"\b(Congress\w*|Senat\w+|Representatives?|Rep\.|Sen\.|lawmakers?|Capitol Hill|legislat\w+|Committee|House of Representatives|Speaker|bipartisan|joint resolution|congressional|leadership|the leaders|Majority Leader|Minority Leader)\b")
AUTH = re.compile(r"\b(?:Memorandum|Letter|Telegram|Message|Note|Paper)\s+From\s+(?:Senator|Representative|Congressman|Congresswoman|Speaker)\s+((?:[A-Z][\w.'\-]*\s+)*?(?:Mc|Mac|O')?[A-Z][\w'\-]+)\s+to\b")
RECIP = re.compile(r"\bto\s+(?:Senator|Representative|Congressman|Congresswoman|Speaker)\s+((?:[A-Z][\w.'\-]*\s+)*?(?:Mc|Mac|O')?[A-Z][\w'\-]+)\s*$")
LIST = re.compile(r"\b(?:Senators|Representatives|Congressmen)\s+((?:(?:Mc|Mac|O')?[A-Z][a-zA-Z'\-]+(?:\s*,\s*(?:and\s+)?|\s+and\s+))+(?:Mc|Mac|O')?[A-Z][a-zA-Z'\-]+)")
NAME_ST = re.compile(r"\b([A-Z][a-z]+\.?(?:\s+(?:[A-Z]\.|[A-Z][a-z]+|Mc[A-Z][a-z]*\.?))*\s+(?:Mc|Mac|O')?[A-Z][a-zA-Z'\-]+)(?:,\s*Jr\.)?\s*\(((?:[DR]\s*[-–]\s*)?[A-Z][A-Za-z.]*(?:\s[A-Z][A-Za-z.]*)?)\)")
LABEL = re.compile(r"^((?:Mc|Mac|O')?[A-Z][a-zA-Z'\-]+):\s")
SPEAKER = re.compile(r"(?:^Speaker:|\bthe Speaker\b(?!\s+of\s+the\s+(?!House)))")
SPEAKERS = {87: 'MCCORMACK', 88: 'MCCORMACK', 89: 'MCCORMACK', 90: 'MCCORMACK', 91: 'MCCORMACK', 92: 'ALBERT', 93: 'ALBERT',
            94: 'ALBERT', 95: "O'NEILL", 96: "O'NEILL", 97: "O'NEILL", 98: "O'NEILL", 99: "O'NEILL", 100: 'WRIGHT',
            102: 'FOLEY', 103: 'FOLEY', 104: 'GINGRICH', 105: 'GINGRICH', 106: 'HASTERT', 107: 'HASTERT', 108: 'HASTERT',
            109: 'HASTERT', 110: 'PELOSI', 111: 'PELOSI', 112: 'BOEHNER', 113: 'BOEHNER', 114: 'RYAN', 115: 'RYAN'}
AP_STATES = {'Ala.': 'AL', 'Ariz.': 'AZ', 'Ark.': 'AR', 'Calif.': 'CA', 'Cal.': 'CA', 'Colo.': 'CO', 'Conn.': 'CT', 'Del.': 'DE',
             'Fla.': 'FL', 'Ga.': 'GA', 'Ill.': 'IL', 'Ind.': 'IN', 'Kan.': 'KS', 'Kans.': 'KS', 'Ky.': 'KY', 'La.': 'LA',
             'Md.': 'MD', 'Mass.': 'MA', 'Mich.': 'MI', 'Minn.': 'MN', 'Miss.': 'MS', 'Mo.': 'MO', 'Mont.': 'MT', 'Neb.': 'NE',
             'Nebr.': 'NE', 'Nev.': 'NV', 'N.H.': 'NH', 'N.J.': 'NJ', 'N.M.': 'NM', 'N.Mex.': 'NM', 'N.Y.': 'NY', 'N.C.': 'NC',
             'N.D.': 'ND', 'N.Dak.': 'ND', 'Okla.': 'OK', 'Ore.': 'OR', 'Oreg.': 'OR', 'Pa.': 'PA', 'R.I.': 'RI', 'S.C.': 'SC',
             'S.D.': 'SD', 'S.Dak.': 'SD', 'Tenn.': 'TN', 'Tex.': 'TX', 'Vt.': 'VT', 'Va.': 'VA', 'Wash.': 'WA', 'W.Va.': 'WV',
             'Wis.': 'WI', 'Wisc.': 'WI', 'Wyo.': 'WY'}
STITLES = {'Senator', 'Senators', 'Sen'}
HTITLES = {'Congressman', 'Congressmen', 'Representative', 'Representatives', 'Rep', 'Speaker'}
STRICTPRE = {'Senator', 'Senators', 'Sen', 'Chairman', 'Speaker', 'Congressman', 'Congressmen', 'Representative',
             'Representatives', 'Rep', 'Leader', 'Whip'}
GL2 = re.compile(r'\b(Senator|Congressman|Congresswoman|Representative)\s*\((?:D|R)\s*[–-]\s*([A-Z]{2})\)')
# surnames that are also common words or place-name parts ("the Hill", "Long before", "Young Turks"): never matched bare
COMMON = {'Long', 'Hill', 'Young', 'Brown', 'Green', 'White', 'Hall', 'May', 'Rivers', 'Bow', 'King', 'Price', 'Rich', 'Love',
          'Bass', 'Fish', 'Gross', 'Wood', 'Moss', 'Mills', 'Case', 'Hart', 'Lane', 'Church', 'Hays', 'Bush', 'Rogers',
          'Battle', 'Byrd', 'Gray', 'Grant', 'Holland', 'Jordan', 'Burke', 'Chase', 'Cook', 'Day', 'Dent', 'Fox', 'Hand', 'Hunt',
          'Little', 'Moore', 'Pool', 'Rains', 'Short', 'Stone', 'Waters', 'Wells', 'West', 'Wise', 'Strong', 'Young',
          'Jackson', 'Johnson', 'Kennedy', 'Taylor', 'Lee'}   # last row: presidents / generals / place names in these years
OKPRE = {'Senator', 'Senators', 'Sen', 'Chairman', 'Speaker', 'Congressman', 'Congressmen', 'Representative',
         'Representatives', 'Rep', 'Mr', 'Leader', 'Whip', 'and', 'Messrs'}


def ptext(p):
    for n in p.iter(T + 'note'):
        n.getparent().remove(n) if n.getparent() is not None else None
    return ' '.join(''.join(p.itertext()).split())


def name_of(ic):
    r = L.hs[L.hs.icpsr == int(ic)].sort_values('congress').iloc[-1]
    last, given = r.bioname.split(',')[0].title(), r.given
    return f'{given} {last}'.strip()


def frus():
    """Lawmakers named in FRUS documents dated in a crisis window. A member counts in a document when
    (a) the document tags a person whose volume glossary entry describes a Senator / Representative of the state;
    (b) a paragraph gives a title and surname ("Senator Russell"), a titled list ("Senators Mansfield, Church and
    Fulbright"; "Representatives Boggs, McCormack, ... and Rivers"), a full name with a state ("William S. Broomfield
    (Michigan)"), a speaker label in meeting notes ("Bolton: ..."), or "the Speaker" (Speaker of the House on that date),
    and the name identifies one member of the Congress then sitting (ties broken by given name, then by the volume
    glossary); (c) a bare surname of a member identified by (a) or (b) somewhere in the pilot's volumes, in a document
    that has congressional terms. Surnames shared with non-members in the glossary, or that are common words ("Long",
    "Church"), need a title or the member's given name in the paragraph.
    Passage = the paragraphs and list items that name the member, plus footnotes that do (source notes dropped).
    Documents written by a member ("Memorandum From Senator Mike Mansfield to President Johnson") give a first-person row
    with the whole document; documents addressed to a member give a third-person row with the whole document."""
    wins = {c: window(c) for c in CFG['cids']}
    lo, hi = min(w[0] for w in wins.values()), max(w[1] for w in wins.values())
    cgs = sorted({congress_of(lo), congress_of(hi)} | set(range(congress_of(lo), congress_of(hi) + 1)))
    hs = L.hs[L.hs.congress.isin(cgs)]
    by_sur = {}   # (congress, surname key) -> members
    for r in hs.itertuples():
        by_sur.setdefault((r.congress, r.lastn), []).append(r)
    by_sur_any = {}
    for r in hs.drop_duplicates('icpsr').itertuples():
        by_sur_any.setdefault(r.lastn, []).append(r)
    given = {r.icpsr: set(re.findall(r"[A-Z][a-z]+", r.given)) for r in hs.itertuples()}
    sitting = set(zip(hs.congress, hs.icpsr))
    chamber_of = dict(zip(hs.icpsr, hs.chx))
    speaker_ic = {}
    for cg in cgs:
        m = hs[(hs.congress == cg) & (hs.bioname.str.upper().str.startswith(SPEAKERS.get(cg, '#')))]
        if m.icpsr.nunique() == 1: speaker_ic[cg] = m.icpsr.iloc[0]

    def pool(sur, date):
        cg = congress_of(date) if date else None
        return by_sur.get((cg, L_key(sur)), []) if cg in cgs else by_sur_any.get(L_key(sur), [])

    def resolve(sur, date, gmem_ics=(), first=None, state=None, chamber=None):
        if sur in NOT_SURNAMES: return None
        pl = {r.icpsr: r for r in pool(sur, date)}
        if state: pl = {i: r for i, r in pl.items() if r.state_abbrev == state}
        if chamber: pl = {i: r for i, r in pl.items() if r.chx == chamber}
        if len(pl) > 1 and first: pl = {i: r for i, r in pl.items() if first in given.get(i, set())} or pl
        if len(pl) > 1: pl = {i: r for i, r in pl.items() if i in gmem_ics} or pl
        return next(iter(pl)) if len(pl) == 1 else None

    def state_of(tok):
        tok = re.sub(r'^[DR]\s*[-–]\s*', '', tok.strip()).strip()
        return TP.STATES.get(tok) or AP_STATES.get(tok.replace(' ', ''))

    def detect(t, date, gmem_ics, cong_doc, nonmember=frozenset()):
        """Members named in one passage: list of (icpsr, surname, how)."""
        hits = []
        for m in TITLE.finditer(t):
            nm = m.group(1).split(); sur = re.sub(r"'s?$", '', nm[-1])
            ic = resolve(sur, date, gmem_ics, first=nm[0] if len(nm) > 1 else None, chamber=title_chamber(m.group(0)))
            if ic: hits.append((ic, sur, 'title_surname'))
        for m in LIST.finditer(t):
            for sur in re.split(r'\s*,\s*(?:and\s+)?|\s+and\s+', m.group(1)):
                ic = resolve(sur, date, gmem_ics, chamber=title_chamber(m.group(0))) if sur else None
                if ic: hits.append((ic, sur, 'title_list'))
        for m in NAME_ST.finditer(t):
            st = state_of(m.group(2))
            if not st: continue
            nm = m.group(1).split(); sur = nm[-1]
            ic = resolve(sur, date, gmem_ics, first=nm[0], state=st)
            if ic: hits.append((ic, sur, 'name_state'))
        if cong_doc:
            m = LABEL.match(t)
            if m and L_key(m.group(1)) not in nonmember:   # "McNamara:" is the Secretary, not Senator McNamara
                ic = resolve(m.group(1), date, gmem_ics)
                if ic: hits.append((ic, m.group(1), 'speaker_label'))
            if SPEAKER.search(t) and speaker_ic.get(congress_of(date)):
                ic = speaker_ic[congress_of(date)]
                hits.append((ic, name_of(ic).split()[-1], 'the_speaker'))
        return hits

    def bare(sur, ic, t, strict=False):   # surname as a word, not preceded by someone else's first name ("Bertrand Russell")
        for m in re.finditer(r"(?:\b([A-Z][a-z]+)\.?\s+)?\b" + re.escape(sur) + r"\b(?!\s+(?:Foundation|Motors?|Company|Library|Administration|Doctrine))", t):
            g = m.group(1)
            if g in (HTITLES if chamber_of.get(ic) == 'S' else STITLES): continue   # "Senator Morse" is not Rep. Morse
            if strict:
                if g in given.get(ic, set()) or g in STRICTPRE: return True
            elif g is None or g in OKPRE or g in given.get(ic, set()): return True
        return False

    out, seen = [], set()
    vols = {}
    for vid in CFG['frus_vols']:
        tree = etree.parse(str(FRUS_VOLS / f'{vid}.xml'), etree.XMLParser(huge_tree=True, recover=True))
        gl = {}
        for it in tree.iter(T + 'item'):
            p = it.find(f'.//{T}persName')
            if p is not None and p.get(XID):
                gl[p.get(XID)] = ' '.join(''.join(it.itertext()).split())
        nonmember = {L_key(g.split(',')[0].split()[-1]) for g in gl.values()
                     if g and not re.search(r'(?:Democratic|Republican) (?:Senator|Representative|Congressman)', g)
                     and not GL2.search(g)}
        gmem = {}   # glossary id -> (icpsr, surname): "Democratic Senator from Georgia" / "Senator (D–AR)" entries
        for ref, g in gl.items():
            m = re.search(r'(?:Democratic|Republican)\s+(?:U\.S\.\s+)?(Senator|Representative|Congressman)\b.*?\bfrom ([A-Z][a-z]+(?: [A-Z][a-z]+)?)', g)
            m2 = GL2.search(g)   # 1964-68 volumes: "Senator (D–AR)", "Congressman (R–IN)"
            if m and m.group(2) in TP.STATES: ch, st = ('S' if m.group(1) == 'Senator' else 'H'), TP.STATES[m.group(2)]
            elif m2: ch, st = ('S' if m2.group(1) == 'Senator' else 'H'), m2.group(2)
            else: continue
            sur = g.split(',')[0].split()[-1]
            pl = [r for r in by_sur_any.get(L_key(sur), []) if r.chx == ch and r.state_abbrev == st]
            if len({r.icpsr for r in pl}) > 1:   # two Fords from Michigan: the glossary's given name decides
                fn = set(re.findall(r'[A-Z][a-z]+', g.split(',')[1])) if ',' in g else set()
                pl = [r for r in pl if fn & given.get(r.icpsr, set())]
            if len({r.icpsr for r in pl}) == 1: gmem[ref] = (pl[0].icpsr, sur)
        gmem_ics = {ic for ic, _ in gmem.values()}
        alld = []
        for d in tree.iterfind(f'.//{T}div[@type="document"]'):
            dmin = (d.get(FX + 'doc-dateTime-min') or '')[:10]; dmax = (d.get(FX + 'doc-dateTime-max') or '')[:10]
            fns = []   # footnotes (not the source note), read before ptext() strips notes from paragraphs
            for n in d.iter(T + 'note'):
                if n.get('type') == 'source': continue
                nr = set(x.lstrip('#') for x in n.xpath('.//t:persName/@corresp', namespaces={'t': T[1:-1]}))
                fns.append((' '.join(''.join(n.itertext()).split()), nr))
            h = d.find(T + 'head'); head = ptext(h) if h is not None else ''
            refs = set(x.lstrip('#') for x in d.xpath('.//t:persName/@corresp', namespaces={'t': T[1:-1]}))
            pel = []
            for p in d.iter(T + 'p', T + 'item'):   # list items too ("Senator Mansfield protested the decision ...")
                if p.tag == T + 'item' and p.find(f'.//{T}p') is not None: continue   # its paragraphs come on their own
                pr = set(x.lstrip('#') for x in p.xpath('.//t:persName/@corresp', namespaces={'t': T[1:-1]}))
                pel.append((ptext(p), pr))
            pel = [(t, r) for t, r in pel if t]
            nmain = len(pel)
            pel += [(('[Footnote] ' + t), r) for t, r in fns if t]
            alld.append((d.get(XID), dmin, dmax, head, refs, pel, nmain, ' '.join(t for t, _ in pel), d.get('subtype', '')))
        vols[vid] = (gl, nonmember, gmem, gmem_ics, alld)
    # dbp: a surname shared with a non-member anywhere in the pilot's volumes needs a title or given name in every
    # volume (1952-54 v12 has no glossary, so its bare "Smith" was Under Secretary Bedell Smith, not Sen. H. A. Smith)
    if CFG.get('nonmember_union'):
        allnm = set().union(*[v[1] for v in vols.values()]) if vols else set()
        vols = {vid: (gl, nm | allnm, gm, gi, ad) for vid, (gl, nm, gm, gi, ad) in vols.items()}
    titled, tcount, all_gmem = {}, {}, set()   # members named with a title anywhere in the pilot's volumes (any date)
    for vid, (gl, nonmember, gmem, gmem_ics, alld) in vols.items():
        all_gmem |= gmem_ics
        for ic, sur in gmem.values(): titled[ic] = sur
        for did, dmin, dmax, head, refs, pel, nmain, body, sub in alld:
            for ic, sur, how in detect(body, dmin, gmem_ics, False):
                titled[ic] = sur; tcount[ic] = tcount.get(ic, 0) + 1
    # a bare surname shared by several titled members ("Morse": Senator Wayne Morse, Rep. F. Bradford Morse) goes to the
    # one in a volume glossary, else to one titled 3x as often as the rest; the others need a title or given name
    shared = {}
    for ic, sur in titled.items(): shared.setdefault(L_key(sur), []).append(ic)
    bare_ok = set()
    for k, ics in shared.items():
        if len(ics) == 1: bare_ok.add(ics[0]); continue
        g = [i for i in ics if i in all_gmem]
        top = sorted(ics, key=lambda i: -tcount.get(i, 0))
        if len(g) == 1: bare_ok.add(g[0])
        elif tcount.get(top[0], 0) >= 3 * max(1, tcount.get(top[1], 0)): bare_ok.add(top[0])

    for vid, (gl, nonmember, gmem, gmem_ics, alld) in vols.items():
        for did, dmin, dmax, head, refs, pel, nmain, body, sub in alld:
            hit = [c for c, (a, b) in wins.items() if a <= dmin <= b and dmax and dmax <= b]
            # editorial notes span months: date each member's passage by the first date written in it ("On March 23 ...")
            ednote = not hit and sub == 'editorial-note' and dmin and dmax and any(dmin <= b and a <= dmax for a, b in wins.values())
            if not hit and not ednote: continue
            if vid not in CFG['frus_core'] and not re.search(CFG['frus_terms'], body, re.I): continue
            cong_doc = bool(B_CONG.search(body)) or bool(re.search(r'\b(?:Senator|Congressman|Representative)\b', head))
            whole = ' '.join(t for t, _ in pel[:nmain])
            url = f'https://history.state.gov/historicaldocuments/{vid}/{did}'

            def emit(ic, text, fam, how, dtype, sur='', date=None):
                date = date or dmin
                if (congress_of(date), ic) not in sitting: return   # Goldwater after Jan 1965, Vice President Humphrey
                for cid in (hit or [c for c, (a, b) in wins.items() if a <= date <= b]):
                    if (cid, vid, did, ic) in seen: continue
                    seen.add((cid, vid, did, ic))
                    row, inw = base_row(cid, date)
                    if person_row(row, ic, date) is None: continue
                    row.update(uid=f'{cid}:{vid}-{did}_{ic}', corpus='FRUS', speaker_id=f'icpsr:{ic}', lawmaker=name_of(ic),
                               text=text, document_type=DOC[dtype])
                    out.append((row, dict(source='frus', family=fam, doc_id=f'{vid}/{did}', doc_title=head, prev_context='',
                                          prev_label='', target=name_of(ic) if fam == 'third' else '',
                                          target_text=sur, url=url, match=how)))

            # documents written by / addressed to a member: the whole document
            special = set()
            for rx, fam, dtype, how in ((AUTH, 'letter', 'frus_auth', 'author'), (RECIP, 'third', 'frus_recip', 'recipient')):
                ma = rx.search(head)
                if not ma or ednote: continue
                nm = ma.group(1).split()
                ic = resolve(nm[-1], dmin, gmem_ics, first=nm[0] if len(nm) > 1 else None)
                if ic and len(whole) >= 100:
                    emit(ic, whole, fam, how, dtype, nm[-1]); special.add(ic)

            cands = {}   # icpsr -> [surname, how, glossary ref, paragraph indices]
            for ref in refs:
                if ref in gmem: cands.setdefault(gmem[ref][0], [gmem[ref][1], 'glossary', ref, set()])
            for i, (t, pr) in enumerate(pel):
                for ic, sur, how in detect(t, dmin, gmem_ics, cong_doc, nonmember):
                    c = cands.setdefault(ic, [sur, how, None, set()]); c[3].add(i)
            if B_CONG.search(body):
                for ic, sur in titled.items():
                    if ic in cands: continue
                    strict = L_key(sur) in nonmember or sur in COMMON or ic not in bare_ok
                    if bare(sur, ic, body, strict): cands[ic] = [sur, 'volume_surname', None, set()]
            for ic, (sur, how, ref, paras) in cands.items():
                if ic in special: continue
                strict = L_key(sur) in nonmember or sur in COMMON or ic not in bare_ok
                tw = r'Senators?|Sen\.|Chairman' if chamber_of.get(ic) == 'S' else r'Congressm[ae]n|Representatives?|Rep\.|Speaker|Chairman'
                titled_re = re.compile(r"\b(?:" + tw + r")\s+(?:[A-Z][a-z]+\s+)?(?:[A-Z]\.\s*)*" + re.escape(sur) + r"\b")
                hp = sorted(paras | {i for i, (t, pr) in enumerate(pel)
                                     if (ref and ref in pr and (sur not in COMMON or bare(sur, ic, t, True)))   # tagged "Long An"
                                     or titled_re.search(t) or bare(sur, ic, t, strict)})
                if not hp: continue
                # Dec 8 QA: a member named only in an attendee list, appointment log or footnote ID got a unit with no
                # position in it, and group statements ("a unanimous reaction of the Members of Congress", "their full
                # agreement") were cut away. Short documents now go whole; otherwise naming paragraphs plus the
                # paragraphs that state the group's view; list-only passages with no group statement are dropped.
                main_hp = [i for i in hp if i < nmain]
                substantive = [i for i in main_hp if not listlike(pel[i][0])]
                how2 = how
                if len(whole) <= FRUS_WHOLE_MAX:
                    hp = list(range(nmain)); how2 = how + '+whole_doc'
                elif not substantive:
                    grp = [i for i in range(nmain) if GROUP.search(pel[i][0]) and i not in hp]
                    if not grp: continue                                           # attendee list / footnote only
                    hp = sorted(set(main_hp) | set(grp)); how2 = how + '+group_statement'
                else:
                    grp = [i for i in range(nmain) if GROUP.search(pel[i][0]) and any(listlike(pel[j][0]) for j in main_hp)]
                    if grp: hp = sorted(set(hp) | set(grp)); how2 = how + '+group_statement'
                parts, last = [], None
                for i in hp:
                    if last is not None and i > last + 1: parts.append('[...]')
                    parts.append(pel[i][0]); last = i
                text = ' '.join(parts)
                if len(text) < 100: continue
                how = how2
                date = None
                if ednote:
                    date = text_date(pel[hp[0]][0], dmin, dmax)
                    if not date: continue
                emit(ic, text, 'third', how, 'frus', sur, date)
    return out


FRUS_WHOLE_MAX = 3000   # documents up to this many characters (main text) are sent whole
LISTHEAD = re.compile(r"^\W{0,3}(?:Participants|PARTICIPANTS|Present|PRESENT|Others [Pp]resent|Also [Pp]resent|Attendees|Distribution|"
                      r"cc:|Copies to|Those present|The following (?:were present|attended)|I met with the following|Senators? present|"
                      r"Congressional (?:leaders|leadership)\s*:|Bipartisan [Ll]eadership\s*:|Leadership [Mm]eeting\s*:|\[Footnote\])")
GROUP = re.compile(r"\b(?:unanimous\w*|all agreed|general agreement|full agreement|(?:were|was) in agreement|agreed that|consensus|"
                   r"the (?:congressional |Congressional )?(?:leaders|leadership|group|Members of Congress|Senators|Congressmen|legislators)|"
                   r"(?:they|all of them|each of them|everyone|none of them) (?:all |had |were |was )?(?:agreed|felt|said|thought|believed|urged|"
                   r"opposed|supported|favored|expressed|indicated|made clear|insisted|warned|asked|wanted|approved|objected))\b")


def listlike(t):
    """Attendee list, appointment-log line or bare footnote identification: no statement attributed to anyone."""
    if LISTHEAD.match(t): return True
    words = re.findall(r"[A-Za-z][\w'\-]*", t)
    if not words: return True
    caps = sum(w[0].isupper() for w in words) / len(words)
    verbs = re.search(r"\b(?:said|says|stated|asked|told|thought|felt|believed|urged|agreed|opposed|supported|favored|expressed|"
                      r"indicated|warned|argued|suggested|proposed|wanted|would|should|could|will|is|are|was|were)\b", t)
    return (caps >= 0.6 and t.count(',') + t.count(';') >= 3) or (len(t) < 160 and not verbs)


def title_chamber(t):
    w = t.split()[0]
    return 'S' if w.startswith('Sen') else ('H' if re.match(r'Congressm|Rep|Speaker', w) else None)


def text_date(t, dmin, dmax):
    """First 'Month day[, year]' in a passage, inside the document's date range (editorial notes)."""
    for m in re.finditer(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})(?:,\s*(\d{4}))?\b", t):
        mo, dy = MONTHS[m.group(1)[:3].lower()], int(m.group(2))
        for y in ([int(m.group(3))] if m.group(3) else sorted({int(dmin[:4]), int(dmax[:4])})):
            try: d = f'{y:04d}-{mo:02d}-{dy:02d}'
            except ValueError: continue
            if dmin <= d <= dmax: return d
    return None


def L_key(s):
    return ascii_key(s)


def name_of_row(row):
    bn = (row.get('bioname') or '').split(',')
    last = bn[0].strip().title().replace("Mcc", "McC").replace("Mcd", "McD").replace("Mcg", "McG")
    given = bn[1].strip() if len(bn) > 1 else ''
    given = re.sub(r'\s*\(([^)]+)\)', '', given).split()  # drop nicknames in parentheses
    return f"{given[0] if given else ''} {last}".strip()


# ------------------------------------------------------------------ bills and resolutions
BILL_SUM_MIN = 300
SKIPPED = []


def bills():
    """One coded unit per crisis x bill (corpus speech_id = <cid>:bill-<id>); one 102-column row per sponsor/cosponsor
    (uid = <cid>:bill-<id>-<icpsr>) carrying the same text. Text = earliest ProQuest bill-text version (pdf.js OCR
    layer); the ProQuest summary when no text was collected (only war-relevant bills were fetched). Date = introduced."""
    from csp import ids
    if CFG.get('bills_inputs') is not None:   # war files: records pooled from every crisis search
        S, H, TT = CFG['bills_inputs']
    elif CFG.get('bills_all'):    # non-pilot crises: the Dec 6 all-crises exports (bills_all/)
        S, H, TT = bills_all_inputs()
    else:
        S = json.load(open(PQP / 'pq_pilots_bills_reports_search.json'))
        H = json.load(open(PQP / 'pq_pilots_cosponsors.json'))['b']
        TT = json.load(open(PQP / 'pq_pilots_billtext.json'))['t']
    m = ids.members(); m['bio'] = m.bioguide_id.astype(str).str.upper()
    mk = m.drop_duplicates(['bio', 'congress']).set_index(['bio', 'congress'])
    out = []
    for cid in CFG['cids']:
        seen = set()
        for key in [k for k in S['recs'] if k.startswith(f'bill|{cid}|')]:
            for r in S['recs'][key]:
                uri, date = r['uri'], r['pub']
                if uri in seen: continue
                seen.add(uri)
                bid = uri.rsplit('/', 1)[1]
                if re.search(r"\bproviding for (?:the )?consideration of\b", f"{r.get('title') or ''} {r.get('summary') or ''}", re.I):
                    continue    # House special rules (procedural; the Rules Committee member is listed as sponsor)
                vs = sorted([v for v in (TT.get(uri) or {}).get('versions', []) if v.get('text')], key=lambda v: v.get('pubDate') or '')
                if vs:
                    text, dt, ver = norm(vs[0]['text'].replace('\f', ' ')), DOC['bill'], vs[0].get('title', '')
                else:
                    # Dec 8 QA: 151 of 278 bills were coded from a one-line summary (H.Res. 97: oppose from 12 words).
                    # A summary-only bill is coded only when the summary is a real digest (>= BILL_SUM_MIN characters);
                    # the title is added so the coder sees what the measure is.
                    summ = norm(r.get('summary') or '')
                    if len(summ) < BILL_SUM_MIN:
                        SKIPPED.append(dict(crisis_id=cid, bill=bid, cite=r.get('cite'), title=r.get('title'), summary=summ, reason='short_summary_no_text'))
                        continue
                    text, dt, ver = f"{r.get('cite')}: {norm(r.get('title') or '')}. Summary: {summ}", DOC['bill_sum'], 'summary'
                h = H.get(uri) or {}
                people = ([('sponsor', h['p'])] if h.get('p') else [('sponsor', [r.get('spBio') or '', r.get('sp') or ''])]) + \
                         [('cosponsor', c) for c in (h.get('c') or [])]
                cg = int(r['congress'])
                for role, pp in people:
                    bio = (pp[0] or '').upper()
                    if not bio or (bio, cg) not in mk.index: continue
                    ic = int(mk.loc[(bio, cg)].icpsr)
                    row, inw = base_row(cid, date)
                    if person_row(row, ic, date) is None: continue
                    row.update(uid=f'{cid}:bill-{bid}-{ic}', corpus='Bills', speaker_id=f'icpsr:{ic}', lawmaker=pp[1],
                               text=text, document_type=dt)
                    out.append((row, dict(source='proquest_bills', family='bill', doc_id=bid, doc_title=r.get('cite'), url=uri,
                                          target=role, match='bioguide+congress', page=ver, prev_context='', prev_label='',
                                          unit=f'{cid}:bill-{bid}')))
    return out


def bills_all_inputs():
    """bills_all/ exports in the shapes bills() reads: search records keyed 'bill|cid|query', cosponsors
    {uri: {'c': [[bioguide, name], ...]}} (sponsor from the search record), bill text {uri: {'versions': [...]}}."""
    B = PROJ / 'congress_pipeline/bills_all'
    A = json.load(gzip.open(B / 'pq_bills_all.json.gz'))['recs']
    S = {'recs': {f'bill|{k}': v for k, v in A.items() if k.split('|', 1)[0] in CFG['cids']}}
    cos = pd.read_csv(B / 'pq_bill_cosponsors.csv', dtype=str, keep_default_na=False)
    cos = cos[cos.crisno.isin(CFG['cids'])].drop_duplicates(['pq_uri', 'cosponsor_bioguide'])
    H = {u: {'c': [[b, n] for b, n in zip(g.cosponsor_bioguide, g.cosponsor)]} for u, g in cos.groupby('pq_uri')}
    TT = {}
    t = pd.read_csv(B / 'bill_text/bill_text_pre1993.csv.gz', dtype=str, keep_default_na=False)
    for r in t[t.err == ''].itertuples():
        TT.setdefault(r.pq_uri, {'versions': []})['versions'].append(dict(text=r.text, pubDate=r.pub_date, title=r.version))
    return S, H, TT


# ------------------------------------------------------------------ committee report views
def reports():
    """Views sections (report_build.py) of reports linked to a pilot crisis; one unit per crisis x section, one row per
    signer matched to an ICPSR (ambiguous signers dropped). Date = report publication date."""
    R = DATA / 'pq_reports'
    if CFG.get('report_links') is not None:   # war files
        lk = CFG['report_links']
    else:
        lk = pd.read_csv(R / 'pq_report_crisis_links.csv', dtype=str, keep_default_na=False)
        lk = lk[lk.crisno.isin(CFG['cids'])].drop_duplicates(['crisno', 'uri'])
    vw = pd.read_csv(R / 'report_views.csv', dtype=str, keep_default_na=False)
    sg = pd.read_csv(R / 'report_view_signers.csv', dtype=str, keep_default_na=False)
    sg = sg[sg.icpsr != '']
    out = []
    for l in lk.itertuples():
        for v in vw[vw.uri == l.uri].itertuples():
            text = v.text.strip()
            if len(text) < 100: continue
            vid = v.view_id.rsplit('/', 1)[1].replace('#', '-')
            for s in sg[sg.view_id == v.view_id].itertuples():
                row, inw = base_row(l.crisno, v.pub)
                if person_row(row, s.icpsr, v.pub) is None: continue
                row.update(uid=f'{l.crisno}:view-{vid}-{s.icpsr}', corpus='Reports', speaker_id=f'icpsr:{s.icpsr}', lawmaker=s.bioname,
                           text=text, document_type=DOC['report'].format(kind=v.kind))
                out.append((row, dict(source='proquest_reports', family='report', doc_id=v.view_id, doc_title=l.title,
                                      url=l.uri, target='signer', match=s.match_status, page=v.header[:150], prev_context='',
                                      prev_label='', unit=f'{l.crisno}:view-{vid}')))
    return out


# ------------------------------------------------------------------ presidential statements
PRES_MAX = 6000


def focus(excerpt, rx, maxc=PRES_MAX):
    """Long presidential texts: keep the paragraphs that name the crisis with one paragraph either side (the
    reporter's question and the rest of the answer), "[...]" between gaps, so the coder sees the crisis passages
    rather than the first 6,000 characters."""
    if len(norm(excerpt)) <= maxc: return norm(excerpt)
    paras = [p for p in str(excerpt).split('\n') if p.strip() and p.strip() != '[...]']
    hit = [i for i, p in enumerate(paras) if rx.search(p)]
    for win in ((-1, 0, 1), (0, 1), (0,)):    # narrower context until the crisis passages fit
        keep = sorted({i + d for i in hit for d in win if 0 <= i + d < len(paras)})
        out, last = [], -2
        for j in keep:
            if j != last + 1 and out: out.append('[...]')
            out.append(norm(paras[j])); last = j
        txt = ' '.join(out)
        if len(txt) <= maxc: break
    return txt


PRES_PARTY = {'Roosevelt': 'D', 'Truman': 'D', 'Eisenhower': 'R', 'Kennedy': 'D', 'Johnson': 'D', 'Nixon': 'R', 'Ford': 'R',
              'Carter': 'D', 'Reagan': 'R', 'Bush': 'R', 'Clinton': 'D', 'Obama': 'D', 'Trump': 'R', 'Biden': 'D',
              'Hoover': 'R', 'Coolidge': 'R', 'Harding': 'R', 'Wilson': 'D', 'Taft': 'R', 'McKinley': 'R', 'Cleveland': 'D'}


def pres_party(person, fallback=''):
    """Party of the President who made the statement (Dec 8 QA: every presidential row had party D)."""
    for k, v in PRES_PARTY.items():
        if re.search(r"\b" + k + r"\b", person or ''): return v
    return PRES_PARTY.get(fallback, '')


def presidency():
    out = []
    prx = re.compile(CFG['pres_terms'])
    for cid in CFG['cids']:
        if CFG.get('pres_docs') is not None:   # war files: documents pooled from every crisis harvest
            docs = CFG['pres_docs']
        else:
            f = next((d / f'{cid}.json' for d in APP_DIRS if (d / f'{cid}.json').exists()), None)
            if f is None: print('no presidency harvest for', cid); continue
            docs = json.load(open(f))['docs']
        for x in docs:
            if x.get('error') or not x.get('iso_date'): continue   # failed fetches in the harvest
            date = x['iso_date'][:10]
            if not prx.search(x['excerpt']): continue     # "missile" alone: aerospace, space, strikes (CMC review)
            text = focus(x['excerpt'], prx)
            if len(text) < 100: continue
            row, inw = base_row(cid, date)
            row.update(uid=f"{cid}:app-{x['node']}", corpus='Presidency', speaker_id=f"president:{CFG['president']}", lawmaker=x['person'],
                       party=pres_party(x['person'], CFG['president']), text=text, document_type=DOC['pres'])
            out.append((row, dict(source='presidency_project', family='pres', doc_id=x['node'], doc_title=x['title'], prev_context='',
                                  prev_label='', target='', url=x['url'], match='', excerpt_is_full=x.get('excerpt_is_full', ''))))
    return out


SIDECOLS = ['uid', 'unit', 'source', 'family', 'doc_id', 'doc_title', 'url', 'target', 'target_text', 'match', 'date_source', 'page',
            'excerpt_is_full', 'in_window', 'prev_label', 'prev_context']


def main(name, outdir):
    global CFG
    CFG = PILOTS[name]
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    allrows = []
    for nm, fn in [('hearings', hearings), ('local_hearings', local_hearings), ('tapes', tapes), ('cq', cq), ('frus', frus),
                   ('presidency', presidency), ('bills', bills), ('reports', reports)]:
        rs = fn(); print(nm, len(rs), flush=True); allrows += rs
    fm = open(out / f'{name}_pilot_csumf.csv', 'w', newline='', encoding='utf-8')
    fo = open(out / f'{name}_pilot_csumf_outside_window.csv', 'w', newline='', encoding='utf-8')
    wm, wo = csv.writer(fm, **KW), csv.writer(fo, **KW)
    wm.writerow(COLS); wo.writerow(COLS)
    side = open(out / f'{name}_pilot_sidecar.csv', 'w', newline='', encoding='utf-8')
    ws = csv.DictWriter(side, SIDECOLS, extrasaction='ignore', **KW); ws.writeheader()
    corp, units = {}, set()
    n = dict(main=0, outside=0)
    for row, s in allrows:
        inw = row['crisis_status'] in ('pre_crisis', 'during_crisis')
        (wm if inw else wo).writerow([row[k] for k in COLS]); n['main' if inw else 'outside'] += 1
        s = dict(s, uid=row['uid'], in_window=int(inw)); ws.writerow(s)
        if not inw: continue
        if str(row.get('speaker_id', '')).startswith('hearing_label:'):   # Dec 8: unresolved speaker, cannot be aggregated
            n['unresolved_not_coded'] = n.get('unresolved_not_coded', 0) + 1; continue
        if s.get('unit'):   # coded once per unit (bill, views section); the other rows share its label
            if s['unit'] in units: continue
            units.add(s['unit'])
        bn = (row.get('bioname') or '').split(',')
        tgt = s.get('target', '')
        if s['family'] == 'third':  # name the target with a title, as the passage would ("Sen. Kenneth Keating")
            tgt = f"{'Sen.' if row['chamber'] == 'S' else 'Rep.'} {name_of_row(row)}"
        corp.setdefault(s['family'], []).append(dict(
            speech_id=s.get('unit') or row['uid'], date=row['date'], chamber=row['chamber'], lastname=bn[0],
            firstname=bn[1].strip() if len(bn) > 1 else '', party=row['party'], state=row['state'], speakerid=row['icpsr'],
            crisis_id=row['crisis_id'], crisis_name=row['crisis_name'], start_date=row['start_date'], end_date=row['end_date'],
            document_type=row['document_type'], text=row['text'], prev_context=s.get('prev_context', ''), target=tgt,
            doc_title=s.get('doc_title', ''), lawmaker=row['lawmaker'], source=s['source']))
    for f in (fm, fo, side): f.close()
    if SKIPPED: pd.DataFrame(SKIPPED).to_csv(out / f'{name}_bills_not_coded.csv', index=False)
    for fam, rows in corp.items():
        pd.DataFrame(rows).to_csv(out / f'{name}_corpus_{fam}.csv', index=False, quoting=csv.QUOTE_ALL, lineterminator='\n')
        print('corpus', fam, len(rows))
    print(n)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
