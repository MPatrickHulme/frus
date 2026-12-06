"""Build the coding chunks for the Cuban Missile Crisis all-media pilot (2026-12-06).

Media coded here with the FRUS pilot codebook (cmc_pilot/method/brief2.md, adapted in cmc_full_brief.md):
  CR  : CSUMF Congressional Record speeches for crisis 196 that the CSUMF ensemble did not mark irrelevant (395)
  HRG : committee sessions not coded before: SFRC-SASC joint executive session 19 Sep 1962 (hrg-1962-sas-0063,
        unpublished transcript), SASC Ready Reserve hearing 10 Sep 1962 (HRG-1962-SAS-0016, Michael's PDF),
        SFRC Rusk briefings 11 and 16 Jan 1963 (hrg-1963-for-0040/0041), SFRC Latin America subcommittee briefing on
        Cuba 25 Jan 1963 (hrg-1963-for-0042)
  TAPE: Kennedy Presidential Recordings: leaders meeting 4 Sep, call with McCormack/Morgan/Vinson 13 Sep, leaders
        meetings 22 and 24 Oct (full chapters), plus every White House turn mentioning Congress on 5 Sep and 23-28 Oct;
        McCone memo of 23 Oct on calls to Russell, Hickenlooper, Vinson (Michael's PDF, OCR)
  NEWS: NYT articles (10 HNP PDFs + Michael's saved clippings), Atlanta Constitution 21 Sep, Guardian 31 Oct (OCR)
Already coded earlier and reused as is: FRUS, CQ Almanac 1962, hrg-1962-for-0008, hrg-1962-ash-0035, SFRC executive
sessions 1962 (vol XIV), 1 NYT article; roll calls.
Lines are wrapped at 1,000 characters (the Read tool truncates longer lines).
Scope: statements dated through 31 Oct 1962 only (Michael, 2026-12-06); the Jan 1963 SFRC briefings and NYT pieces
from November on are left out. Rows from earlier-coded sources are filtered to the same end date at merge time.
Usage: python3 scripts/cmc_full_chunks.py OUTDIR
"""
import json, re, sys, textwrap
from pathlib import Path
import pandas as pd

R = Path(__file__).resolve().parents[1]
END = '1962-10-31'  # Michael 2026-12-06: drop anything after October 1962 for now
TXT = Path('/home/user/cmc_full/txt'); OCR = Path('/home/user/cmc_full/ocr')

def wrap(s):
    out = []
    for para in s.split('\n'):
        out += textwrap.wrap(para, 1000, break_long_words=True, replace_whitespace=False) or ['']
    return '\n'.join(out)

def doc(header, body):
    return f"\n\n===== DOC | {header} =====\n{wrap(body.strip())}\n===== END DOC =====\n"

