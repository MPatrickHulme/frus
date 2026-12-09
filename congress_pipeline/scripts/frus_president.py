#!/usr/bin/env python3
"""The President's PRIVATE statements on the crises and wars, from FRUS (2026-12-08).

Michael (Dec 8, 21:47 UTC): "collect presidents PRIVATE sentiment as well ... use FRUS. And just note whenever the
president notes what they'd like to do." The counterpart of the public Presidency Project rows, built the same way as
the lawmaker FRUS rows (pilot_build.frus) so both can be coded with the same instrument.

Scope: the same FRUS volumes and windows as the statement files.
  crises  every crisis with a FRUS mapping (frus_all/replication/mapping/<cid>.json: core volumes, topic_regex) plus
          the pilot groups (pilot_build.PILOTS frus_vols / frus_core / frus_terms); window = start - 90 days .. end.
          Core volumes: every document in the window; other volumes: the document must match the crisis terms.
  wars    war_build.frus_war_vols() volumes and war_topics.WARS windows; non-core volumes need the war terms.
A document counts when it involves the sitting US President (from AB.president_at(date)): it tags his glossary entry
("..., President of the United States"), its heading names him ("Letter From President Kennedy to ...", "The President
to ...", "Memorandum of Conversation ... the President"), a participants line lists "The President", or it has his
speaker labels. Passages, in order of preference:
  author   documents he wrote (heading "... From President X to ...", "The President to ...", "President X to ..."):
           the whole main text (cut at 12,000 characters)                -> Letter or memorandum written by the President (FRUS)
  turns    his turns in transcripts / minutes ("The President:", "President:", "P:", "LBJ:", "Kennedy:" in a
           conversation or meeting record)                               -> President's remarks in a meeting or call (FRUS transcript)
  third    paragraphs (and footnotes) in which "the President" / "President X" is the subject of a speech or
           decision verb (said, asked, wanted, decided, directed, approved, opposed, would like, ...), excluding
           hearsay ("the President may / is thought to / reportedly ...") -> Government record of the President (FRUS, third person)
One row per crisis (or war) x document. volition = 1 when a matched sentence uses a decision / preference verb
(wanted, decided, directed, ordered, approved, preferred, favored, opposed, would like, authorized, ...).

Usage: python3 frus_president.py OUTDIR [crises,wars]   env JOBS (processes, default 8), CIDS (restrict crises)
Writes OUTDIR/frus_pres_crises_csumf.csv + _sidecar.csv, frus_pres_wars_csumf.csv + _sidecar.csv (102 CSUMF columns),
frus_pres_corpus_{crises,wars}.csv (one row per unit, coding-kit layout), frus_pres_log.json.
"""
import csv, json, os, re, sys, time
from multiprocessing import Pool
from pathlib import Path
from lxml import etree
sys.path.insert(0, str(Path(__file__).resolve().parent))
import all_build as AB
import pilot_build as PB
import war_topics as W

T, FX, XID = PB.T, PB.FX, PB.XID
DOC = {'author': 'Letter or memorandum written by the President (FRUS)',
       'turns': "President's remarks in a meeting or call (FRUS transcript)",
       'third': 'Government record of the President (FRUS, third person)'}
INITIALS = {'Johnson': ['LBJ'], 'Kennedy': ['JFK'], 'Nixon': ['RN', 'RMN'], 'Eisenhower': ['DDE'], 'Truman': ['HST'],
            'Roosevelt': ['FDR'], 'Carter': ['JC'], 'Ford': ['GRF'], 'Reagan': ['RR']}
VERB = (r"said|says|stated|states|replied|responded|answered|asked|asks|wanted|wants|wished|wishes|decided|decides|directed|"
        r"directs|ordered|orders|approved|approves|agreed|agrees|felt|feels|thought|thinks|believed|believes|indicated|"
        r"indicates|emphasized|emphasised|stressed|instructed|preferred|prefers|favou?red|favou?rs|opposed|opposes|rejected|"
        r"rejects|would like|would prefer|would not|will not|was inclined|is inclined|expressed|commented|observed|noted|"
        r"remarked|added|concluded|insisted|insists|urged|urges|told|tells|pointed out|made (?:it )?clear|reiterated|questioned|"
        r"doubted|authori[sz]ed|authori[sz]es|did not want|does not want|has decided|had decided|is determined|was determined|"
        r"intends|intended|hoped|hopes|feared|fears|suggested|suggests|proposed|proposes|recommended|declared|announced|"
        r"warned|cautioned|explained|requested|requests|considered|considers|was anxious|is anxious|was concerned|is concerned|"
        r"was worried|is worried|was unwilling|is unwilling|was willing|is willing|was prepared|is prepared|was ready|"
        r"is ready|refused|refuses|initial(?:l)?ed|checked|wrote|writes|signed|disapproved|vetoed|would approve|could not accept|"
        r"was not prepared|is not prepared|has approved|had approved|has directed|had directed|has authori[sz]ed")
