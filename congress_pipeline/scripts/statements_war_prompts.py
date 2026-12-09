"""Prompt families for the new-media WAR files (2026-12-08), the war counterpart of statements_pilot_prompts.py.

Base = CSUMF's own war instrument for each war (06_code/<war>_war_prompt.py: the tripartite system prompt written for
CR_wars_wide, plus its dated TIMELINE of U.S. action), so new-media war labels are judged exactly as the Record's war
labels: support / oppose RELATIVE TO WHAT THE UNITED STATES WAS DOING AT THE STATEMENT'S DATE. Changes, and only these:
  1. Opening paragraph: "coding U.S. lawmakers' statements" (not "floor speeches"); who is blinded depends on the family.
  2. Second paragraph names the medium instead of "ONE Congressional Record speech", and the subject being coded (the
     speaker, the TARGET LAWMAKER, the President, the measure, the signers, the writer).
  3. "speech" -> "statement" in the instructions; the CR-specific TEXT CONVENTIONS paragraph -> a general OCR note.
  4. The medium blocks of the crisis families are appended (TRANSCRIPTS, REPORTED POSITIONS, PRESIDENTIAL STATEMENTS
     incl. the v2 lines, BILLS AND RESOLUTIONS, COMMITTEE REPORT VIEWS, LETTERS), with "crisis" -> "war". The crisis
     families' AID AND BUDGETS block is NOT added: each war instrument has its own aid / appropriations carve-outs
     (e.g. WWII treats Lend-Lease as force-adjacent), and those govern.
  5. User message: the CONFLICT line and the TIMELINE come FIRST and the statement's date after them, so the long fixed
     part of every request is one cacheable prefix (CSUMF put the date between them). Same content otherwise.
8-ITEM SCHEME (added Dec 8, 16:5x UTC; Michael typed "do all on 8 pt"): CSUMF's own war 8-item instruments are
SYSTEM_8Q (quorum_8item, the crisis 8-item codebook) left untouched + an additive war suffix (WAR-LONG REFERENT,
RELEVANCE PRIOR, TEXT CONVENTIONS) in wwi/wwii/gulf/afghan_war_prompt.py and korea/vietnam/iraq_war_prompt8.py. The
new-media 8-item war prompt is the same construction: the crisis families' 8-item core for this medium
(statements_pilot_prompts: SYSTEM_8Q v3 with the family's opening and blinding sentences), + CSUMF's war suffix for
this war with "speech" -> "statement", "Congressional Record" dropped from the relevance prior and the CR-specific TEXT
CONVENTIONS paragraph replaced by the general OCR note (as in the tripartite version), + the same medium block as the
tripartite war prompt (no crisis AID block), + "If relevant is false, set all eight items to 0." User message: same
CONFLICT + TIMELINE prefix and header as the tripartite war prompt; only the closing instruction asks for the eight
items. Schema RF8 (quorum_8item.RF), max 400 output tokens, as in the crisis-file 8-item runs.
DEC 9 additions: 'interview' (MediaSum broadcast remarks; same construction, INTERVIEWS block) and 'quorum'
(Congress Press releases that Quorum lacks, Afghanistan and Iraq only): CSUMF's own Quorum WAR instruments unmodified
(afghan_quorum_prompt / iraq_quorum_prompt: system, RF and user prompts as released, document type 'Press Release'),
text cut at 24,000 characters, so new releases are coded exactly like the Quorum war press releases whose labels the
re-sourced rows carry.
Usage: config(war, fam, tag, corpus) -> war_batch config with 'tri' and '8item' schemes."""
import os, re, sys
CODE = os.environ.get('CSUMF_CODE', os.path.expanduser('~/Documents/CSUMF_WARS_RELEASE/06_code'))
if CODE not in sys.path: sys.path.insert(0, CODE)
import importlib
import statements_pilot_prompts as SP

MOD = {'wwi': ('wwi_war_prompt', 'SYSTEM_WW1', 'TIMELINE_WW1'), 'wwii': ('wwii_war_prompt', 'SYSTEM_WW2', 'TIMELINE_WW2'),
       'korea': ('korea_war_prompt', 'SYSTEM_KW', 'TIMELINE_KOREA'), 'vietnam': ('vietnam_war_prompt', 'SYSTEM_VW', 'TIMELINE'),
       'gulf': ('gulf_war_prompt', 'SYSTEM_GW', 'TIMELINE_GULF'), 'afghanistan': ('afghan_war_prompt', 'SYSTEM_AW', 'TIMELINE_AFGHAN'),
       'iraq': ('iraq_war_prompt', 'SYSTEM_IW', 'TIMELINE_IRAQ')}
