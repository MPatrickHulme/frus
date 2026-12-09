"""MediaSum (Zhu et al. 2021: 463,596 NPR and CNN interview transcripts, ~2000-2020; ConvoKit release, research use
only -- keep its text out of any public data release) -> lawmakers' broadcast interview remarks for the CSUMF crises
and wars (2026-12-09; Michael: "lets do these three", Congress Press, DCinbox, MediaSum).

Speakers: MediaSum labels speakers in free text ("SEN. JOHN MCCAIN (R), ARIZONA", "Representative JO BONNER
(Republican, Alabama)", "BOB CORKER, U.S. SENATOR"). A label is a lawmaker candidate when it carries a member cue
(Sen./Senator/Rep./Representative/Congressman/Congresswoman, "U.S. Senator", or a party marker such as (R), (D-CA),
(Republican, ...)) and no disqualifier (former, state senator, U.N. representative, ...). The name is matched to the
members serving on the conversation's date (Voteview): surname (multi-word surnames allowed, longest first) AND first
name (given names, Voteview nicknames in parentheses, common short forms), with the label's party (splits party
switchers such as Specter 2009), state and chamber breaking ties. Left out: labels that fit no sitting member or
several, labels whose state contradicts the member's, and state-less labels whose R/D letter contradicts the member's.
Labels led by GOV./GOVERNOR, 'former' + a member title, state legislators and non-incumbent House candidates are not
lawmaker candidates; sitting members running for the Senate or the presidency are kept.

Unit: one lawmaker's remarks in one conversation for one crisis (or war). A crisis counts when the conversation date
is in its window (90 days before start to end) and the exchange touches it: a lawmaker's turn is kept when it matches
the crisis terms (as in cpress_build: CSUMF Terms, else our bill pattern; wars: CSUMF's STRICT war rule) or answers a
turn by someone else (usually the host's question) that does. The kept turns make the unit's text (joined with
" [...] "); the other speaker's turn before the first of them is prev_context. Text over 6,000
characters is kept whole here (the prompts cut at 6,000).

Writes OUTDIR/mediasum_{crises,wars}_wide.csv.gz (102 CSUMF columns, corpus 'MediaSum', document_type
'Broadcast interview remarks (transcript)'), mediasum_{crises,wars}_sidecar.csv.gz (uid, conversation_id, broadcaster,
program, title, url, speaker_label, match_method, n_turns, prev_context, terms), mediasum_speakers.csv (every candidate
label and how it matched) and mediasum_build_log.json.
Usage: python3 scripts/mediasum_build.py OUTDIR    (env MEDIASUM = path of mediasum-corpus.zip)
"""
import csv, hashlib, io, json, os, re, sys, unicodedata, zipfile
from collections import Counter, defaultdict
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from csumf_lookups import Lookups, congress_of
import war_topics as W
from cpress_build import crisis_patterns, COLS_FROM, display_name

ZIP = Path(os.environ.get('MEDIASUM', '/home/user/newsrc/mediasum/mediasum-corpus.zip'))
PFX = 'mediasum-corpus/'
FIRST_DAY, LAST_DAY = '2000-01-01', '2021-12-31'
TITLE = r"SEN(?:ATOR)?|REP(?:RESENTATIVE)?|CONGRESS(?:MAN|WOMAN)"
CUE = re.compile(rf"\b(?:{TITLE})\b\.?|\((?:R|D|I)(?:\s*-\s*[A-Z]{{2}})?\)|\((?:Republican|Democrat|Independent)\b", re.I)
LEAD_TITLE = re.compile(rf"\b(?:{TITLE})\b\.?\s+", re.I)
# 'former' only right before a member title (the service check drops ex-members anyway); "SEN. JOHN KERRY, FORMER
# PRESIDENTIAL CANDIDATE" stays. Sitting House members running for the Senate stay; non-incumbent House candidates go.
BAD = re.compile(r"(?:\b(?:FORMER|FMR\.?|EX-)\s*(?:U\.?\s*S\.?\s+)?(?:SEN|REP|CONGRESS|MEMBER|HOUSE|SPEAKER|MAJORITY|MINORITY)"
                 r"|^\s*(?:FORMER|FMR)\b|^\s*(?:LT\.?\s*)?GOV(?:ERNOR)?\b|\bSTATE\s+(?:SEN|REP)|\bU\.?N\.?\s+REP"
                 r"|\bCOUNTRY\s+REP|\bSPECIAL\s+REP|\bTRADE\s+REP|\bREPRESENTATIVE\s+(?:FOR|OF|TO)\b"
                 r"|\bCANDIDATE\s+FOR\s+(?:CONG|HOUSE)|\bCONGRESSIONAL\s+CANDIDATE|\bPARLIAMENT|\bMP\b|\bMEP\b"
                 r"|\bSENATE\s+HISTORIAN)", re.I)
