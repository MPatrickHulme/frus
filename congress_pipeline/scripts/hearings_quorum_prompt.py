"""Tripartite + 8-item prompts for committee-hearing turns (CSUMF-layout statement dataset, Dec 2026 pilot).

Base instruments are the QUORUM-adapted crisis prompts used last summer -- quorum_tri_pilot.SYSTEM and
quorum_8item.SYSTEM_8Q -- which already list "committee remark" among the statement types, use a plain relevance
test, and frame the input as crisis name + crisis dates + statement date + document type. The only addition is a
short HEARING TRANSCRIPTS block (OCR noise in older transcripts; questions to witnesses). The previous speaker's turn
is shown as context when the corpus carries it (column prev_context), clearly marked as not the speaker's words.

Corpus columns used: speech_id (= uid), crisis_name, start_date, end_date, date, document_type, text, prev_context.
Text is cut at 6,000 characters as in the CSUMF runs; the context at 1,200.
Place next to 06_code (imports quorum_tri_pilot / quorum_8item from there).
"""
from quorum_tri_pilot import SYSTEM as SYSTEM_QTRI, RF as RFT
from quorum_8item import SYSTEM_8Q, RF as RF8

_HEARINGS = r"""

HEARING TRANSCRIPTS. Every statement here is one lawmaker's turn in a congressional committee hearing or executive session, usually an exchange with an administration witness. Older transcripts were scanned, so expect OCR errors: misspellings, stray characters, broken words, and occasionally a few lines of a witness's answer or an inserted document running on at the end of the turn. Read through the noise, and code only what the lawmaker says.
- A QUESTION to a witness is not by itself a position. Code a question as support or oppose only when the question itself argues for or against U.S. military force ("Why haven't we bombed the missile sites yet?" leans support; "Isn't this exactly how we got into Vietnam?" leans oppose). Neutral fact-finding questions -- about costs, troop numbers, timelines, what the administration intends -- are irrelevant unless the lawmaker also takes a side.
- Opening statements, ceremonial thanks, scheduling, and committee procedure are irrelevant.
- When a PREVIOUS TURN is shown, it is context only: it was spoken by someone else (usually the witness). Never code the previous turn's position; use it only to understand what the lawmaker is responding to."""

SYSTEM_HQ = SYSTEM_QTRI + _HEARINGS
SYSTEM_HQ8 = SYSTEM_8Q + _HEARINGS + r"""
If relevant is false, set all eight items to 0."""
RF = RFT
MAXCHARS, CTXCHARS = 6000, 1200


def _hdr(row):
    return (f"CRISIS: {row['crisis_name']}  (U.S. debate spanning {row['start_date']} to {row['end_date']}).\n"
            f"This statement's date: {row['date']}.  Document type: {row.get('document_type') or 'Committee hearing remarks'}.\n\n")


def _body(row):
    ctx = str(row.get('prev_context') or '').strip()
    if ctx and ctx.lower() != 'nan':
        ctx = ctx[-CTXCHARS:]
        pre = f"PREVIOUS TURN (context only, NOT the speaker's words):\n...{ctx}\n\n"
    else:
        pre = ''
    return pre + "STATEMENT:\n" + str(row['text'])[:MAXCHARS]


def user_prompt_hq(row):
    return (_hdr(row) + "Classify this speaker's overall position on American military force in THIS crisis as exactly "
            "ONE of: support, oppose, mixed, irrelevant.\n\n" + _body(row))


def user_prompt_hq8(row):
    return (_hdr(row) + "Code this statement on the eight binary items for American military force in THIS crisis.\n\n"
            + _body(row))


if __name__ == "__main__":
    print("SYSTEM_HQ chars:", len(SYSTEM_HQ), "| SYSTEM_HQ8 chars:", len(SYSTEM_HQ8))
    print(user_prompt_hq({"crisis_name": "Cuban Missiles (1962)", "start_date": "1962-10-16", "end_date": "1962-11-20",
                          "date": "1962-09-17", "document_type": "Committee hearing remarks (transcript)",
                          "prev_context": "Secretary RUSK. We do not regard these weapons as offensive.",
                          "text": "Mr. Secretary, why should we wait until they are operational?"}))
