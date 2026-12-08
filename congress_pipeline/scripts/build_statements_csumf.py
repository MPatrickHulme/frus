"""Statement-level dataset of the new congressional sources in the exact CSUMF master layout (2026-12-07).

Target layout: CSUMF_WARS_RELEASE/01_masters/CR_crises_wide.csv and Quorum_crises_wide.csv (102 columns, same order,
QUOTE_ALL, LF line ends). One row per crisis x statement; uid = crisis_id:speech_id. Label columns are left empty
for the LLM run (human_labeled = 0). Extras that are not master columns go to a sidecar keyed by uid.

Source implemented so far: published hearings (ProQuest Congressional, hearings_all), restricted as Michael asked
for the pilot (Dec 7): hearing x crisis links rated core or related (hearing_relevance.csv), lawmaker turns whose
cleaned text has at least 100 characters. Turns come from statements_hearings_parse.py (full-length turns, previous
segment, sitting date). v2.3 (Dec 7): in-window turns whose crisis topic is not named in the turn, within 3,000
characters before it, in the sitting title, or densely in the sitting (topic_ctx) go to
hearings_core_related_csumf_offtopic.csv instead of the main file.

Usage: python3 build_statements_csumf.py hearings OUTDIR HFULL_1.csv.gz [HFULL_2 ...]
"""
import os, csv, gzip, json, re, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from csumf_lookups import Lookups, C4
ON_TOPIC = {'turn', 'near', 'title', 'sitting_dense'}   # statements_hearings_parse.py v2.3 topic_ctx

COLS = ("uid corpus crisis_id crisis_name era period date start_date end_date us_force_init crisis_status combat_status "
        "speaker_id lawmaker bioname icpsr state district party chamber fp_elite cmte_foreign_affairs_relations "
        "cmte_armed_services cmte_appropriations cmte_intelligence leadership text document_type is_social us_escalation "
        "escalation_label us_deaths continuing_war ensemble_tri_class ensemble_tri_num ensemble_8_GenSupp ensemble_8_GrdSupp "
        "ensemble_8_AirSupp ensemble_8_NavSupp ensemble_8_GenOpp ensemble_8_GrdOpp ensemble_8_AirOpp ensemble_8_NavOpp "
        "human_labeled human_relevant human_GenSupp human_GrdSupp human_AirSupp human_NavSupp human_GenOpp human_GrdOpp "
        "human_AirOpp human_NavOpp human_class").split()
for m in ('grok', 'luna', 'gemini'):
    COLS += [f'{m}_tri_class', f'{m}_tri_num', f'{m}_tri_conf', f'{m}_tri_kq'] + \
            [f'{m}_8_{k}' for k in ('GenSupp', 'GrdSupp', 'AirSupp', 'NavSupp', 'GenOpp', 'GrdOpp', 'AirOpp', 'NavOpp')] + \
            [f'{m}_8_conf', f'{m}_8_kq']
COLS += ['OpenAI_Model', 'OpenAI_run_date', 'xAI_Model', 'xAI_run_date', 'Google_Model', 'Google_run_date']
assert len(COLS) == 102, len(COLS)

PROJ = Path('/mnt/project-files/congress_pipeline')
CTRL = re.compile(r'[\x00-\x08\x0b-\x1f\x7f]')
PAGENUM = re.compile(r'^\s*[\[(]?\d{1,4}[\])]?\s*$')
RUNHEAD = re.compile(r'^\s*(\d{1,4}\s+[A-Z][A-Z0-9 ,.\'&-]{3,70}|[A-Z][A-Z0-9 ,.\'&-]{3,70}\s+\d{1,4})\s*$')


def capsline(s):
    letters = [c for c in s if c.isalpha()]
    return len(letters) >= 6 and not any(c.islower() for c in letters) and len(s) <= 100


def clean(t):
    """OCR'd GPO transcript text -> prose: drop page numbers and running heads at page breaks, rejoin hyphenated
    line ends, one space between lines. v2.3 (2026-12-07): all-capital lines anywhere in the turn (running heads
    without page numbers, editors' section headings such as "SITUATION IN CUBA" or "A SERIOUS THREAT") are dropped,
    unless most of the turn's lines are capitals (typed all-caps transcripts)."""
    if not t: return ''
    lines, after_ff = [], 0
    raw = [x.strip() for x in t.replace('\r', '').replace('\f', '\n').split('\n') if x.strip()]
    drop_caps = sum(capsline(x) for x in raw) < 0.5 * max(1, len(raw))
    for ln in t.replace('\r', '').split('\n'):
        if '\f' in ln:
            after_ff = 2; ln = ln.replace('\f', ' ')
        s = ln.strip()
        if not s: continue
        if PAGENUM.match(s): continue
        if len(s) <= 2: continue                       # OCR debris from maps/tables ("a", "'4", ")")
        if len(s) < 40 and sum(ch.isalpha() for ch in s) < 0.4 * len(s): continue
        if after_ff and RUNHEAD.match(s) and len(s) <= 80:
            after_ff -= 1; continue
        if drop_caps and capsline(s): continue
        after_ff = max(0, after_ff - 1)
        lines.append(s)
    out = ''
    for s in lines:
        if out.endswith('-') and len(out) > 1 and out[-2].isalpha() and s[:1].islower():
            out = out[:-1] + s
        else:
            out = (out + ' ' + s) if out else s
    out = CTRL.sub(' ', out)
    return re.sub(r'\s+', ' ', out).strip()


