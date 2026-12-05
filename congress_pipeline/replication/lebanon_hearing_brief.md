# Brief: code congressional hearings on Lebanon 1983-84 (CSUMF crisis 10104)

Context: US Marines in the Multinational Force (MNF) in Beirut, Aug 1982 to Feb 1984. Key events: Aug-Sept 1983 fighting and Marine deaths; Sept 1983 debate and passage of the Multinational Force in Lebanon Resolution (S.J.Res. 159 / H.J.Res. 364, 18-month War Powers authorization, a compromise with the Reagan administration); Oct 23 1983 barracks bombing (241 killed); Dec 1983 US air strikes; Jan-Feb 1984 pressure to withdraw; Feb 7 1984 Reagan announces redeployment. The administration's position throughout: keep the Marines in the MNF, oppose withdrawal deadlines, accept the 18-month authorization.

Task: read each assigned hearing transcript IN FULL (Read the whole file in chunks; do not skim or sample) and code every MEMBER OF CONGRESS (senators and representatives, including chairs and the member-witnesses) whose statements reveal a position on the use of US force in Lebanon. Do NOT code executive witnesses (Shultz, Weinberger, Dam, Kelley, etc.) as positions, but DO record their statements about what Congress thinks in sentiment rows.

## Position rows: at most ONE row per lawmaker per hearing (their dominant position over the session). Fields:
- lawmaker: full name as best known (e.g. "Thomas F. Eagleton"); chamber: "Senate" or "House"; state: two-letter postal code
- date: YYYY-MM-DD of the session (use the day they spoke if multi-day)
- position_category, one of:
  - favors_stronger_force (wants more force, retaliation, expanded mission, stronger posture)
  - critical_admin_too_weak (says the administration is too timid or restrained)
  - favors_force_as_taken (backs the deployment and the current mission as is)
  - supports_admin_unspecified (backs the administration or the 18-month resolution without a specific force argument)
  - favors_force_conditional (backs keeping the Marines only under stated conditions)
  - opposes_force_prefers_diplomacy (opposes the military role and prefers diplomacy)
  - opposes_force_favors_withdrawal (wants the Marines out or a withdrawal deadline)
  - favors_limits_on_force (wants a shorter authorization, tighter War Powers limits, a reduced mission or a cap)
  - procedural_war_powers (only argues War Powers procedure or constitutional process, with no stance on the deployment itself)
  - no_clear_position
- contact_type: "hearing_question" for committee members, "hearing_testimony" for a member testifying as a witness, "committee_markup" for markup and business meetings
- quote: a SHORT verbatim span (5 to 25 words) copied EXACTLY from the .txt file, including any OCR misspellings. Choose a span that does not cross a line break with a hyphenated word or a page header. It must be a contiguous substring of the file after whitespace is collapsed.
- summary: one or two sentences in your own words
- uncertain: true when the position is inferred only from the direction of the member's questions or is ambiguous; uncertainty_note: say why.
- For markups with recorded committee votes on Lebanon amendments (e.g. a 60-day or 6-month limit, withdrawal), use the member's vote to inform the row and say so in the summary.

## Sentiment rows: passages about what lawmakers (named or collective) think or will think about force in Lebanon, e.g. "Congress will not support...", "the votes aren't there", a witness saying Congress's debate encourages the Syrians, a member reporting constituent pressure. Fields: date, anticipated_or_actual ("anticipated" or "actual"), direction (pressure_for_more_force, pressure_for_restraint, support_for_admin, mixed, unclear), speakers, lawmakers_discussed, lawmakers_named (list of full names), summary, quote (verbatim, same rules).

## Output: write one JSON file per hearing to /home/user/frus/congress_pipeline/extracts/10104_hearing_<id>.json with exactly this shape:
{"source": {"source_family": "hearing", "source_id": "<id>", "source_title": "<title, committee, date(s), ProQuest Congressional citation in caps>", "url": "https://congressional.proquest.com/congressional/docview/t29.d30.<id>"},
 "positions": [ {lawmaker, chamber, state, date, position_category, contact_type, quote, summary, uncertain?, uncertainty_note?}, ... ],
 "sentiment": [ {date, anticipated_or_actual, direction, speakers, lawmakers_discussed, lawmakers_named, summary, quote}, ... ]}

## Verify before finishing. From /home/user/frus/congress_pipeline run (Python with -I is not needed, this is the project's own code):
python3 -c "import json,sys;from csp.records import verify;t=open('data/raw/hearing/'+sys.argv[1]+'.txt').read();d=json.load(open('extracts/10104_hearing_'+sys.argv[1]+'.json'));bad=[r['quote'] for r in d['positions']+d['sentiment'] if not verify(r['quote'],t)];print(len(d['positions']),len(d['sentiment']),'bad:',bad)" <id>
Fix every failing quote by choosing a shorter exact span, until bad is empty.

Do not edit any other file. Do not run git. Your final message: one line per hearing with counts of positions and sentiment rows and the number of distinct lawmakers, plus anything odd (unreadable pages, missing days).