PARTY = re.compile(r"\(\s*(?:(R|D|I)\b|(Republican|Democrat|Democratic|Independent)\b)", re.I)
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
ABBR = set(STATES.values())
NICK = {'bernie': 'bernard', 'jerry': ('gerald', 'jerrold', 'jerome', 'jeremiah'), 'ted': ('edward', 'theodore'),
        'rick': ('richard', 'frederick', 'eric'), 'ed': ('edward', 'edwin', 'edmund'), 'al': ('albert', 'alan', 'allen', 'alcee'),
        'frank': ('francis', 'franklin'), 'harry': ('henry', 'harold', 'harry'), 'chris': ('christopher', 'christian', 'christine'),
        'pat': ('patrick', 'patricia'), 'jay': ('john', 'james', 'jay'), 'tony': ('anthony', 'antonio'), 'bob': 'robert', 'rob': 'robert', 'bobby': 'robert', 'bill': 'william', 'will': 'william', 'billy': 'william',
        'jim': 'james', 'jimmy': 'james', 'joe': 'joseph', 'mike': 'michael', 'chuck': 'charles', 'charlie': 'charles',
        'dick': 'richard', 'tom': 'thomas', 'tim': 'timothy',
        'dan': 'daniel', 'danny': 'daniel', 'jeff': 'jeffrey',
        'jack': 'john', 'jon': 'jonathan', 'ben': 'benjamin', 'sam': 'samuel', 'nick': 'nicholas',
        'steve': 'steven', 'greg': 'gregory', 'ron': 'ronald', 'don': 'donald', 'ken': 'kenneth', 'larry': 'lawrence',
        'fred': 'frederick', 'hank': 'henry',
        'kit': 'christopher', 'kay': 'kathryn', 'liz': 'elizabeth', 'beth': 'elizabeth',
        'debbie': 'deborah', 'barb': 'barbara', 'patty': 'patricia', 'sue': 'susan', 'kathy': 'kathleen',
        'cathy': 'catherine', 'chet': 'chester', 'max': 'maxwell', 'zach': 'zachary', 'matt': 'matthew',
        'andy': 'andrew', 'drew': 'andrew', 'pete': 'peter', 'russ': 'russell', 'doug': 'douglas', 'dave': 'david',
        'mitch': 'addison', 'newt': 'newton', 'trent': 'chester', 'lindsey': 'lindsey', 'joni': 'joni',
        'mac': 'malcolm', 'mo': 'morris', 'butch': 'g', 'buck': 'howard', 'kika': 'eligio', 'sonny': 'g'}
SIDE_COLS = ['uid', 'conversation_id', 'broadcaster', 'program', 'title', 'url', 'speaker_label', 'match_method',
             'n_turns', 'prev_context', 'terms']


def iso(d):
    """MediaSum dates: NPR '2007-11-28', CNN unpadded '2000-1-1' -> ISO 'YYYY-MM-DD' ('' if unparseable)."""
    m = re.match(r'(\d{4})-(\d{1,2})-(\d{1,2})', d or '')
    return f'{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}' if m else ''


def norm(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z]', '', s.lower())


def parse_label(lab):
    """-> dict(name_tokens, state, chamber_hint) or None."""
    if not CUE.search(lab) or BAD.search(lab): return None
    m = LEAD_TITLE.search(lab)
    rest = lab[m.end():] if m else lab
    name = re.split(r'[(,]', rest)[0]
    if not name.strip() and m:   # "BOB CORKER, U.S. SENATOR": the name precedes the title
        name = re.split(r'[(,]', lab)[0]
        if LEAD_TITLE.search(name): return None
    name = re.sub(r"\b(?:JR|SR|II|III|IV)\b\.?", ' ', name, flags=re.I)
    toks = [t for t in re.split(r"[\s.]+", name) if t and not re.fullmatch(r"[A-Za-z]", t)]
    toks = [t for t in toks if norm(t) and norm(t) not in ('mr', 'mrs', 'ms', 'dr', 'us', 'the', 'hon')]
    if len(toks) < 2: return None
    st = None
    g = re.search(r"\((?:R|D|I)\s*-\s*([A-Z]{2})\)", lab)
    if g and g.group(1) in ABBR: st = g.group(1)
    if st is None:
        low = lab.lower()
        for full, ab in sorted(STATES.items(), key=lambda x: -len(x[0])):
            if re.search(rf"\b{full}\b", low): st = ab; break
    ch = 'S' if re.search(r"\bSEN(?:ATOR)?\b", lab, re.I) else ('H' if re.search(r"\b(?:REP(?:RESENTATIVE)?|CONGRESS(?:MAN|WOMAN))\b", lab, re.I) else None)
    g = PARTY.search(lab)
    pty = ((g.group(1) or g.group(2))[0].upper()) if g else None
    return dict(toks=toks, state=st, chamber=ch, party=pty)


