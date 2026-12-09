"""Prompt families for coding the new-source statements with the CSUMF three-model machinery (CMC all-sources pilot,
Dec 2026). Every family starts from last summer's QUORUM-adapted crisis prompts -- quorum_tri_pilot.SYSTEM (tripartite)
and quorum_8item.SYSTEM_8Q (eight binary items) -- and changes only what the medium requires:

  first     a lawmaker's own spoken turn in a transcript: committee hearing, executive session, unpublished hearing,
            White House meeting recording. Base + TRANSCRIPTS block (OCR noise; questions; previous turn = context).
            Same as hearings_quorum_prompt.py with the block generalised to non-hearing transcripts.
  first_v2  first + RESOLUTION WORDING FIGHTS block (direction of the change argued for vs the administration's
            draft; Michael's Dec 6 codebook rule in CSUMF's support/oppose terms). Recall test, tripartite only.
  third     a third-person account of a TARGET lawmaker (CQ Almanac paragraph; FRUS memorandum/cable passage).
            The opening paragraph is reworded to code the named target, plus a REPORTED POSITIONS block.
  pres      a President's public statement (Presidency Project). Opening reworded; PRESIDENTIAL block.
  bill      the text (or, when no text was collected, the ProQuest summary) of one bill or resolution, coded once
            per bill; the label is later attached to the sponsor and every cosponsor. BILLS block.
  report    one minority / additional / dissenting / supplemental views section of a committee report, coded once
            per section and attached to each signer. VIEWS block; longer cut (12,000 chars).
  quorum    (Dec 9) a member's press release from Congress Press (D. Willis) that Quorum does not have: CSUMF's own
            Quorum crisis instrument, UNMODIFIED (quorum_tri_pilot.SYSTEM / quorum_8item.SYSTEM_8Q as released, and
            their user_prompt, document type 'Press Release'), so new releases are coded exactly like the Quorum press
            releases whose labels re-sourced rows carry. Only change: text cut at 24,000 chars (Quorum had no cut;
            0.6% of releases are longer). PROMPT_V does not apply.
  interview (Dec 9) one lawmaker's remarks in a CNN/NPR broadcast interview (MediaSum), turns on the crisis joined by
            " [...] ". Base + INTERVIEWS block (+ AID); the other speaker's turn before = context; header names the
            programme.

Corpus columns used: speech_id, crisis_name, start_date, end_date, date, document_type, text, prev_context, target,
doc_title (v2).
Speaker names and parties are not shown, except the target lawmaker's name in third-person passages (needed to say
whom to code; the party is still withheld).

Prompt version (environment PROMPT_V, default 3; PROMPT_V=1 reproduces the Dec 7 CMC and Vietnam runs, PROMPT_V=2 the
Dec 8 pilot runs; v3 drops "public" from the opening line because the new media include private records):
  v2 (Dec 7 evening, after the face-validity reviews and Michael's 19:14 UTC codebook decision):
  - AID AND BUDGETS line in the first, first_v2, third, letter and report families: votes or statements on general
    military/foreign aid or defense budgets count for the crisis only when the text ties them to it.
  - PRESIDENTIAL block: ending or offering to end a military measure, a no-invasion assurance, or welcoming a
    settlement is oppose (mixed when the same text also threatens force); passing mentions are irrelevant.
  - first / first_v2 header names the hearing or meeting (and the sitting's printed heading in multi-session
    volumes, e.g. "BERLIN RESOLUTION (MARK-UP)"), so a turn that does not name its subject can be placed.
"""
import os
PROMPT_V = int(os.environ.get('PROMPT_V', '3'))
from quorum_tri_pilot import SYSTEM as SYSTEM_QTRI, RF as RFT
from quorum_8item import SYSTEM_8Q, RF as RF8

TRI_OPEN = ("You are shown ONE congressional statement (it may be a floor speech, press release, committee remark, "
            "newsletter, letter, or social-media post), the international crisis it concerns, and the dates that crisis "
            "spans. Assign EXACTLY ONE overall label for the speaker's position on the use of American military force "
            "IN THAT CRISIS: support, oppose, mixed, or irrelevant.")