VOLITION = re.compile(r"\b(?:wanted|wants|wished|wishes|decided|decides|directed|directs|ordered|orders|approved|approves|"
                      r"preferred|prefers|favou?red|favou?rs|opposed|opposes|rejected|rejects|would like|would prefer|"
                      r"inclined|authori[sz]\w+|determined|intends|intended|willing|unwilling|prepared|ready|refused|refuses|"
                      r"did not want|does not want|disapproved|vetoed|initial(?:l)?ed|checked|could not accept)\b")
HEARSAY = re.compile(r"\b(?:may|might|could|probably|reportedly|apparently|presumably|allegedly|is (?:thought|believed|said|"
                     r"reported|understood|expected|likely|rumou?red)|was (?:thought|believed|said|reported|understood|expected|"
                     r"likely|rumou?red)|would be|will be|will probably)\b")
NOT_PRES = r"(?!'s\s+(?:Special|Assistant|Deputy|Science|Daily|Commission|Committee|Board|Council|Office|staff|press|Foreign|" \
           r"Intelligence|Military|Naval|Air|Physician|Secretary|Counsel|Advisory|Task|General|personal representative))" \
           r"(?!\s+of\s+(?!the United States))(?!\s+(?:of|elect|pro tempore))"
SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“(\[])")
PARTIC = re.compile(r"^\W{0,3}(?:Participants|PARTICIPANTS|Present|PRESENT|Others [Pp]resent|Also [Pp]resent|Attendees)\b")
MAXC = 12000


FOREIGN = re.compile(r"(?:Telegram|Despatch|Dispatch|Airgram|Letter|Cable|Message|Memorandum|Report)\s+From\s+(?:the\s+)?"
                     r"(?:Embassy|Legation|Mission|Consulate|Consul|Minister|Ambassador|Charg|Delegation|Commander|"
                     r"Military Assistance|Special Representative|High Commissioner)|^(?:The\s+)?(?:Minister|Ambassador|Consul|Charg)"
                     # pre-1945 headings: "The American Minister to the Secretary of State", "The Ambassador in Russia
                     # (Francis) to the Secretary of State", "Mr. Sickles to Mr. Fish" (a post abroad writing to the Secretary)
                     r"|^(?:No\.\s*\d+\.?\s*)?(?:The\s+)?(?:American\s+|British\s+|French\s+)?(?:Minister|Ambassador|Charg\w*|"
                     r"Consul(?:\s+General)?|Vice Consul|Special Agent|Agent|Commissioner|Commercial Agent|Minister Resident)\b"
                     r"[^.]*?\bto\s+the\s+(?:Secretary|Acting Secretary|Department)"
                     r"|^(?:No\.\s*\d+\.?\s*)?Mr\.\s+[A-Z][\w'\-]+\s+to\s+Mr\.\s+(?:Seward|Washburne|Fish|Evarts|Blaine|Frelinghuysen|"
                     r"Bayard|Foster|Gresham|Olney|Sherman|Day|Hay|Adee|Root|Bacon|Knox|Bryan|Lansing|Polk|Colby|Hughes|Kellogg|"
                     r"Stimson|Hull|Welles|Stettinius|Wilson|Huntington Wilson|Grew|Castle|Phillips|Carr|Olds|Moore)\b")


def subj_re(sur, explicit_only=False):
    s = re.escape(sur)
    who = (r"President\s+(?:[A-Z][\w.]*\s+){0,2}" + s) if explicit_only else \
        (r"[Tt]he\s+President|President\s+(?:[A-Z][\w.]*\s+){0,2}" + s)
    return re.compile(r"\b(?:" + who + r")\b" + NOT_PRES +
                      r"((?:(?![.;!?]).){0,50}?)\b(" + VERB + r")\b")


