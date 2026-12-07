"""Full-length hearing turns for the CSUMF-layout statement dataset (2026-12-07).

Same turn boundaries and ICPSR matching as hearing_parse_turns_v2.parse() (v2.2), with three additions:
1. statement_full: the whole turn. v2 cut turns at 8,000 characters (0.9% of turns); the last turn of a document keeps
   v2's 8,000-character cap because it runs on into appendices.
2. prev_label / prev_text: the label and last 1,500 characters of the segment just before the turn (usually the
   witness answer the lawmaker is responding to), for coding context.
3. session_date: the date of the sitting the turn belongs to, from GPO session headers ("WEDNESDAY, MAY 18, 1966"
   followed within 700 characters by "met"/"convened"). Multi-day hearings and executive-session volumes otherwise
   carry only their first date. Header dates must fall in [published - 7 days, published + 400 days]; volumes whose
   headers sit mostly more than 400 days before the publication date (reprints, e.g. hrg-1979-for-0043 = 1957
   sessions) keep their header dates and are flagged session_date_source = header_reprint.

Usage: python3 statements_hearings_parse.py IDS.txt OUT.csv.gz PART.jsonl.gz [PART ...]
"""
import bisect, csv, datetime as dt, gzip, json, re, statistics, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hearing_parse_turns_v2 as v2
from hearing_parse_turns_v2 import LABEL, CHAIR, NOT_NAMES, chamber_of, congress_of, Ctx, BOUND, capsish, pool_for

MON = {m: i + 1 for i, m in enumerate(['JANUARY', 'FEBRUARY', 'MARCH', 'APRIL', 'MAY', 'JUNE', 'JULY', 'AUGUST',
                                         'SEPTEMBER', 'OCTOBER', 'NOVEMBER', 'DECEMBER'])}
DAYH = re.compile(r"^[ \t]*(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY)[ ,.]+([A-Za-z]+)\.?[ \t]+(\d{1,2})[ ,.]+(\d{4})",
                  re.M | re.I)
MET = re.compile(r"\b(met|convened|reconvened)\b", re.I)


def sessions(text, published):
    pub = dt.date.fromisoformat(published)
    out = []
    for m in DAYH.finditer(text):
        mon = MON.get(m.group(2).upper())
        if not mon: continue
        try: d = dt.date(int(m.group(4)), mon, int(m.group(3)))
        except ValueError: continue
        if not MET.search(text[m.end():m.end() + 700]): continue
        if not -7 <= (d - pub).days <= 400:
            # OCR misread one digit of the year ("1905" for 1965): take the year one digit away that lands in range
            ys = str(d.year)
            for k in range(4):
                for ch in '0123456789':
                    y2 = ys[:k] + ch + ys[k + 1:]
                    if y2 == ys: continue
                    try: d2 = dt.date(int(y2), d.month, d.day)
                    except ValueError: continue
                    if -7 <= (d2 - pub).days <= 400: d = d2; break
                else: continue
                break
        if d.year < 1870 or d.year > pub.year + 2: continue
        out.append((m.start(), d))
    if not out: return [], ''
    gaps = [(d - pub).days for _, d in out]
    if statistics.median(gaps) < -400:
        return out, 'header_reprint'
    return [(p, d) for p, d in out if -7 <= (d - pub).days <= 400], 'header'