def main(outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    chunks = {}
    # CR: 4 chunks by date order, ~equal characters
    cr = pd.read_csv(R / 'data/cmc_full/cr_196.csv', dtype=str)
    cr = cr[cr.ensemble_tri_class != 'irrelevant'].sort_values(['date', 'uid'])
    tot = cr.text.str.len().sum(); k, acc = 1, 0
    for r in cr.itertuples():
        if acc > tot / 4 * k and k < 4: k += 1
        acc += len(r.text)
        h = f"medium=CR | doc_id={r.uid} | date={r.date} | chamber={r.chamber} | speaker={r.bioname} | icpsr={r.icpsr} | party={r.party} | state={r.state} | type={r.document_type}"
        chunks.setdefault(f'CR{k}', []).append(doc(h, r.text))
    # Hearings / closed sessions
    H = json.load(open('/home/user/cmc_full/hearings_sel.json'))
    meta = {'hrg-1962-sas-0063': ('Committee on Foreign Relations and Committee on Armed Services, Senate (joint executive session)', 'Relating to Cuba and the Monroe Doctrine [S.J.Res. 230 mark-up], unpublished transcript'),
            'hrg-1963-for-0040': ('Committee on Foreign Relations, Senate (executive session)', 'Briefing by Secretary of State Dean Rusk on the World Situation, vol. 1'),
            'hrg-1963-for-0041': ('Committee on Foreign Relations, Senate (executive session)', 'Briefing by Secretary of State Dean Rusk on the World Situation, vol. 2'),
            'hrg-1963-for-0042': ('Subcommittee on American Republics Affairs, Committee on Foreign Relations, Senate (executive session)', 'Briefing on Cuban Developments')}
    h1 = [doc(f"medium=HEARING | doc_id={i} | date={H[i]['published']} | committee={meta[i][0]} | title={meta[i][1]}", H[i]['text'])
          for i in ['hrg-1962-sas-0063']]
    h1.append(doc("medium=HEARING | doc_id=hrg-1962-sas-0016 | date=1962-09-10 | committee=Committee on Armed Services, Senate | title=Authorizing the President to order units and members in the Ready Reserve to active duty (S.J.Res. 224)",
                  (TXT / 'HRG-1962-SAS-0016.txt').read_text()))
    chunks['HRG1'] = h1
    if False:  # Jan 1963 SFRC briefings: dropped (Michael 2026-12-06: nothing after Oct 1962 for now)
      chunks['HRG2'] = [doc(f"medium=HEARING | doc_id={i} | date={H[i]['published']} | committee={meta[i][0]} | title={meta[i][1]}", H[i]['text'])
                      for i in ['hrg-1963-for-0040', 'hrg-1963-for-0041', 'hrg-1963-for-0042']]
    # Tapes
    T = {'Recordings_Volume_2_08_sept04': ('1962-09-04', 'Presidential Recordings vol. 2, 4 September 1962 (incl. meeting with congressional leadership on Cuba)'),
         'Recordings_Volume_2_11_sept13': ('1962-09-13', 'Presidential Recordings vol. 2, 13 September 1962 (conversation with McCormack, Morgan, Vinson)'),
         'Recordings_Volume_3_08_oct22': ('1962-10-22', 'Presidential Recordings vol. 3, 22 October 1962 (incl. meeting with the congressional leadership)'),
         'Recordings_Volume_3_10_oct24': ('1962-10-24', 'Presidential Recordings vol. 3, 24 October 1962 (incl. staff and congressional leadership briefing)')}
    def tape(stem):
        d, title = T[stem]
        return doc(f"medium=TAPE | doc_id={stem} | date={d} | title={title}", (TXT / f'{stem}.txt').read_text())
    m = pd.read_csv(R / 'data/cmc_full/tapes_congress_mentions.csv', dtype=str)
    m = m[~m.file.isin(list(T))]
    ment = '\n\n'.join(f"[{r.date} | {r.meeting} | {r.speaker_label}] {r.text}" for r in m.itertuples())
    t1 = [tape('Recordings_Volume_2_08_sept04'), tape('Recordings_Volume_2_11_sept13'),
          doc("medium=TAPE | doc_id=tapes_congress_mentions_other_days | date=1962-09-05..1962-10-28 | title=White House turns mentioning Congress on recordings of 5 Sep and 23, 25-28 Oct 1962 (excerpted turns, not full meetings)", ment),
          doc("medium=ARCHIVE_MEMO | doc_id=mccone_memo_1962-10-23 | date=1962-10-23 | title=McCone, Memorandum for the file: meetings with Senator Russell, Senator Hickenlooper and Chairman Vinson (OCR of Michael's PDF)",
              (OCR / 'VERY_IMPORT_Oct_23_Cong_meeting_support.txt').read_text())]
    chunks['TAPE1'] = t1
    chunks['TAPE2'] = [tape('Recordings_Volume_3_08_oct22'), tape('Recordings_Volume_3_10_oct24')]
    # News
    nyt = pd.read_csv(R / 'data/cmc_full/nyt/nyt_196_hits.csv', dtype=str)
    news = []
    for r in nyt[(nyt.have_pdf == 'True') & (nyt.date <= END)].itertuples():
        news.append(doc(f"medium=NEWS | doc_id=nyt-{r.docview_id} | date={r.date} | paper=New York Times | page={r.page} | title={r.title}",
                        (R / f'data/cmc_full/nyt/ocr/{r.docview_id}.txt').read_text()))
    clip = {  # Michael's saved clippings not already among the HNP PDFs above (file -> id, date, paper, title)
        'NYT_Sept_5---Sept_4_due_to_pressure_from_GOP': ('nyt-clip-1962-09-05', '1962-09-05', 'New York Times', 'Kennedy pledges any steps to bar Cuban aggression'),
        'Sept_9_NYT_Congress_push': ('nyt-115743554', '1962-09-09', 'New York Times', 'Congress speeds action on power to call reserves'),
        'Sept_11_1962_NYT_': ('nyt-clip-1962-09-11', '1962-09-11', 'New York Times', 'Senators clear Kennedy request on call-up power'),
        'Sept_13th': ('nyt-115790837', '1962-09-13', 'New York Times', '3 Senators urge a Cuba warning in call-up plan'),
        'Sept_18_NYT': ('nyt-116192405', '1962-09-18', 'New York Times', 'Rusk and Senate seek Cuba accord'),
        'Sept_20_NYT_FRONT_PAGE': ('nyt-clip-1962-09-20-front', '1962-09-20', 'New York Times', '2 Senate groups back force on Cuba if necessary (front page)'),
        'Sept_20_"Congress_on_Cuba"': ('nyt-115827892', '1962-09-20', 'New York Times', 'Congress on Cuba (editorial)'),
        'Sept_21_NYT': ('nyt-clip-1962-09-21', '1962-09-21', 'New York Times', 'Resolution to curb Cuba adopted by Senate, 86-1'),
        'Sept_21_Admin_Gets_Langauge': ('nyt-clip-1962-09-22', '1962-09-22', 'New York Times', 'House delays resolution'),
        'Sept_23_NYT': ('nyt-116161730', '1962-09-23', 'New York Times', 'Debate over Cuba'),
        'Sept_27_NYT': ('nyt-116243038', '1962-09-27', 'New York Times', 'U.S. anger at deal rises; House backs move to use force if needed'),
        'Oct_1': ('nyt-clip-1962-10-01', '1962-10-01', 'New York Times', 'Cubans scoff at resolution (AP)'),
        'VERY_IMPORT_NYT_IKE_SAYS_CR_AUMF': ('nyt-116226591', '1962-10-30', 'New York Times', 'Eisenhower says G.O.P. furnished impetus on Cuba'),
        'VERY_Important_Atl_Newspaper_CR_AUMF': ('atlcon-clip-1962-09-21', '1962-09-21', 'Atlanta Constitution', 'Meeting Cuban threat is grave duty, and President knows the best course'),
        'VERY_Important_Ike_Claims)CR_AUMF': ('guardian-clip-1962-10-31', '1962-10-31', 'The Guardian', 'Republicans claim credit for Cuban success'),
    }
    for f, (i, d, p, t) in clip.items():
        news.append(doc(f"medium=NEWS | doc_id={i} | date={d} | paper={p} | title={t} | source=OCR of Michael's saved clipping", (OCR / f'{f}.txt').read_text()))
    chunks['NEWS1'] = news
    for k, docs in chunks.items():
        s = ''.join(docs)
        (out / f'{k}.txt').write_text(s)
        print(k, len(docs), len(s), s.count('\n') + 1)

if __name__ == '__main__':
    main(sys.argv[1])