def label_re(sur, tape):
    alts = [r"The President", r"THE PRESIDENT", r"President", r"PRESIDENT", r"P", r"President\s+" + re.escape(sur)]
    alts += INITIALS.get(sur, [])
    if tape: alts += [re.escape(sur), re.escape(sur.upper())]
    return re.compile(r"^(?:" + "|".join(alts) + r")\s*[:.]\s+")


def author_re(sur):
    s = re.escape(sur)
    return re.compile(r"^(?:(?:Draft\s+)?(?:Letter|Memorandum|Message|Telegram|Note|Directive|Instructions?|Paper|Cable|Note"
                      r"|Statement|Memo)\s+From\s+(?:the\s+)?President(?:\s+(?:[A-Z][\w.]*\s+){0,2}" + s + r")?\b(?!'s)"
                      r"|(?:The\s+)?President(?:\s+(?:[A-Z][\w.]*\s+){0,2}" + s + r")?\s+to\s+(?:the\s+)?[A-Z])")


def vol_docs(vid):
    """Parse one volume: glossary ids of US Presidents, and per document its dates, heading, refs and paragraphs."""
    tree = etree.parse(str(PB.FRUS_VOLS / f'{vid}.xml'), etree.XMLParser(huge_tree=True, recover=True))
    pres_refs = set()
    for it in tree.iter(T + 'item'):
        p = it.find(f'.//{T}persName')
        if p is not None and p.get(XID):
            g = ' '.join(''.join(it.itertext()).split())
            if re.search(r"\bPresident of the United States\b|^\s*[A-Z][\w'\-]+,\s[^,]+,\s(?:the\s+)?President\b(?!\s+of\s+(?!the United States))", g):
                pres_refs.add(p.get(XID))
    docs = []
    for d in tree.iterfind(f'.//{T}div[@type="document"]'):
        dmin = (d.get(FX + 'doc-dateTime-min') or '')[:10]; dmax = (d.get(FX + 'doc-dateTime-max') or '')[:10]
        if not dmin: continue
        fns = []
        for n in d.iter(T + 'note'):
            if n.get('type') == 'source': continue
            fns.append(' '.join(''.join(n.itertext()).split()))
        h = d.find(T + 'head'); head = PB.ptext(h) if h is not None else ''
        refs = set(x.lstrip('#') for x in d.xpath('.//t:persName/@corresp', namespaces={'t': T[1:-1]}))
        paras = []
        for p in d.iter(T + 'p', T + 'item'):
            if p.tag == T + 'item' and p.find(f'.//{T}p') is not None: continue
            t = PB.ptext(p)
            if t: paras.append(t)
        docs.append((d.get(XID), dmin, dmax, head, bool(refs & pres_refs), paras, [f for f in fns if f], d.get('subtype', '')))
    return docs


def extract(doc):
    """Return (kind, text, n_passages, volition, president) or None for one document."""
    did, dmin, dmax, head, tags_pres, paras, fns, sub = doc
    sur = AB.president_at(dmin)
    if not sur: return None
    body_head = ' '.join(paras[:6])
    # US records (minutes, memcons, memoranda for the record, White House papers): "the President" is the US President.
    # Reports from posts abroad ("Telegram From the Embassy in Vietnam"): "the President" is usually the host country's,
    # so only "President <surname>" counts there, unless the document tags him or its heading names him.
    named = bool(tags_pres or re.search(r"\bPresident\s+(?:[A-Z][\w.]*\s+){0,2}" + re.escape(sur) + r"\b", head)
                 or re.search(r"\b(?:to|for|From|of|with)\s+the\s+President\b" + NOT_PRES, head)
                 or any((PARTIC.match(t) or t.startswith('The President')) and len(t) < 600 and
                        re.search(r"\bThe President\b|\bPresident " + re.escape(sur), t) for t in paras[:8])
                 or re.search(r"(?:^|\s)(?:The President|President)\s*:", body_head))
    explicit_only = bool(FOREIGN.search(head)) and not named
    whole = ' '.join(paras)
    if author_re(sur).search(head) and not FOREIGN.search(head) and len(whole) >= 60:
        return 'author', whole[:MAXC], 1, int(bool(VOLITION.search(whole))), sur
    tape = bool(re.search(r"Conversation|Telephone|Telecon|Meeting|Tape|Recording|Transcript|Minutes", head))
    lab = label_re(sur, tape)
    turns = [t for t in paras if lab.match(t)] if not explicit_only else []
    if turns:
        txt = ' [...] '.join(turns)
        if len(txt) >= 60:
            return 'turns', txt[:MAXC], len(turns), int(bool(VOLITION.search(txt))), sur
    srx = subj_re(sur, explicit_only)
    keep, vol = [], 0
    for t in paras + ['[Footnote] ' + f for f in fns]:
        hit = False
        for s in SENT.split(t):
            for m in srx.finditer(s):
                if HEARSAY.search(m.group(1)): continue
                hit = True
                if VOLITION.search(m.group(2)) or VOLITION.search(m.group(1)): vol = 1
        if hit: keep.append(t)
    if not keep: return None
    txt = ' [...] '.join(keep)
    if len(txt) < 60: return None
    return 'third', txt[:MAXC], len(keep), vol, sur