class Matcher:
    def __init__(self, L):
        hs = L.hs.copy()
        hs['sur'] = hs.bioname.str.split(',').str[0].map(norm)
        giv = hs.bioname.str.split(',', n=1).str[1].fillna('')   # 'BONNER, Jr., Josiah Robins (Jo)'
        hs['given_set'] = [set(norm(t) for t in re.split(r'[\s()"]+', g) if norm(t)) for g in giv]
        pc = pd.to_numeric(hs.party_code, errors='coerce')
        hs['pty'] = ['D' if x == 100 else ('R' if x == 200 else 'I') for x in pc]
        self.by_cg = {cg: g for cg, g in hs.groupby('congress')}

    @staticmethod
    def first_ok(first, gs):
        nk = NICK.get(first, ())
        fn = {first} | ({nk} if isinstance(nk, str) else set(nk))
        return bool(fn & gs) or any(g.startswith(first) or (len(g) >= 3 and first.startswith(g)) for g in gs)

    def match(self, p, date):
        cg = congress_of(date)
        pool = self.by_cg.get(cg)
        if pool is None: return None, 'no_congress'
        toks = p['toks']
        first = norm(toks[0])
        c, any_sur = None, False
        for k in (3, 2, 1):   # surname = last k tokens, longest first (JACKSON LEE, VAN HOLLEN, WASSERMAN SCHULTZ)
            if len(toks) - k < 1: continue
            cand = pool[pool.sur == norm(''.join(toks[-k:]))]
            if not len(cand): continue
            any_sur = True
            cand = cand[[self.first_ok(first, gs) for gs in cand.given_set]]
            if len(cand): c = cand; break
        if c is None: return None, ('first_name_mismatch' if any_sur else 'no_surname')
        for key, col in (('party', 'pty'), ('state', 'state_abbrev'), ('chamber', 'chx')):   # party splits switchers
            if c.icpsr.nunique() > 1 and p.get(key):
                c2 = c[c[col] == p[key]]
                if len(c2): c = c2
        if c.icpsr.nunique() != 1: return None, 'ambiguous'
        r = c.iloc[0]
        if p['state'] and r.state_abbrev != p['state']: return None, 'name_state_conflict'
        # CNN labels often carry a wrong party letter ("SUSAN COLLINS (D), MAINE"): with name and state agreeing the party
        # letter is ignored; without a state, an R/D clash means a namesake may be meant, so the label is left out
        if not p['state'] and p.get('party') in ('R', 'D') and r.pty in ('R', 'D') and r.pty != p['party']:
            return None, 'name_party_conflict'
        return int(r.icpsr), ('name+state' if p['state'] else 'name')


def conversations(z):
    """Yield (conversation_id, [utterances]) streaming utterances.jsonl (grouped by conversation in the file)."""
    cur, buf = None, []
    with z.open(PFX + 'utterances.jsonl') as f:
        for line in io.TextIOWrapper(f, encoding='utf-8'):
            u = json.loads(line)
            if u['conversation_id'] != cur:
                if buf: yield cur, buf
                cur, buf = u['conversation_id'], []
            buf.append((u['speaker'], u['text'] or ''))
    if buf: yield cur, buf