Q8_OPEN = ("You will be shown one congressional statement (it may be a floor speech, press release, committee remark, "
           "newsletter, letter, or social-media post), the international crisis it concerns, and the dates that crisis "
           "spans. Record the speaker's expressed policy preferences about the use of American military force IN THAT "
           "CRISIS, as eight INDEPENDENT binary items.")
Q8_BLIND = ("The speaker's name and party are withheld from you deliberately. Code the text. Do not guess at "
            "partisanship and do not let an inferred party lean the classification.")
for _s, _p in ((SYSTEM_QTRI, TRI_OPEN), (SYSTEM_8Q, Q8_OPEN), (SYSTEM_8Q, Q8_BLIND)):
    assert _p in _s, _p[:60]


def _swap(base, old, new):
    return base.replace(old, new)


# ------------------------------------------------------------------ blocks
TRANSCRIPTS = r"""

TRANSCRIPTS. Every statement here is one lawmaker's turn in a transcript: a congressional committee hearing or executive session (usually an exchange with an administration witness), or a recorded meeting with the President at the White House. Older transcripts were scanned or transcribed from tape, so expect errors: misspellings, stray characters, broken words, "[unclear]" marks, and occasionally a few lines of someone else's answer or an inserted document running on at the end of the turn. Read through the noise, and code only what the lawmaker says.
- A QUESTION to a witness or to the President is not by itself a position. Code a question as support or oppose only when the question itself argues for or against U.S. military force ("Why haven't we bombed the missile sites yet?" leans support; "Isn't this exactly how we got into Vietnam?" leans oppose). Neutral fact-finding questions -- about costs, troop numbers, timelines, what the administration intends -- are irrelevant unless the lawmaker also takes a side.
- Opening statements, ceremonial thanks, scheduling, and committee procedure are irrelevant.
- When a PREVIOUS TURN is shown, it is context only: it was spoken by someone else (usually the witness or the President). Never code the previous turn's position; use it only to understand what the lawmaker is responding to."""

WORDING = r"""

RESOLUTION WORDING FIGHTS. When lawmakers argue over the text of a resolution or bill on this crisis (in committee mark-up, on the floor, or with administration officials), code the direction of the change the speaker argues for, compared with the draft the administration backs:
- pressing for STRONGER language -- firmer commitment, explicit authority or determination to use force, fewer conditions -- is support;
- pressing for TIGHTER LIMITS -- narrower authority, time limits, conditions, a further vote of Congress before force is used -- is oppose, or mixed if the speaker also clearly backs using force;
- DEFENDING the administration's draft against changes, when that draft authorizes or threatens force, is support, whatever reason the speaker gives.
This rule takes precedence over "opposing a specific amendment is not opposition" whenever the amendment fight is itself about how much force to authorize or threaten."""

REPORTED = r"""

REPORTED POSITIONS. The passage was written by a journalist or a government official, not by the lawmaker. Code ONLY the TARGET LAWMAKER named above the passage.
- Count what the passage reports the target said, urged, proposed, introduced, voted for, or did -- in direct or indirect speech ("Sen. X urged a blockade of Cuba"; "X told the President he favored an air strike"; "X introduced a resolution authorizing the use of force").
- The author's or an official's own views, guesses about how the target might react, and the bare fact that the target attended a meeting, was briefed, or received a letter are NOT the target's position: if that is all the passage says about the target, return irrelevant.
- Positions of OTHER lawmakers or officials in the same passage are not the target's position, even when the target is named next to them -- unless the passage says the target joined or shared them.
- Where the passage says the target agreed with, or objected to, a proposal or an administration action, code the target's position on that proposal or action.
- key_quote must be copied verbatim from the passage (the reported words, not words you compose)."""