def parse_full(h):
    text = h.get('text') or ''
    if not text.strip(): return []
    date = h.get('published') or ''
    try: cg = congress_of(date)
    except Exception: return []
    ch = chamber_of(h.get('committee'))
    C = Ctx(text, cg, ch)
    chairs, roster = C.chairs()
    marks = []
    for m in LABEL.finditer(text):
        t, name = m.group('title'), m.group('name')
        if name.split()[0] in NOT_NAMES: continue
        marks.append((m.start(), m.end(), t, name))
    for m in CHAIR.finditer(text):
        marks.append((m.start(), m.end(), 'The Chairman', ''))
    marks.sort()
    starts = [a for a, _, _, _ in marks]; ends = [b for _, b, _, _ in marks]
    extra = []
    for m in BOUND.finditer(text):
        if m.group('n') and not capsish(m.group('n')): continue
        s0 = m.start('lab'); i = bisect.bisect_right(starts, s0) - 1
        if i >= 0 and ends[i] > s0: continue
        extra.append((s0, m.end(), 'BOUNDARY', ''))
    if extra: marks = sorted(marks + extra)
    ff = [m.start() for m in re.finditer('\f', text)]
    sess, sess_src = sessions(text, date)
    sess_pos = [p for p, _ in sess]
    rows = []
    for i, (s_, e, t, name) in enumerate(marks):
        last = i + 1 >= len(marks)
        end = min(len(text), e + 8000) if last else marks[i + 1][0]
        if t == 'BOUNDARY': continue
        body = text[e:end].strip()
        if not body: continue
        if t in ('Senator', 'Senators'): mch = 'Senate'
        elif t in ('Representative', 'Congressman', 'Congresswoman'): mch = 'House'
        else: mch = ch
        if t == 'The Chairman':
            res = dict(match_method='chair_unresolved')
            prior = [c for c in chairs if c[0] < s_ and c[2] != 'roster']
            tries = ([prior[-1]] if prior else []) + roster[:1]
            for c in tries:
                r = C.match(c[1], ch, None, fuzzy=False, title='The Chairman')
                if r.get('icpsr'):
                    res = dict(r); res['match_method'] = 'chair_' + c[2]; name = c[1]; break
        else:
            sm = re.match(r"(.+?)\s+of\s+(.+)$", name)
            sur, st = (sm.group(1), sm.group(2)) if sm else (name, None)
            res = C.match(sur.split()[-1], mch, st, title=t)
        explicit = t in ('Senator', 'Senators', 'Representative', 'Congressman', 'Congresswoman')
        if not explicit and res['match_method'] == 'none' and t != 'The Chairman':
            continue
        if i > 0:
            ps, pe = marks[i - 1][0], marks[i - 1][1]
            prev_label, prev_text = text[ps:pe].strip(), text[pe:s_].strip()[-1500:]
        else:
            prev_label, prev_text = '', text[max(0, s_ - 1500):s_].strip()
        k = bisect.bisect_right(sess_pos, s_) - 1
        sdate, ssrc = (sess[k][1].isoformat(), sess_src) if k >= 0 else (date, 'published')
        rows.append(dict(hearing_id=h['id'], published=date, committee=h.get('committee', ''), label=f"{t} {name}".strip(),
                         label_title=t, page=bisect.bisect_left(ff, s_) + 1, char_offset=s_, icpsr=res.get('icpsr', ''),
                         lawmaker_matched=res.get('lawmaker_matched', ''), party=res.get('party', ''), state=res.get('state', ''),
                         chamber=res.get('chamber', mch or ''), match_method=res['match_method'] + ('' if explicit or t == 'The Chairman' else '_title_mr'),
                         match_note=res.get('match_note', ''), n_chars=len(body), last_mark=int(last),
                         session_date=sdate, session_date_source=ssrc, n_sessions=len(sess),
                         statement_full=re.sub(r"[ \t]+", " ", body), prev_label=prev_label,
                         prev_text=re.sub(r"[ \t]+", " ", prev_text), _cands=res.get('_cands'), _sur=res.get('_sur')))
    for r in rows:
        if r['icpsr'] == '' and r['_cands']:
            hit = C.resolved.get((r['_sur'], r['chamber'] or ch), set()) & r['_cands']
            if len(hit) == 1:
                ic = hit.pop(); x = C.pool if (r['chamber'] or ch) == ch else pool_for(cg, r['chamber'])
                x = x[x.icpsr == ic].iloc[0]
                r.update(icpsr=ic, lawmaker_matched=x.display, party=x.party, state=x.state_abbrev, chamber=x.chamber,
                         match_method=r['match_method'].replace('ambiguous', 'hearing_propagated'))
    for j, r in enumerate(rows):
        r.pop('_cands', None); r.pop('_sur', None); r['turn_index'] = j
    return rows


if __name__ == '__main__':
    ids = set(open(sys.argv[1]).read().split())
    out = sys.argv[2]; n = k = 0; w = None
    with gzip.open(out, 'wt', newline='') as f:
        for p in sys.argv[3:]:
            for line in gzip.open(p, 'rt'):
                h = json.loads(line)
                if h['id'] not in ids: continue
                n += 1
                for r in parse_full(h):
                    if w is None: w = csv.DictWriter(f, list(r.keys())); w.writeheader()
                    w.writerow(r); k += 1
                if n % 50 == 0: print(n, k, flush=True)
    print('done', n, 'hearings', k, 'turns', flush=True)
