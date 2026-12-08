"""Blind human-coding sheet (gold set) for the all-sources pilots (Dec 8).

Draws ~200 units from the re-built CMC and Vietnam pilot corpora (corpus v2.3, the texts the re-code will label),
stratified by medium, and writes
  gold_set_to_code.xlsx  what the coder sees: crisis, dates, document type, target lawmaker (third person only),
                         hearing/meeting title, previous turn, the text exactly as cut for the models; a dropdown for
                         the label (support / oppose / mixed / irrelevant), confidence 1-5, notes. Speaker names,
                         parties and every model label are withheld, as in the model runs.
  gold_set_key.csv       item -> speech_id, pilot, medium, stratum and the first-run model labels (do not open
                         before coding).
Within each medium, ~60% of items come from units where at least one model called the statement relevant in the
first run (matched by speech_id + text, else by text), the rest at random from the other units, so the set can
measure both precision and recall. Seeded (SEED=8).

  python3 gold_set_build.py OUTDIR CMC_V2_KIT VN_V2_KIT CMC_V1_DIR CMC_V1_RESULTS VN_V1_DIR VN_V1_RESULTS
"""
import csv, json, os, random, re, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
csv.field_size_limit(1 << 30)
import statements_pilot_prompts as SP

SEED = 8
FAM = {'first': 'first', 'third': 'third', 'pres': 'pres', 'bill': 'bill', 'letter': 'letter'}
TAGS = {'cmc': {'first': 'cmf', 'third': 'cmt', 'pres': 'cmp', 'bill': 'cmb'},
        'vn': {'first': 'vnf', 'third': 'vnt', 'pres': 'vnp', 'bill': 'vnb', 'letter': 'vnl'}}
# items per (pilot, medium)
ALLOC = {('cmc', 'Hearings'): 25, ('vn', 'Hearings'): 35,
         ('cmc', 'Executive sessions'): 20, ('vn', 'Executive sessions'): 30,
         ('cmc', 'White House tapes'): 15,
         ('cmc', 'CQ Almanac'): 10, ('vn', 'CQ Almanac'): 15,
         ('cmc', 'FRUS (third person)'): 10, ('vn', 'FRUS (third person)'): 15,
         ('vn', 'FRUS letters by lawmakers'): 5,
         ('cmc', 'Presidential statements'): 5, ('vn', 'Presidential statements'): 5,
         ('cmc', 'Bills'): 4, ('vn', 'Bills'): 6}
REL_SHARE = 0.6


def medium(fam, r):
    dt = r.get('document_type', '')
    if fam == 'first':
        if 'executive session' in dt: return 'Executive sessions'
        if 'White House' in dt: return 'White House tapes'
        return 'Hearings'
    if fam == 'third': return 'CQ Almanac' if dt.startswith('CQ') else 'FRUS (third person)'
    return {'pres': 'Presidential statements', 'bill': 'Bills', 'letter': 'FRUS letters by lawmakers'}[fam]


def tkey(s):
    return re.sub(r'[^a-z]', '', (s or '').lower())[:200]


def v1_labels(v1dir, resdir, pilot):
    by_id, by_text = {}, {}
    for fam, tag in TAGS[pilot].items():
        p = os.path.join(v1dir, f'{pilot}_corpus_{fam}.csv')
        if not os.path.exists(p): continue
        text = {r['speech_id']: r['text'] for r in csv.DictReader(open(p, newline=''))}
        lab = collections.defaultdict(dict)
        for prov in ('luna', 'gemini', 'grok'):
            f = os.path.join(resdir, f'{tag}_{prov}_tri.jsonl')
            if not os.path.exists(f): continue
            for line in open(f):
                try: j = json.loads(line)
                except ValueError: continue
                c = (j.get('classification') or '').lower()
                lab[str(j['speech_id'])][prov] = 'mixed' if c == 'equivocal' else c
        for sid, d in lab.items():
            by_id[(fam, sid)] = (tkey(text.get(sid)), d)
            by_text[(fam, tkey(text.get(sid)))] = d
    return by_id, by_text


def main(out, cmc_kit, vn_kit, cmc_v1, cmc_res, vn_v1, vn_res):
    rng = random.Random(SEED)
    pools = collections.defaultdict(list)
    for pilot, kit, v1, res in (('cmc', cmc_kit, cmc_v1, cmc_res), ('vn', vn_kit, vn_v1, vn_res)):
        by_id, by_text = v1_labels(v1, res, pilot)
        for fam in FAM:
            p = os.path.join(kit, f'{pilot}_corpus_{fam}.csv')
            if not os.path.exists(p): continue
            for r in csv.DictReader(open(p, newline='')):
                k = tkey(r['text']); d = None
                if (fam, r['speech_id']) in by_id and by_id[(fam, r['speech_id'])][0] == k: d = by_id[(fam, r['speech_id'])][1]
                elif (fam, k) in by_text: d = by_text[(fam, k)]
                anyrel = bool(d) and any(v not in ('irrelevant', '') for v in d.values())
                pools[(pilot, medium(fam, r))].append(dict(fam=fam, row=r, v1=d or {}, anyrel=anyrel))
    items = []
    for cell, n in ALLOC.items():
        pool = pools.get(cell, [])
        rel = [u for u in pool if u['anyrel']]; rest = [u for u in pool if not u['anyrel']]
        rng.shuffle(rel); rng.shuffle(rest)
        k = min(len(rel), round(n * REL_SHARE)); pick = rel[:k] + rest[:n - k]
        if len(pick) < n: pick += rel[k:k + n - len(pick)]
        for u in pick: u['stratum'] = 'v1_any_relevant' if u['anyrel'] else 'v1_none_or_unmatched'
        items += [(cell, u) for u in pick]
        print(cell, 'pool', len(pool), 'relevant', len(rel), 'picked', len(pick), flush=True)
    rng.shuffle(items)
    os.makedirs(out, exist_ok=True)
    write_xlsx(os.path.join(out, 'gold_set_to_code.xlsx'), items)
    with open(os.path.join(out, 'gold_set_key.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['item', 'pilot', 'medium', 'family', 'speech_id', 'crisis_id', 'source', 'lawmaker', 'party',
                    'stratum', 'v1_luna', 'v1_gemini', 'v1_grok'])
        for i, (cell, u) in enumerate(items, 1):
            r = u['row']
            w.writerow([f'G{i:03d}', cell[0], cell[1], u['fam'], r['speech_id'], r['crisis_id'], r.get('source', ''),
                        r.get('lawmaker', ''), r.get('party', ''), u['stratum'],
                        u['v1'].get('luna', ''), u['v1'].get('gemini', ''), u['v1'].get('grok', '')])
    print(len(items), 'items ->', out, flush=True)