PRES = r"""

PRESIDENTIAL STATEMENTS. Code the President's position as stated in this public text.
- Threats or ultimatums, announced military measures (a quarantine or blockade, alerts, reinforcements, deployments, strikes), warnings that force will be used, and demands backed by force are support.
- Calls for negotiation, restraint, or a peaceful settlement that rule out or play down force are oppose; negotiation explicitly backed by a readiness to use force is support (or mixed if the President also sets real limits on force).
- In press conferences and interviews, the reporters' questions are NOT the President's words: code only the President's answers and remarks. Answers on other subjects are irrelevant.
- Read every passage for THIS crisis only; remarks about other conflicts are not a position on this one."""

BILLS = r"""

BILLS AND RESOLUTIONS. Code the position on U.S. military force in THIS crisis that the measure itself expresses -- what enacting it would do or declare. The label is applied to the sponsor and to every cosponsor, so code what the text commits its backers to.
- Authorizing, endorsing, or declaring determination to use force (including "by whatever means may be necessary, including the use of arms"), approving or funding military action or deployments in the crisis, or urging a blockade, strikes, or intervention = support.
- Prohibiting force or cutting off funds for it, requiring withdrawal, or requiring further congressional approval before force is used = oppose. Authorizing force while imposing substantial limits (time limits, narrow missions, conditions) = mixed.
- Measures on other matters -- benefits or mail for service members, commemorations, refugees, trade, foreign aid in general, investigations -- that take no position on using force in this crisis = irrelevant.
- When only a short official summary of the measure is shown (no bill text), code from the summary; use a LOWER confidence when it is vague."""

VIEWS = r"""

COMMITTEE REPORT VIEWS. The text is one section of a congressional committee report -- the minority, additional, dissenting, supplemental, separate or individual views signed by one or more members of the committee. Code the position on U.S. military force in THIS crisis that the signers take in this section. The label is applied to every signer.
- Text quoted from the bill, the majority report, or witnesses is context; code what the signers argue.
- Views on budget, aid, or procedure that take no position on using force in this crisis are irrelevant.
- OCR errors are common in older reports; read through them."""

AID = r"""

AID AND BUDGETS. Votes or statements on general military or foreign aid, defense budgets, or authorization and appropriation bills count as a position on THIS crisis only when the text itself ties them to this crisis (for example, money for the forces fighting in it, or aid explicitly meant for it). Otherwise they are irrelevant."""

PRES_V2 = r"""
- Ending or offering to end a military measure (lifting a quarantine or blockade, standing forces down, withdrawing), assuring that the United States will not attack or invade, or welcoming a settlement that ends the confrontation is oppose -- or mixed when the same text also threatens force or keeps it in reserve.
- A text that mentions the crisis only in passing, while dealing with another subject, is irrelevant."""

if PROMPT_V >= 2:
    TRANSCRIPTS += AID; REPORTED += AID; VIEWS += AID; PRES += PRES_V2
# v3 (Michael, Dec 8 09:11 UTC): the new media include private records (executive sessions, White House tapes, FRUS),
# so the opening line no longer calls them "public" statements. The Dec 8 pilot runs used v2.
if PROMPT_V >= 3:
    _OLD, _NEW = "coding U.S. lawmakers' public statements", "coding U.S. lawmakers' statements"
    assert _OLD in SYSTEM_QTRI and _OLD in SYSTEM_8Q
    SYSTEM_QTRI = SYSTEM_QTRI.replace(_OLD, _NEW); SYSTEM_8Q = SYSTEM_8Q.replace(_OLD, _NEW)

# ------------------------------------------------------------------ systems
SYS = {}
SYS['first'] = (SYSTEM_QTRI + TRANSCRIPTS, SYSTEM_8Q + TRANSCRIPTS + "\nIf relevant is false, set all eight items to 0.")
SYS['first_v2'] = (SYSTEM_QTRI + TRANSCRIPTS + WORDING,
                   SYSTEM_8Q + TRANSCRIPTS + WORDING + "\nIf relevant is false, set all eight items to 0.")