REFERENT = {'wwi': 'in the European war', 'wwii': 'against the Axis', 'korea': 'in Korea', 'vietnam': 'in Indochina',
            'gulf': 'against Iraq', 'afghanistan': 'in Afghanistan', 'iraq': 'in Iraq'}
OPEN0 = ("You are a nonpartisan congressional analyst coding U.S. floor speeches for a political science project on war "
         "powers. The speaker's name and party are withheld; judge only the text, and never guess partisanship.")
NEW0 = "You are a nonpartisan congressional analyst coding U.S. lawmakers' statements for a political science project on war powers. "
BLIND = {'first': "The speaker's name and party are withheld; judge only the text, and never guess partisanship.",
         'third': "The target lawmaker is named only so that you can find them in the passage; their party is withheld. Judge only the text, and never guess partisanship.",
         'pres': "The President's name and party are withheld; judge only the text, and never guess partisanship.",
         'bill': "The sponsors' names and parties are withheld; judge only the text, and never guess partisanship.",
         'report': "The signers' names and parties are withheld where possible; judge only the text, and never guess partisanship.",
         'letter': "The writer's name and party are withheld; judge only the text, and never guess partisanship.",
         'pres_private': "The President's party is not given; judge only the text, and never guess partisanship.",
         'interview': "The speaker's name and party are withheld; judge only the text, and never guess partisanship."}
MEDIUM = {'first': "ONE lawmaker's turn in a transcript (a congressional committee hearing or executive session, or a recorded meeting with the President at the White House)",
          'third': "ONE passage from a third-person account (a CQ Almanac news summary, or a U.S. government record such as a State Department or White House memorandum, cable, or meeting minutes) that mentions a TARGET LAWMAKER",
          'pres': "ONE public statement by the President of the United States (a speech, address, press conference, message, proclamation, or interview)",
          'bill': "the text (or, when no text was collected, the official summary) of ONE bill or resolution introduced in the U.S. Congress",
          'report': "ONE section of a congressional committee report (the minority, additional, dissenting, supplemental, separate, or individual views)",
          'letter': "ONE letter or memorandum that a lawmaker wrote to the President or a senior administration official, as printed in the State Department's Foreign Relations of the United States series",
          'interview': "ONE lawmaker's remarks on air in a television or radio interview or panel discussion (a CNN or NPR transcript)",
          'pres_private': "ONE text from the private record of the President of the United States, as printed in the State Department's Foreign Relations of the United States series (a letter or message he wrote, his remarks in a meeting or call, or a government record of what he said or decided)"}
SUBJECT = {'first': "the speaker's position", 'third': "the TARGET LAWMAKER's position, as the passage reports it,",
           'pres': "the PRESIDENT's position", 'bill': "the position that the measure expresses", 'report': "the SIGNERS' position",
           'letter': "the writer's position", 'pres_private': "the PRESIDENT's position", 'interview': "the speaker's position"}
TEXTCONV = ("TEXT CONVENTIONS: much of this text was scanned from print or typescript, so expect OCR errors (broken or run-together "
            "words, stray characters, periods where commas belong, running page heads) -- read through them as prose. Some entries "
            "begin or end mid-sentence; code whatever is expressed, else irrelevant.")


def _war(text):
    for a, b in (("THIS crisis", "THIS war"), ("this crisis", "this war"), ("the crisis", "the war")):
        text = text.replace(a, b)
    return text


BLOCKS = {'first': SP.TRANSCRIPTS.split(SP.AID)[0], 'third': SP.REPORTED.split(SP.AID)[0], 'pres': SP.PRES,
          'bill': SP.BILLS, 'report': SP.VIEWS.split(SP.AID)[0], 'letter': SP.LETTERS.split(SP.AID)[0],
          'pres_private': SP.PRES_PRIVATE.split(SP.AID)[0], 'interview': SP.INTERVIEWS.split(SP.AID)[0]}   # pres_private: president's private FRUS record (frus_president.py)