# A turn runs to the next speaker label, so the last turn of a sitting can swallow material printed after it
# (adjournment, written questions, appendices, prepared statements of witnesses). Cut there; cap at 50,000
# characters like CR_crises_wide.csv (its longest text is 49,986).
ENDMARK = re.compile(r"\[\s*Whereupon\b|\b(?:Questions?|Responses?|Answers?)\s+(?:Subsequently\s+)?(?:Submitted|Received|Provided)\b|\bAPPENDI(?:X|CES)\b")
MAXTEXT = 50000


def cut(text):
    why = []
    m = ENDMARK.search(text)
    if m and m.start() >= 1:
        text = text[:m.start()].rstrip(); why.append('end_marker')
    if len(text) > MAXTEXT:
        text = text[:MAXTEXT]; why.append('cap_50000')
    return text, '+'.join(why)


DOCTYPE = {'Hearings Published': 'Committee hearing remarks (transcript)',
           'Hearings Pre-Published': 'Committee hearing remarks (transcript)',
           'Hearings Unpublished': 'Committee hearing remarks (unpublished transcript)'}
EXEC_DOCTYPE = 'Committee executive session remarks (transcript)'
UNMATCHED_DROP = {'Mr', 'Mrs', 'Ms', 'Miss'}   # unmatched "Mr. X" labels are mostly witnesses/staff