LETTERS = r"""

LETTERS. Every statement here is a private letter or memorandum that the lawmaker wrote to the President or a senior administration official, as printed in the State Department's Foreign Relations of the United States series. Code the writer's own position. Advice counts as a position: urging more or firmer military action is support; urging restraint, negotiation, withdrawal, or limits on U.S. military involvement is oppose; backing the use of force while urging clear limits on it is mixed. Views the writer reports from other people (colleagues, constituents, foreign leaders) are context, not the writer's position, unless the writer adopts them."""
if PROMPT_V >= 2: LETTERS += AID
SYS['letter'] = (SYSTEM_QTRI + LETTERS, SYSTEM_8Q + LETTERS + "\nIf relevant is false, set all eight items to 0.")

INTERVIEWS = r"""

BROADCAST INTERVIEWS. Every statement here is what one lawmaker said on air in a television or radio interview or panel discussion (CNN or NPR transcripts). When the lawmaker spoke more than once about this crisis in the same broadcast, the turns are joined by " [...] ". Transcripts were typed quickly, so expect small errors. Code only the lawmaker's own words.
- Answers often restate or sidestep the host's question first; code what the lawmaker actually argues for or against.
- Praising or criticising the President's or the administration's handling of the crisis is a position on force only when the text makes clear whether the lawmaker wants more, less, or no American military action.
- Remarks about elections, investigations, party politics, or other crises are irrelevant, even in the same answer.
- When a PREVIOUS TURN is shown, it is context only: it was spoken by someone else (usually the host or another guest). Never code the previous turn's position; use it only to understand what the lawmaker is responding to."""
if PROMPT_V >= 2: INTERVIEWS += AID
SYS['interview'] = (SYSTEM_QTRI + INTERVIEWS, SYSTEM_8Q + INTERVIEWS + "\nIf relevant is false, set all eight items to 0.")

# Congress Press releases Quorum lacks: CSUMF's Quorum crisis instrument exactly as released (module-level SYSTEM and
# SYSTEM_8Q of quorum_tri_pilot / quorum_8item, untouched by PROMPT_V) with its own user prompts.
import quorum_tri_pilot as _QT, quorum_8item as _Q8
SYS['quorum'] = (_QT.SYSTEM, _Q8.SYSTEM_8Q)
QUORUM_DOCTYPE = 'Press Release'
# Items that are not press releases (Tweets of Congress, etc.) must show their own type, as CSUMF's Quorum rows did.
# QUORUM_DOCTYPE_FROM_ROW=1 takes row['document_type'] when it is set; default off keeps Congress Press prompts identical.
QUORUM_DOCTYPE_FROM_ROW = os.environ.get('QUORUM_DOCTYPE_FROM_ROW', '0') == '1'


def quorum_doctype(row):
    if QUORUM_DOCTYPE_FROM_ROW:
        dt = _s(row.get('document_type', '')).strip()
        if dt and dt.lower() != 'nan':
            return dt
    return QUORUM_DOCTYPE

_T_TRI = ("You are shown ONE passage from a third-person account -- a CQ Almanac news summary, or a U.S. government record "
          "such as a State Department or White House memorandum, cable, or meeting minutes -- that mentions a TARGET "
          "LAWMAKER, together with the international crisis it concerns and the dates that crisis spans. Assign EXACTLY "
          "ONE overall label for the TARGET LAWMAKER's position on the use of American military force IN THAT CRISIS, "
          "as the passage reports it: support, oppose, mixed, or irrelevant.")
_T_8Q = ("You will be shown one passage from a third-person account -- a CQ Almanac news summary, or a U.S. government "
         "record such as a State Department or White House memorandum, cable, or meeting minutes -- that mentions a "
         "TARGET LAWMAKER, together with the international crisis it concerns and the dates that crisis spans. Record "
         "the TARGET LAWMAKER's expressed policy preferences about the use of American military force IN THAT CRISIS, "
         "as the passage reports them, as eight INDEPENDENT binary items.")