def work(task):
    vid, targets = task   # targets: list of (scope_key, kind 'crisis'|'war', lo, hi, core, terms)
    try:
        docs = vol_docs(vid)
    except Exception as e:
        return vid, [], f'{vid}: {e!r}'[:200]
    out = []
    rx = {t[0]: re.compile(t[5]) for t in targets if t[5]}
    for doc in docs:
        did, dmin, dmax, head, tags, paras, fns, sub = doc
        hits = [t for t in targets if t[2] <= dmin <= t[3] and (not dmax or dmax <= t[3])]
        if not hits: continue
        body = None
        hits2 = []
        for t in hits:
            if not t[4]:
                body = body or (head + ' ' + ' '.join(paras))
                if t[0] not in rx or not rx[t[0]].search(body): continue
            hits2.append(t)
        if not hits2: continue
        r = extract(doc)
        if r is None: continue
        kind, text, npass, vol, sur = r
        for t in hits2:
            out.append(dict(scope=t[0], set=t[1], vid=vid, did=did, date=dmin, head=head, kind=kind, text=text,
                            n_passages=npass, volition=vol, president=sur))
    return vid, out, ''


def tasks(sets):
    by_vol, info = {}, {}
    if 'crises' in sets:
        cq_terms, topics = {}, {}
        for mp in sorted(AB.MAPDIR.glob('*.json')):
            cid = mp.stem
            if os.environ.get('CIDS') and cid not in os.environ['CIDS'].split(','): continue
            try: PB.L.crisis(cid)
            except Exception: continue
            cfg = AB.crisis_cfg(cid, cq_terms, topics)
            if not cfg or not cfg['frus_vols']: continue
            lo, hi = PB.window(cid)
            for v in cfg['frus_vols']:
                by_vol.setdefault(v, []).append((cid, 'crises', lo, hi, v in cfg['frus_core'], cfg['frus_terms']))
            info[cid] = len(cfg['frus_vols'])
        for name, cfg in PB.PILOTS.items():
            for cid in cfg['cids']:
                if os.environ.get('CIDS') and cid not in os.environ['CIDS'].split(','): continue
                lo, hi = PB.window(cid)
                for v in cfg['frus_vols']:
                    if (PB.FRUS_VOLS / f'{v}.xml').exists():
                        by_vol.setdefault(v, []).append((cid, 'crises', lo, hi, v in cfg['frus_core'], cfg['frus_terms']))
                info[cid] = len(cfg['frus_vols'])
    if 'wars' in sets:
        import war_build as WB
        for w, (vols, core) in WB.frus_war_vols().items():
            _, a, b, _, _ = W.WARS[w]
            for v in vols:
                by_vol.setdefault(v, []).append((w, 'wars', a, b, v in core, W.CTX_SRC[w]))
            info[w] = len(vols)
    return by_vol, info