BLOCKS = {k: _war(v) for k, v in BLOCKS.items()}


def base(war):
    m, s, t = MOD[war]
    mod = importlib.import_module(m)
    src = open(mod.__file__).read()
    conflict = re.search(r'CONFLICT: ([^"\\]+)', src).group(1).strip()
    return getattr(mod, s), getattr(mod, t), conflict


def system(war, fam):
    S, _, _ = base(war)
    assert S.startswith(OPEN0), war
    paras = S.split('\n\n')
    paras[0] = NEW0 + BLIND[fam]
    p1 = paras[1]
    assert p1.startswith('You are shown ONE Congressional Record speech'), (war, p1[:80])
    p1 = p1.replace('ONE Congressional Record speech', MEDIUM[fam], 1)
    assert "label for the speaker's position" in p1, (war, p1[:300])
    p1 = p1.replace("label for the speaker's position", "label for " + SUBJECT[fam], 1)
    paras[1] = p1
    k = [i for i, p in enumerate(paras) if p.startswith('TEXT CONVENTIONS')]
    assert len(k) == 1, war
    paras[k[0]] = TEXTCONV
    out = '\n\n'.join(paras)
    out = re.sub(r"\bspeeches\b", "statements", out); out = re.sub(r"\bspeech\b", "statement", out)
    out = re.sub(r"\bSpeech\b", "Statement", out); out = re.sub(r"\bSPEECH\b", "STATEMENT", out)
    return out + BLOCKS[fam]


MOD8 = {'wwi': ('wwi_war_prompt', 'SYSTEM_WW18'), 'wwii': ('wwii_war_prompt', 'SYSTEM_WW28'),
        'korea': ('korea_war_prompt8', 'SYSTEM_KW8'), 'vietnam': ('vietnam_war_prompt8', 'SYSTEM_VW8'),
        'gulf': ('gulf_war_prompt', 'SYSTEM_GW8'), 'afghanistan': ('afghan_war_prompt', 'SYSTEM_AW8'),
        'iraq': ('iraq_war_prompt8', 'SYSTEM_IW8')}
TEXTCONV8 = TEXTCONV.replace("else irrelevant.", "else relevant=false.")
_sw = SP._swap
CORE8 = {'first': SP.SYSTEM_8Q, 'letter': SP.SYSTEM_8Q, 'interview': SP.SYSTEM_8Q,
         'third': _sw(_sw(SP.SYSTEM_8Q, SP.Q8_OPEN, SP._T_8Q), SP.Q8_BLIND, SP._T_BLIND),
         'pres': _sw(_sw(SP.SYSTEM_8Q, SP.Q8_OPEN, SP._P_8Q), SP.Q8_BLIND, SP._P_BLIND),
         'bill': _sw(_sw(SP.SYSTEM_8Q, SP.Q8_OPEN, SP._B_8Q), SP.Q8_BLIND, SP._B_BLIND),
         'report': _sw(_sw(SP.SYSTEM_8Q, SP.Q8_OPEN, SP._R_8Q), SP.Q8_BLIND, SP._R_BLIND),
         'pres_private': _sw(_sw(SP.SYSTEM_8Q, SP.Q8_OPEN, SP._PP_8Q), SP.Q8_BLIND, SP._PP_BLIND)}


def war_suffix8(war):
    """CSUMF's additive war block for the 8-item instrument, adapted to the new media."""
    import quorum_8item as Q
    m, s = MOD8[war]
    S = getattr(importlib.import_module(m), s)
    assert S.startswith(Q.SYSTEM_8Q), war
    paras = S[len(Q.SYSTEM_8Q):].split('\n\n')
    k = [i for i, p in enumerate(paras) if p.startswith('TEXT CONVENTIONS')]
    assert len(k) == 1 and paras[1].startswith('WAR-LONG REFERENT') and paras[2].startswith('RELEVANCE PRIOR'), war
    paras[k[0]] = TEXTCONV8
    paras[2] = paras[2].replace('These Congressional Record speeches', 'These statements')
    out = '\n\n'.join(paras)
    out = re.sub(r"\bspeeches\b", "statements", out); out = re.sub(r"\bspeech\b", "statement", out)
    out = re.sub(r"\bSpeech\b", "Statement", out); out = re.sub(r"\bSPEECH\b", "STATEMENT", out)
    assert 'Congressional Record' not in out, (war, out[:200])
    return out