_T_BLIND = ("The target lawmaker is identified by name only so that you can find them in the passage; their party is "
            "withheld. Do not guess at partisanship and do not let an inferred party lean the classification.")
SYS['third'] = (_swap(SYSTEM_QTRI, TRI_OPEN, _T_TRI) + REPORTED,
                _swap(_swap(SYSTEM_8Q, Q8_OPEN, _T_8Q), Q8_BLIND, _T_BLIND) + REPORTED
                + "\nIf relevant is false, set all eight items to 0.")

_P_TRI = ("You are shown ONE public statement by the President of the United States (a speech, address, press "
          "conference, message, proclamation, or interview), the international crisis it concerns, and the dates that "
          "crisis spans. Assign EXACTLY ONE overall label for the PRESIDENT's position on the use of American military "
          "force IN THAT CRISIS: support, oppose, mixed, or irrelevant.")
_P_8Q = ("You will be shown one public statement by the President of the United States (a speech, address, press "
         "conference, message, proclamation, or interview), the international crisis it concerns, and the dates that "
         "crisis spans. Record the PRESIDENT's expressed policy preferences about the use of American military force IN "
         "THAT CRISIS, as eight INDEPENDENT binary items.")
_P_BLIND = ("The President's name and party are withheld from you deliberately. Code the text. Do not guess at "
            "partisanship and do not let an inferred party lean the classification.")
SYS['pres'] = (_swap(SYSTEM_QTRI, TRI_OPEN, _P_TRI) + PRES,
               _swap(_swap(SYSTEM_8Q, Q8_OPEN, _P_8Q), Q8_BLIND, _P_BLIND) + PRES
               + "\nIf relevant is false, set all eight items to 0.")

# President's PRIVATE record from FRUS (frus_president.py; Michael Dec 8 22:xx UTC: "use FRUS. And just note whenever
# the president notes what theyd like to do"). Same core rubric as 'pres'; the block below replaces the public-statement
# rules with rules for letters, his meeting/call turns, and government records of his decisions.
PRES_PRIVATE = r"""

THE PRESIDENT'S PRIVATE RECORD. The text comes from the State Department's Foreign Relations of the United States (FRUS) series and is one of: (a) a letter, message, or memorandum the President wrote; (b) the President's own remarks in a meeting or telephone call, taken from a transcript, minutes, or memorandum of conversation (his turns only, joined by [...]); or (c) passages from a U.S. government record -- meeting minutes, memoranda, cables, diary entries -- that report what the President said, decided, approved, ordered, or wanted. Code the PRESIDENT's own position on American military force in THIS crisis.
- Count what the President says he wants or intends, what he decides, orders, approves, or rejects, and the instructions he gives -- including approvals or notes recorded as his.
- Ordering, approving, or pressing for military measures (deployments, reinforcements, alerts, a blockade or quarantine, strikes, intervention, escalation), threats or ultimatums backed by force, and insisting on firmness that keeps force available are support.
- Seeking a negotiated or peaceful settlement in a way that rules out or plays down force, refusing or vetoing proposed military action, and ordering restraint, a pause, a stand-down, or a withdrawal are oppose.
- Approving or using force while setting real limits on it (ruling out ground troops, limiting targets or areas, time limits, conditions) is mixed.
- A question the President asks is not by itself a position; code it only when the question itself argues for or against force.
- Views of advisers, Cabinet members, lawmakers, or foreign leaders in the same text are context, not the President's position, unless the text says the President agreed with, adopted, or rejected them -- then code his position on that proposal.
- "The President" means the President of the United States. Words or acts of the president of another country are irrelevant.
- Routine diplomatic business, courtesies, appointments, and passages about other subjects or other conflicts are irrelevant.
- Older volumes were scanned or transcribed: expect OCR errors and read through them.
- key_quote must be copied verbatim from the text."""
if PROMPT_V >= 2: PRES_PRIVATE += AID
_PP_TRI = ("You are shown ONE text from the private record of the President of the United States, as printed in the "
           "State Department's Foreign Relations of the United States series (a letter or message he wrote, his remarks "
           "in a meeting or call, or a government record of what he said or decided), the international crisis it "
           "concerns, and the dates that crisis spans. Assign EXACTLY ONE overall label for the PRESIDENT's position on "
           "the use of American military force IN THAT CRISIS: support, oppose, mixed, or irrelevant.")