def write(out, rows, setname):
    COLS = PB.COLS
    side_cols = ['uid', 'unit', 'source', 'family', 'doc_id', 'doc_title', 'url', 'target', 'target_text', 'match',
                 'date_source', 'page', 'excerpt_is_full', 'in_window', 'prev_label', 'prev_context', 'n_passages', 'volition']
    kit_cols = ['speech_id', 'date', 'chamber', 'lastname', 'firstname', 'party', 'state', 'speakerid', 'crisis_id', 'crisis_name',
                'start_date', 'end_date', 'document_type', 'text', 'prev_context', 'target', 'doc_title', 'lawmaker', 'source']
    f = open(out / f'frus_pres_{setname}_csumf.csv', 'w', newline='', encoding='utf-8')
    s = open(out / f'frus_pres_{setname}_sidecar.csv', 'w', newline='', encoding='utf-8')
    k = open(out / f'frus_pres_corpus_{setname}.csv', 'w', newline='', encoding='utf-8')
    wf, ws, wk = csv.writer(f, **PB.KW), csv.DictWriter(s, side_cols, **PB.KW), csv.DictWriter(k, kit_cols, **PB.KW)
    wf.writerow(COLS); ws.writeheader(); wk.writeheader()
    n, seen = 0, set()
    for r in sorted(rows, key=lambda r: (r['scope'], r['date'], r['vid'], r['did'])):
        uid = f"{r['scope']}:{r['vid']}-{r['did']}_pres"
        if uid in seen: continue
        seen.add(uid)
        if setname == 'crises':
            row, inw = PB.base_row(r['scope'], r['date'])
        else:
            row = {c: '' for c in COLS}; row.update(W.war_fields(r['scope'], r['date']))
            row.update(date=r['date'], is_social='False', human_labeled='0')
        sur = r['president']
        row.update(uid=uid, corpus='FRUS', speaker_id=f'president:{sur}', lawmaker=f'President {sur}',
                   party=PB.pres_party(sur, sur), text=r['text'], document_type=DOC[r['kind']])
        wf.writerow([row.get(c, '') for c in COLS])
        url = f"https://history.state.gov/historicaldocuments/{r['vid']}/{r['did']}"
        ws.writerow(dict(uid=uid, unit='', source='frus_president', family='pres_private', doc_id=f"{r['vid']}/{r['did']}",
                         doc_title=r['head'], url=url, target=f'President {sur}', target_text=sur, match=r['kind'],
                         date_source='frus_doc_date', in_window='1', n_passages=r['n_passages'], volition=r['volition']))
        wk.writerow(dict(speech_id=uid, date=r['date'], lastname=sur, party=row['party'], speakerid=f'president:{sur}',
                         crisis_id=row.get('crisis_id', ''), crisis_name=row.get('crisis_name', ''), start_date=row.get('start_date', ''),
                         end_date=row.get('end_date', ''), document_type=DOC[r['kind']], text=r['text'], target=f'President {sur}',
                         doc_title=r['head'], lawmaker=f'President {sur}', source='frus_president'))
        n += 1
    f.close(); s.close(); k.close()
    return n


def main(outdir, sets):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    by_vol, info = tasks(sets)
    print('volumes', len(by_vol), 'scopes', len(info), flush=True)
    rows, errs = [], []
    with Pool(int(os.environ.get('JOBS', '8'))) as pool:
        for i, (vid, r, err) in enumerate(pool.imap_unordered(work, sorted(by_vol.items()), chunksize=1)):
            rows += r
            if err: errs.append(err)
            if i % 25 == 0: print(i, vid, len(rows), f'{time.time() - t0:.0f}s', flush=True)
    log = dict(volumes=len(by_vol), scopes=info, errors=errs, seconds=None)
    for st in ('crises', 'wars'):
        rs = [r for r in rows if r['set'] == st]
        if st not in sets: continue
        log[f'rows_{st}'] = write(out, rs, st)
        by = {}
        for r in rs: by.setdefault(r['kind'], 0); by[r['kind']] += 1
        log[f'by_kind_{st}'] = by
        log[f'volition_{st}'] = sum(r['volition'] for r in rs)
        sc = {}
        for r in rs: sc[r['scope']] = sc.get(r['scope'], 0) + 1
        log[f'by_scope_{st}'] = dict(sorted(sc.items(), key=lambda x: -x[1]))
    log['seconds'] = round(time.time() - t0)
    json.dump(log, open(out / 'frus_pres_log.json', 'w'), indent=1)
    print(json.dumps({k: v for k, v in log.items() if not k.startswith('by_scope') and k != 'scopes'}, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else 'crises,wars').split(','))