def write_xlsx(path, items):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = Workbook()
    ins = wb.active; ins.title = 'Instructions'
    lines = [
        'Blind gold set for the all-sources pilots (Cuban Missile Crisis 1962; Vietnam 1964-65)',
        '',
        'For each row on the "Code these" sheet, read the statement and pick ONE label in column L:',
        '  support    = leans toward supporting U.S. military force in THIS crisis',
        '  oppose     = leans toward opposing U.S. military force in THIS crisis',
        '  mixed      = genuinely both (e.g. backs one instrument, rejects another; supports only on conditions)',
        '  irrelevant = takes no position on U.S. military force in this crisis',
        'Then give a confidence from 1 (borderline) to 5 (clear-cut) in column M, and any notes in column N.',
        '',
        'Whose position to code depends on the document type:',
        '  - transcript remarks (hearing, executive session, White House meeting): the lawmaker speaking. The previous turn is context only.',
        '  - CQ Almanac / FRUS third-person records: the TARGET LAWMAKER named in column F, as the passage reports it.',
        '  - letters by a lawmaker: the writer. Bills: the measure itself (it is attached to the sponsor and cosponsors).',
        '  - Presidential statements: the President.',
        'Rules the models were given (full text on the "Codebook" sheet):',
        '  - a question to a witness is a position only if the question itself argues for or against force;',
        '  - votes or statements on general military aid or defense budgets count only if the text ties them to this crisis;',
        '  - demands for authorization or War Powers procedure alone are not opposition;',
        '  - a position on a different conflict is not a position on this crisis.',
        '',
        'Speaker names, parties and all model labels are withheld on purpose. Texts are cut where the models\' input was cut.',
        'Please do not open gold_set_key.csv until you have finished coding.',
    ]
    for ln in lines: ins.append([ln])
    ins.column_dimensions['A'].width = 140
    ins['A1'].font = Font(bold=True, size=13)
    ws = wb.create_sheet('Code these')
    hdr = ['item', 'crisis', 'crisis span', 'document date', 'document type', 'target lawmaker (third person only)',
           'hearing or meeting', 'previous turn (context only)', 'statement text', 'chars shown', 'family',
           'YOUR LABEL', 'confidence 1-5', 'notes']
    ws.append(hdr)
    for c in ws[1]:
        c.font = Font(bold=True); c.fill = PatternFill('solid', fgColor='DDDDDD')
    for i, (cell, u) in enumerate(items, 1):
        r, fam = u['row'], u['fam']
        ctx = SP._s(r.get('prev_context'))
        ctx = ('...' + ctx[-SP.CTXCHARS:]) if ctx and fam in ('first', 'first_v2') else ''
        txt = SP._s(r['text'])[:SP.MAXCHARS[fam]]
        ws.append([f'G{i:03d}', r['crisis_name'], f"{r['start_date']} to {r['end_date']}", r['date'],
                   SP._s(r.get('document_type')), SP._s(r.get('target')) if fam == 'third' else '',
                   SP._s(r.get('doc_title'))[:300] if fam == 'first' else '', ctx, txt, len(txt), fam, '', '', ''])
    widths = [7, 22, 22, 12, 30, 22, 30, 40, 100, 8, 8, 14, 10, 30]
    for j, wdt in enumerate(widths):
        ws.column_dimensions[chr(65 + j)].width = wdt
    for row in ws.iter_rows(min_row=2):
        for c in row: c.alignment = Alignment(wrap_text=True, vertical='top')
    for c in ws['L'][1:]: c.fill = PatternFill('solid', fgColor='FFF2CC')
    n = len(items) + 1
    dv = DataValidation(type='list', formula1='"support,oppose,mixed,irrelevant"', allow_blank=True)
    dv2 = DataValidation(type='whole', operator='between', formula1='1', formula2='5', allow_blank=True)
    ws.add_data_validation(dv); ws.add_data_validation(dv2)
    dv.add(f'L2:L{n}'); dv2.add(f'M2:M{n}')
    ws.freeze_panes = 'B2'
    cb = wb.create_sheet('Codebook')
    cb.column_dimensions['A'].width = 160
    for fam in ('first', 'third', 'letter', 'pres', 'bill'):
        cb.append([f'===== {fam} family: system prompt given to the three models ====='])
        cb[cb.max_row][0].font = Font(bold=True)
        for ln in SP.SYS[fam][0].split('\n'): cb.append([ln])
        cb.append([''])
    for row in cb.iter_rows():
        for c in row: c.alignment = Alignment(wrap_text=True, vertical='top')
    wb.save(path)


if __name__ == '__main__':
    main(*sys.argv[1:8])