_PP_8Q = ("You will be shown one text from the private record of the President of the United States, as printed in the "
          "State Department's Foreign Relations of the United States series (a letter or message he wrote, his remarks "
          "in a meeting or call, or a government record of what he said or decided), the international crisis it "
          "concerns, and the dates that crisis spans. Record the PRESIDENT's expressed policy preferences about the use "
          "of American military force IN THAT CRISIS, as eight INDEPENDENT binary items.")
_PP_BLIND = ("The President's party is not given. Code the text. Do not guess at partisanship and do not let an "
             "inferred party lean the classification.")
SYS['pres_private'] = (_swap(SYSTEM_QTRI, TRI_OPEN, _PP_TRI) + PRES_PRIVATE,
                       _swap(_swap(SYSTEM_8Q, Q8_OPEN, _PP_8Q), Q8_BLIND, _PP_BLIND) + PRES_PRIVATE
                       + "\nIf relevant is false, set all eight items to 0.")

_B_TRI = ("You are shown the text (or, when no text was collected, the official summary) of ONE bill or resolution "
          "introduced in the U.S. Congress, the international crisis it may concern, and the dates that crisis spans. "
          "Assign EXACTLY ONE overall label for the position on the use of American military force IN THAT CRISIS that "
          "the measure expresses: support, oppose, mixed, or irrelevant.")
_B_8Q = ("You will be shown the text (or, when no text was collected, the official summary) of one bill or resolution "
         "introduced in the U.S. Congress, the international crisis it may concern, and the dates that crisis spans. "
         "Record the policy preferences about the use of American military force IN THAT CRISIS that the measure "
         "expresses, as eight INDEPENDENT binary items.")
_B_BLIND = ("The sponsors' names and parties are withheld from you deliberately. Code the text. Do not guess at "
            "partisanship and do not let an inferred party lean the classification.")
SYS['bill'] = (_swap(SYSTEM_QTRI, TRI_OPEN, _B_TRI) + BILLS,
               _swap(_swap(SYSTEM_8Q, Q8_OPEN, _B_8Q), Q8_BLIND, _B_BLIND) + BILLS
               + "\nIf relevant is false, set all eight items to 0.")

_R_TRI = ("You are shown ONE section of a congressional committee report (minority, additional, dissenting, "
          "supplemental, separate, or individual views), the international crisis it may concern, and the dates that "
          "crisis spans. Assign EXACTLY ONE overall label for the SIGNERS' position on the use of American military "
          "force IN THAT CRISIS: support, oppose, mixed, or irrelevant.")
_R_8Q = ("You will be shown one section of a congressional committee report (minority, additional, dissenting, "
         "supplemental, separate, or individual views), the international crisis it may concern, and the dates that "
         "crisis spans. Record the SIGNERS' expressed policy preferences about the use of American military force IN "
         "THAT CRISIS, as eight INDEPENDENT binary items.")
_R_BLIND = ("The signers' names and parties are withheld where possible. Code the text. Do not guess at partisanship "
            "and do not let an inferred party lean the classification.")
SYS['report'] = (_swap(SYSTEM_QTRI, TRI_OPEN, _R_TRI) + VIEWS,
                 _swap(_swap(SYSTEM_8Q, Q8_OPEN, _R_8Q), Q8_BLIND, _R_BLIND) + VIEWS
                 + "\nIf relevant is false, set all eight items to 0.")

RF = RFT
MAXCHARS = {'first': 6000, 'first_v2': 6000, 'third': 6000, 'pres': 6000, 'bill': 6000, 'report': 12000, 'letter': 12000,
            'pres_private': 12000, 'interview': 6000, 'quorum': 24000}