def main(outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    L = Lookups(); M = Matcher(L)
    cols = list(pd.read_csv(COLS_FROM, nrows=0).columns)
    z = zipfile.ZipFile(ZIP)
    conv = {k: v['meta'] for k, v in json.loads(z.read(PFX + 'conversations.json')).items()}
    labels = {k: parse_label(k) for k in json.loads(z.read(PFX + 'speakers.json'))}
    labels = {k: v for k, v in labels.items() if v}
    cps = crisis_patterns(L)
    cwin = {c: ((pd.Timestamp(L.crisis(c)['start_date']) - pd.Timedelta(days=90)).strftime('%Y-%m-%d'),
                L.crisis(c)['end_date']) for c in cps}
    wars = {w: W.WARS[w] for w in ('gulf', 'afghanistan', 'iraq')}
    log = Counter(); spk = {}; per = Counter()
    rows = {'crises': [], 'wars': []}; side = {'crises': [], 'wars': []}
    for cid_conv, utts in conversations(z):
        log['conversations'] += 1
        meta = conv.get(cid_conv, {})
        d = iso(meta.get('date'))
        if not (FIRST_DAY <= d <= LAST_DAY): continue
        units = [(c, v[2], v[1]) for c, v in cps.items() if cwin[c][0] <= d <= cwin[c][1]]
        units += [(w, W.STRICT[w], '|'.join(W.STRICT_TERMS[w])) for w, (_, a, b, _, _) in wars.items() if a <= d <= b]
        if not units: continue
        lm = {}
        for s in {s for s, _ in utts}:
            if s in labels:
                key = (s, d)
                if key not in spk: spk[key] = M.match(labels[s], d)
                ic, how = spk[key]
                if ic: lm[s] = (ic, how)
        if not lm: continue
        log['conversations_with_lawmaker'] += 1
        by_ic = defaultdict(list)
        for s_, (ic_, how_) in lm.items(): by_ic[ic_].append((s_, how_))
        for unit, rx, terms in units:
            hit = [bool(rx.search(t)) for _, t in utts]
            if not any(hit): continue
            for ic, labs in by_ic.items():
                # one unit per lawmaker even when the transcript labels them several ways ("SEN. JOHN MCCAIN (R),
                # ARIZONA" and "SEN. JOHN MCCAIN, (R) ARIZONA"); a turn is kept when it names the crisis or answers a
                # turn by someone else (usually the host's question) that does
                mine = {s for s, _ in labs}
                s = ' | '.join(sorted(mine)); how = labs[0][1]
                idx, last_other = [], None
                for i, (sp, _) in enumerate(utts):
                    if sp not in mine: last_other = i; continue
                    if hit[i] or (last_other is not None and hit[last_other]): idx.append(i)
                if not idx: continue
                text = ' [...] '.join(utts[i][1].strip() for i in idx if utts[i][1].strip())
                if len(text) < 100: log['short_text'] += 1; continue
                p, note = L.person(ic, d)
                if p is None: log['not_serving'] += 1; continue
                if p.pop('_delegate', False): log['delegate'] += 1; continue
                prev = next((utts[j][1] for j in range(idx[0] - 1, -1, -1) if utts[j][0] not in mine), '')
                hid = hashlib.sha1(f'{cid_conv}|{ic}'.encode()).hexdigest()[:10]
                is_war = unit in W.WARS
                row = {k: '' for k in cols}
                row.update(corpus='MediaSum', date=d, speaker_id=f'icpsr:{ic}', text=text,
                           document_type='Broadcast interview remarks (transcript)', is_social='False',
                           human_labeled='0', **{k: str(v) for k, v in p.items()})
                row['lawmaker'] = display_name(p['bioname'])
                if is_war:
                    row.update({k: str(v) for k, v in W.war_fields(unit, d).items()}); row['uid'] = f'{unit}:msum-{hid}'
                else:
                    f = L.crisis_fields(unit, d)
                    if f is None or f['crisis_status'] not in ('pre_crisis', 'during_crisis'): continue
                    row.update({k: str(v) for k, v in f.items()}); row.update(uid=f'{unit}:msum-{hid}', crisis_id=unit)
                k = 'wars' if is_war else 'crises'
                rows[k].append(row)
                side[k].append(dict(uid=row['uid'], conversation_id=cid_conv, broadcaster=meta.get('broadcaster', ''),
                                    program=meta.get('program', ''), title=meta.get('title', ''), url=meta.get('url', ''),
                                    speaker_label=s, match_method=how, n_turns=len(idx), prev_context=prev[-1200:],
                                    terms=terms))
                per[f"{'war' if is_war else 'crisis'}:{unit}"] += 1
    for k in ('crises', 'wars'):
        D = pd.DataFrame(rows[k], columns=cols)
        assert D.uid.is_unique, f'{k}: duplicate uids'
        D.to_csv(out / f'mediasum_{k}_wide.csv.gz', index=False, lineterminator='\n')
        pd.DataFrame(side[k], columns=SIDE_COLS).to_csv(out / f'mediasum_{k}_sidecar.csv.gz', index=False)
        log[f'rows_{k}'] = len(D)
    S = pd.DataFrame([dict(label=s, date=d, icpsr=v[0] or '', how=v[1]) for (s, d), v in spk.items()])
    S.to_csv(out / 'mediasum_speakers.csv', index=False)
    res = dict(log=dict(log), candidate_labels=len(labels), label_date_matches=S.how.value_counts().to_dict(),
               by_unit=dict(sorted(per.items(), key=lambda x: -x[1])))
    json.dump(res, open(out / 'mediasum_build_log.json', 'w'), indent=1)
    print(json.dumps(res, indent=1)[:4000])


if __name__ == '__main__':
    main(sys.argv[1])