def build_hearings(outdir, parts, rel=None, prefix='hearings_core_related', source='hearings_all'):
    """rel: hearing x crisis links (hearing_id, crisno, relevance, subtype, title); default hearing_relevance.csv core and
    related links. unpub_build.py passes the unpublished-transcript links with prefix 'unpub_hearings'."""
    L = Lookups()
    if rel is None:
        rel = pd.read_csv(PROJ / 'hearings_all/hearing_relevance.csv', dtype=str, keep_default_na=False)
        rel = rel[rel.relevance.isin(['core', 'related'])]
    exec_ids = set(pd.read_csv(PROJ / 'hearings_all/exec_sessions/exec_session_volumes.csv', dtype=str).hearing_id)
    if os.environ.get('EXEC_IDS_EXTRA'):   # step-2 war-year hearings (war_step2_text.py exec_ids_step2.csv)
        exec_ids |= set(pd.read_csv(os.environ['EXEC_IDS_EXTRA'], dtype=str).hearing_id)
    links = rel.groupby('hearing_id')
    log = dict(links=len(rel), hearings=rel.hearing_id.nunique(), crises=rel.crisno.nunique())
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    fmain = open(outdir / f'{prefix}_csumf.csv', 'w', newline='', encoding='utf-8')
    fout = open(outdir / f'{prefix}_csumf_outside_window.csv', 'w', newline='', encoding='utf-8')
    foff = open(outdir / f'{prefix}_csumf_offtopic.csv', 'w', newline='', encoding='utf-8')
    fside = gzip.open(outdir / f'{prefix}_sidecar.csv.gz', 'wt', newline='', encoding='utf-8')
    kw = dict(quoting=csv.QUOTE_ALL, doublequote=True, lineterminator='\n')
    wm, wo, wf = csv.writer(fmain, **kw), csv.writer(fout, **kw), csv.writer(foff, **kw)
    wm.writerow(COLS); wo.writerow(COLS); wf.writerow(COLS)
    SIDE = ['uid', 'speech_id', 'source', 'hearing_id', 'hearing_title', 'committee', 'subtype', 'relevance', 'published',
            'date_source', 'n_sittings', 'page', 'turn_index', 'char_offset', 'label', 'label_title', 'match_method',
            'match_note', 'inst_source', 'n_chars_raw', 'n_chars_text', 'text_cut', 'in_window', 'sitting_title', 'topic_context',
            'on_topic', 'prev_label', 'prev_text']
    ws = csv.DictWriter(fside, SIDE, **kw); ws.writeheader()
    reprints = set()
    c = dict(turns=0, drop_reprint=0, drop_unmatched_mr=0, drop_short=0, drop_delegate=0, drop_no_voteview=0, rows_main=0,
             rows_outside=0, rows_offtopic=0, matched_rows=0, unmatched_rows=0)
    for p in parts:
        for t in pd.read_csv(p, dtype=str, keep_default_na=False, chunksize=50000).__iter__():
            for r in t.itertuples(index=False):
                c['turns'] += 1
                if r.hearing_id not in links.groups: continue
                if r.session_date_source == 'header_reprint':   # reprinted old volumes: speakers matched to the wrong Congress
                    c['drop_reprint'] += 1; reprints.add(r.hearing_id); continue
                if r.icpsr == '' and r.label_title in UNMATCHED_DROP:
                    c['drop_unmatched_mr'] += 1; continue
                text, cutwhy = cut(clean(r.statement_full))
                if getattr(r, 'body_cut', ''): cutwhy = '+'.join(x for x in (r.body_cut, cutwhy) if x)
                tctx = dict(x.split(':', 1) for x in (getattr(r, 'topic_ctx', '') or '').split(';') if ':' in x)
                if len(text) < 100:
                    c['drop_short'] += 1; continue
                date = r.session_date
                if r.icpsr:
                    pers, inst_src = L.person(int(r.icpsr), date, r.chamber)
                    if pers is None:
                        c['drop_no_voteview'] += 1; continue
                    if pers.pop('_delegate'):
                        c['drop_delegate'] += 1; continue
                    sid, lm = f'icpsr:{r.icpsr}', r.lawmaker_matched
                else:
                    pers = dict(bioname='', icpsr='', state='', district='', party='', chamber={'Senate': 'S', 'House': 'H'}.get(r.chamber, ''),
                                fp_elite='', leadership='', **{k: '' for k in C4})
                    inst_src = ''; sid, lm = f'hearing_label:{r.label}', r.label
                speech_id = f'{r.hearing_id}_t{int(r.turn_index):04d}'
                g = links.get_group(r.hearing_id)
                exec_ = r.hearing_id in exec_ids
                prev = clean(r.prev_text)
                for lk in g.itertuples(index=False):
                    cf = L.crisis_fields(lk.crisno, date)
                    if cf is None: continue
                    row = {k: '' for k in COLS}
                    row.update(cf); row.update(pers)
                    row.update(uid=f'{lk.crisno}:{speech_id}', corpus='Hearings', crisis_id=lk.crisno, date=date,
                               speaker_id=sid, lawmaker=lm, text=text,
                               document_type=EXEC_DOCTYPE if exec_ else DOCTYPE.get(lk.subtype, 'Committee hearing remarks (transcript)'),
                               is_social='False', human_labeled='0')
                    inw = cf['crisis_status'] in ('pre_crisis', 'during_crisis')
                    tflag = tctx.get(lk.crisno, '')
                    on = tflag in ON_TOPIC or not tctx      # no topic flags (older parse): keep
                    (wm if inw and on else wo if not inw else wf).writerow([row[k] for k in COLS])
                    c['rows_main' if inw and on else 'rows_outside' if not inw else 'rows_offtopic'] += 1
                    c['matched_rows' if r.icpsr else 'unmatched_rows'] += 1
                    ws.writerow(dict(uid=row['uid'], speech_id=speech_id, source=source, hearing_id=r.hearing_id,
                                     hearing_title=lk.title, committee=r.committee, subtype=lk.subtype, relevance=lk.relevance,
                                     published=r.published, date_source=r.session_date_source, n_sittings=r.n_sessions,
                                     page=r.page, turn_index=r.turn_index, char_offset=r.char_offset, label=r.label,
                                     label_title=r.label_title, match_method=r.match_method, match_note=r.match_note,
                                     inst_source=inst_src, n_chars_raw=r.n_chars, n_chars_text=len(text), text_cut=cutwhy, in_window=int(inw),
                                     sitting_title=getattr(r, 'sitting_title', ''), topic_context=tflag, on_topic=int(on),
                                     prev_label=r.prev_label, prev_text=prev))
            print(p, c, flush=True)
    for f in (fmain, fout, foff, fside): f.close()
    log.update(c); log['reprint_hearings_dropped'] = sorted(reprints)
    json.dump(log, open(outdir / f"{'hearings' if prefix == 'hearings_core_related' else prefix}_build_log.json", 'w'), indent=1)
    print(json.dumps(log, indent=1))


if __name__ == '__main__':
    if sys.argv[1] == 'hearings':
        build_hearings(sys.argv[2], sys.argv[3:])