CTXCHARS = 1200
NOUN = {'first': "this speaker's", 'first_v2': "this speaker's", 'third': "the TARGET LAWMAKER's",
        'pres': "the President's", 'bill': "this measure's", 'report': "the signers'", 'letter': "the writer's",
        'pres_private': "the President's", 'interview': "this speaker's"}
LABEL = {'first': 'STATEMENT', 'first_v2': 'STATEMENT', 'third': 'PASSAGE', 'pres': 'STATEMENT',
         'bill': 'MEASURE', 'report': 'VIEWS SECTION', 'letter': 'LETTER', 'pres_private': 'RECORD', 'interview': 'STATEMENT'}


def _s(v):
    v = '' if v is None else str(v).strip()
    return '' if v.lower() == 'nan' else v


def _hdr(fam, row):
    h = (f"CRISIS: {row['crisis_name']}  (U.S. debate spanning {row['start_date']} to {row['end_date']}).\n"
         f"This {'measure' if fam == 'bill' else 'document'}'s date: {row['date']}.  "
         f"Document type: {_s(row.get('document_type')) or 'Congressional statement'}.\n")
    if fam == 'third' and _s(row.get('target')):
        h += f"TARGET LAWMAKER: {_s(row.get('target'))}\n"
    if PROMPT_V >= 2 and fam in ('first', 'first_v2') and _s(row.get('doc_title')):
        h += f"Hearing or meeting: {_s(row.get('doc_title'))[:300]}\n"
    if fam == 'pres_private' and _s(row.get('doc_title')):
        h += f"FRUS document: {_s(row.get('doc_title'))[:300]}\n"
    if fam == 'interview' and _s(row.get('doc_title')):
        h += f"Broadcast: {_s(row.get('doc_title'))[:300]}\n"
    return h + "\n"


def _body(fam, row):
    ctx = _s(row.get('prev_context'))
    pre = ''
    if ctx and fam in ('first', 'first_v2', 'interview'):
        pre = f"PREVIOUS TURN (context only, NOT the speaker's words):\n...{ctx[-CTXCHARS:]}\n\n"
    return pre + f"{LABEL[fam]}:\n" + _s(row['text'])[:MAXCHARS[fam]]


def _qrow(row):
    return {'crisis': row['crisis_name'], 'crisis_start': row['start_date'], 'crisis_end': row['end_date'],
            'Date': row['date'], 'Document Type': quorum_doctype(row), 'Content': _s(row['text'])[:MAXCHARS['quorum']]}


def make_up(fam, scheme):
    if fam == 'quorum':
        f = _QT.user_prompt if scheme == 'tri' else _Q8.user_prompt
        return lambda row: f(_qrow(row))
    if scheme == 'tri':
        def up(row):
            return (_hdr(fam, row) + f"Classify {NOUN[fam]} overall position on American military force in THIS crisis "
                    "as exactly ONE of: support, oppose, mixed, irrelevant.\n\n" + _body(fam, row))
    else:
        def up(row):
            return (_hdr(fam, row) + f"Code {NOUN[fam]} position on the eight binary items for American military "
                    "force in THIS crisis.\n\n" + _body(fam, row))
    return up


def config(fam, tag, corpus):
    return dict(tag=tag, corpus=corpus,
                tri=dict(system=SYS[fam][0], rf=RF, up=make_up(fam, 'tri'), maxtok=220),
                **{'8item': dict(system=SYS[fam][1], rf=RF8, up=make_up(fam, '8item'), maxtok=400)})


if __name__ == '__main__':
    for f, (a, b) in SYS.items():
        print(f, 'tri', len(a), '8item', len(b))
    print(make_up('third', 'tri')({'crisis_name': 'Cuban Missiles (1962)', 'start_date': '1962-10-16',
                                   'end_date': '1962-11-20', 'date': '1962-10-22', 'target': 'Richard B. Russell',
                                   'document_type': 'Government record of a lawmaker (FRUS, third person)',
                                   'text': 'Senator Russell said he favored an invasion.'}))
