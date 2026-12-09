"""Lawmaker turns and Congress mentions in the Kennedy Presidential Recordings transcripts (Miller Center,
"The Presidential Recordings: John F. Kennedy, The Great Crises", vols 2-3; Michael's PDFs in Transcript Evi/Cuba 1962/
Recordings). Text: pdftotext -layout.

Output 1 (one row per speaking turn by a member of Congress):  cmc_full/tapes_lawmaker_turns.csv
Output 2 (administration turns that mention Congress / lawmakers; the "sentiment log" analogue): tapes_congress_mentions.csv

Lawmakers = people the volumes' participant lists describe as "U.S. Senator" or "U.S. Representative"; matched to ICPSR
with csp.ids.match_name for the Congress sitting on the recording date (state from the participant list).
Usage: python3 scripts/cmc_tapes_parse.py TXT_DIR OUT_DIR
"""
import re, sys, csv
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csp.ids import match_name

FILES = {  # file stem -> recording date
    'Recordings_Volume_2_08_sept04': '1962-09-04', 'Recordings_Volume_2_09_sept05': '1962-09-05',
    'Recordings_Volume_2_11_sept13': '1962-09-13', 'Recordings_Volume_3_08_oct22': '1962-10-22',
    'Recordings_Volume_3_09_oct23': '1962-10-23', 'Recordings_Volume_3_10_oct24': '1962-10-24',
    'Recordings_Volume_3_11_oct25': '1962-10-25', 'Recordings_Volume_3_12_oct26': '1962-10-26',
    'Recordings_Volume_3_13_oct27': '1962-10-27', 'Recordings_Volume_3_14_oct28': '1962-10-28',
}
STATES = {'Alabama': 'AL', 'Alaska': 'AK', 'Arizona': 'AZ', 'Arkansas': 'AR', 'California': 'CA', 'Colorado': 'CO',
          'Connecticut': 'CT', 'Delaware': 'DE', 'Florida': 'FL', 'Georgia': 'GA', 'Hawaii': 'HI', 'Idaho': 'ID',
          'Illinois': 'IL', 'Indiana': 'IN', 'Iowa': 'IA', 'Kansas': 'KS', 'Kentucky': 'KY', 'Louisiana': 'LA',
          'Maine': 'ME', 'Maryland': 'MD', 'Massachusetts': 'MA', 'Michigan': 'MI', 'Minnesota': 'MN',
          'Mississippi': 'MS', 'Missouri': 'MO', 'Montana': 'MT', 'Nebraska': 'NE', 'Nevada': 'NV',
          'New Hampshire': 'NH', 'New Jersey': 'NJ', 'New Mexico': 'NM', 'New York': 'NY', 'North Carolina': 'NC',
          'North Dakota': 'ND', 'Ohio': 'OH', 'Oklahoma': 'OK', 'Oregon': 'OR', 'Pennsylvania': 'PA',
          'Rhode Island': 'RI', 'South Carolina': 'SC', 'South Dakota': 'SD', 'Tennessee': 'TN', 'Texas': 'TX',
          'Utah': 'UT', 'Vermont': 'VT', 'Virginia': 'VA', 'Washington': 'WA', 'West Virginia': 'WV',
          'Wisconsin': 'WI', 'Wyoming': 'WY'}
LABEL = re.compile(r"^\s{0,8}(?P<l>(?:President |Senator |Vice President |Robert |Speaker )?[A-Z][A-Za-z’'.\-]+(?: [A-Z][A-Za-z’'.\-]+)?)(?: \d+)?:\s+", re.M)
CONG = re.compile(r"\b(Congress|congressional|Senate|senators?|House|resolution|leaders(?:hip)?|Republicans?|"
                  r"Democrats?|the Hill|Capitol|Russell|Fulbright|Dirksen|Halleck|Vinson|Mansfield|Humphrey|"
                  r"Hickenlooper|Keating|Capehart|Goldwater|Saltonstall|Kuchel|Smathers|McCormack|Morgan)\b")