def system8(war, fam):
    return CORE8[fam] + war_suffix8(war) + BLOCKS[fam] + "\nIf relevant is false, set all eight items to 0."


NOUN = {'first': "this speaker's", 'third': "the TARGET LAWMAKER's", 'pres': "the President's", 'bill': "this measure's",
        'report': "the signers'", 'letter': "the writer's", 'pres_private': "the President's", 'interview': "this speaker's"}


def make_up(war, fam, scheme='tri'):
    _, T, conflict = base(war)
    pre = (f"CONFLICT: {conflict}\n\nWHAT THE UNITED STATES WAS ACTUALLY DOING (use the statement's date with the timeline "
           f"below to fix what was under debate AT THIS DATE, and judge the position relative to that):\n{T}\n\n")
    def up(row):
        h = (f"This {'measure' if fam == 'bill' else 'document'}'s date: {row['date']}.  "
             f"Document type: {SP._s(row.get('document_type')) or 'Congressional statement'}.\n")
        if fam == 'third' and SP._s(row.get('target')): h += f"TARGET LAWMAKER: {SP._s(row.get('target'))}\n"
        if fam == 'first' and SP._s(row.get('doc_title')): h += f"Hearing or meeting: {SP._s(row.get('doc_title'))[:300]}\n"
        if fam == 'pres_private' and SP._s(row.get('doc_title')): h += f"FRUS document: {SP._s(row.get('doc_title'))[:300]}\n"
        if fam == 'interview' and SP._s(row.get('doc_title')): h += f"Broadcast: {SP._s(row.get('doc_title'))[:300]}\n"
        if scheme == '8item':
            return (pre + h + f"\nCode {NOUN[fam]} position on the eight binary items for American military force "
                    f"{REFERENT[war]} as of this {'measure' if fam == 'bill' else 'document'}'s date.\n\n" + SP._body(fam, row))
        return (pre + h + f"\nClassify {NOUN[fam]} overall position on American military force {REFERENT[war]} as exactly "
                "ONE of: support, oppose, mixed, irrelevant.\n\n" + SP._body(fam, row))
    return up


QMOD = {'afghanistan': ('afghan_quorum_prompt', 'SYSTEM_AQ', 'SYSTEM_AQ8', 'user_prompt_aq', 'user_prompt_aq8'),
        'iraq': ('iraq_quorum_prompt', 'SYSTEM_IQ', 'SYSTEM_IQ8', 'user_prompt_iq', 'user_prompt_iq8')}


def quorum_config(war, tag, corpus):
    m, s3, s8, u3, u8 = QMOD[war]
    mod = importlib.import_module(m)
    def wrap(f):
        return lambda row: f(dict(row, document_type=SP.quorum_doctype(row), text=SP._s(row['text'])[:SP.MAXCHARS['quorum']]))
    return dict(tag=tag, corpus=corpus, tri=dict(system=getattr(mod, s3), rf=mod.RF, up=wrap(getattr(mod, u3)), maxtok=220),
                **{'8item': dict(system=getattr(mod, s8), rf=mod.RF8, up=wrap(getattr(mod, u8)), maxtok=400)})


def config(war, fam, tag, corpus):
    if fam == 'quorum': return quorum_config(war, tag, corpus)
    return dict(tag=tag, corpus=corpus, tri=dict(system=system(war, fam), rf=SP.RF, up=make_up(war, fam), maxtok=220),
                **{'8item': dict(system=system8(war, fam), rf=SP.RF8, up=make_up(war, fam, '8item'), maxtok=400)})


if __name__ == '__main__':
    for w in MOD:
        for f in BLOCKS:
            s = system(w, f); u = make_up(w, f)({'date': '1966-05-04', 'text': 'x', 'document_type': 'Committee hearing remarks (transcript)', 'target': 'Sen. J. W. Fulbright'})
            print(w, f, 'system', len(s), 'user prefix', len(u))
    print(system('vietnam', 'first')[:1500]); print('...'); print(system('vietnam', 'first')[-2500:])
    print(make_up('gulf', 'third')({'date': '1990-11-30', 'text': 'Sen. Nunn urged that sanctions be given more time.', 'target': 'Sen. Sam Nunn',
                                    'document_type': 'CQ Almanac account of a lawmaker (third person)'})[-700:])