def participants(txt_dir):
    out = {}
    for f in ['Recordings_Volume_2_07_participants.txt', 'Recordings_Volume_3_07_participants.txt']:
        t = (txt_dir / f).read_text()
        t = re.sub(r'\n\s+', ' ', t)
        for m in re.finditer(r"([A-Z][A-Za-z’'\-]+), ([A-Z][^,]+?)(?:, (?:Jr|Sr)\.)?, U\.S\. (Senator|Representative), (Democrat|Republican), from ([A-Z][a-z]+(?: [A-Z][a-z]+)?)", t):
            out[m.group(1)] = dict(surname=m.group(1), given=m.group(2), chamber='Senate' if m.group(3) == 'Senator' else 'House',
                                   party=m.group(4)[0], state=STATES.get(m.group(5)))
    # members who speak on the tapes but are missing from the vol. 2-3 participant lists
    out.setdefault('Wiley', dict(surname='Wiley', given='Alexander', chamber='Senate', party='R', state='WI'))
    return out

def clean(s):
    s = re.sub(r'-\n\s*', '', s)
    s = re.sub(r'\s+', ' ', s)
    return s.strip()

def pages(text):
    """Drop running heads (first non-empty line of a page) and footnote blocks (lines starting 'NN. ' after a
    page's text) and return (page_no, meeting_title, body) per page."""
    out, title = [], ''
    for i, p in enumerate(text.split('\f')):
        lines = p.split('\n')
        ne = [j for j, l in enumerate(lines) if l.strip()]
        if not ne: continue
        head = lines[ne[0]].strip()
        mt = re.match(r"^(?:\d+\s+)?([A-Z][A-Za-z’'\- ,]+?)\s{2,}\d+$", head)
        if mt and not re.match(r'^[A-Z ,]+\d{4}', head): title = re.sub(r'\s+', ' ', mt.group(1)).replace('Cong ressional', 'Congressional').replace('Staf f', 'Staff')
        body = lines[ne[0] + 1:] if (mt or re.search(r'\d{4}$', head)) else lines
        # footnotes: from the first line that looks like "12. Text" to page end
        cut = len(body)
        for j, l in enumerate(body):
            if re.match(r'^\s{0,3}\d{1,3}\.\s+[A-Z“"]', l) and j > len(body) * 0.4:
                cut = j; break
        out.append((i + 1, title, '\n'.join(body[:cut])))
    return out

def main(txt_dir, out_dir):
    txt_dir, out_dir = Path(txt_dir), Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    P = participants(txt_dir)
    turns, mentions = [], []
    for stem, date in FILES.items():
        pg = pages((txt_dir / f'{stem}.txt').read_text())
        # stitch pages, remembering where each starts
        buf, starts = '', []
        for no, title, body in pg:
            starts.append((len(buf), no, title)); buf += body + '\n'
        marks = [m for m in LABEL.finditer(buf) if len(m.group('l').split()) <= 3]
        for k, m in enumerate(marks):
            end = marks[k + 1].start() if k + 1 < len(marks) else len(buf)
            body = buf[m.end():end]
            # stop the turn at a blank-line-separated narrative paragraph (editor's commentary is not indented)
            body = re.split(r'\n\s*\n(?=[A-Z][a-z])', body)[0]
            txt = clean(body)
            if not txt: continue
            st = max((s for s in starts if s[0] <= m.start()), key=lambda s: s[0])
            lab = m.group('l').replace('Senator ', '').strip()
            sur = lab.split()[-1].replace('’', "'")
            row = dict(source='kennedy_tapes', file=stem, date=date, page_in_file=st[1], meeting=st[2], speaker_label=m.group('l'),
                       text=txt)
            if sur in P and lab not in ('President Kennedy', 'Robert Kennedy', 'Vice President Johnson'):
                p = P[sur]
                r = match_name(f"{p['given'].split()[0]} {sur}", date, state=p['state'], chamber=p['chamber'])
                row.update(icpsr=r.get('icpsr', ''), lawmaker=f"{p['given']} {sur}", party=p['party'], state=p['state'],
                           chamber=p['chamber'], match_method=r.get('match_method', ''))
                turns.append(row)
            elif CONG.search(txt):
                row['congress_terms'] = ';'.join(sorted(set(x.lower() for x in CONG.findall(txt))))
                mentions.append(row)
    for name, rows in [('tapes_lawmaker_turns.csv', turns), ('tapes_congress_mentions.csv', mentions)]:
        keys = []
        for r in rows:
            for k in r:
                if k not in keys: keys.append(k)
        with open(out_dir / name, 'w', newline='') as fh:
            w = csv.DictWriter(fh, keys); w.writeheader(); w.writerows(rows)
    print('lawmaker turns', len(turns), 'lawmakers', len({r['lawmaker'] for r in turns}), 'mention turns', len(mentions))
    print('participant lawmakers', sorted(P))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
