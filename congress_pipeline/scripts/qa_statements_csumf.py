"""QA for the CSUMF-layout statement files (2026-12-07).
Usage: python3 qa_statements_csumf.py MASTERS_PROFILE.json MAIN.csv [OUTSIDE.csv] > qa.txt
Checks: header identical to CR_/Quorum_crises_wide.csv; uid unique; every enumerated column uses only values the
masters use (new corpus/document_type values reported); window rules; text non-empty, >=100 chars, no control chars;
label columns empty; numbers formatted like the masters (no '.0')."""
import csv, json, re, sys, collections
csv.field_size_limit(10 ** 9)
prof = json.load(open(sys.argv[1]))
H = prof['CR_crises_wide.csv']['header']
ENUM = ['era', 'period', 'crisis_status', 'combat_status', 'party', 'chamber', 'fp_elite',
        'cmte_foreign_affairs_relations', 'cmte_armed_services', 'cmte_appropriations', 'cmte_intelligence',
        'leadership', 'is_social', 'continuing_war', 'human_labeled']
allowed = {k: set() for k in ENUM}
for f in prof.values():
    for k in ENUM: allowed[k] |= {v for v, _ in f['vals'][k]}
LABELS = [c for c in H if c.startswith(('ensemble_', 'grok_', 'luna_', 'gemini_', 'human_')) and c != 'human_labeled'] + \
         ['OpenAI_Model', 'OpenAI_run_date', 'xAI_Model', 'xAI_run_date', 'Google_Model', 'Google_run_date']
CTRL = re.compile(r'[\x00-\x08\x0b-\x1f\x7f]')
for path in sys.argv[2:]:
    print('=' * 20, path)
    with open(path, newline='', encoding='utf-8') as fh:
        r = csv.reader(fh); h = next(r)
        print('header identical to masters:', h == H, len(h))
        uids = set(); dup = 0; n = 0; bad = collections.Counter(); newvals = collections.defaultdict(collections.Counter)
        cnt = collections.defaultdict(collections.Counter); tl = []
        for row in r:
            n += 1
            if len(row) != 102: bad['row_len'] += 1; continue
            d = dict(zip(h, row))
            if d['uid'] in uids: dup += 1
            uids.add(d['uid'])
            if not d['uid'].startswith(d['crisis_id'] + ':'): bad['uid_prefix'] += 1
            for k in ENUM:
                if d[k] not in allowed[k]: newvals[k][d[k]] += 1
            for k in ('corpus', 'document_type', 'crisis_status', 'chamber', 'party'): cnt[k][d[k]] += 1
            t = d['text']; tl.append(len(t))
            if len(t) < 100: bad['text_lt_100'] += 1
            if CTRL.search(t): bad['text_ctrl'] += 1
            if any(d[c] for c in LABELS): bad['label_filled'] += 1
            for c in ('icpsr', 'district', 'us_escalation', 'crisis_id'):
                if d[c].endswith('.0'): bad[f'{c}_float'] += 1
            if d['icpsr'] and not d['speaker_id'] == 'icpsr:' + d['icpsr']: bad['speaker_id'] += 1
            s, e, x = d['start_date'], d['end_date'], d['date']
            exp = 'during_crisis' if s <= x <= e else None
            if d['crisis_status'] == 'during_crisis' and not exp: bad['window_during'] += 1
            fi = d['us_force_init']
            if d['combat_status'] != ('post_combat' if fi and x >= fi else 'pre_combat'): bad['combat_rule'] += 1
            if d['icpsr'] and d['district'] == '': bad['district_missing'] += 1
            if d['chamber'] == 'S' and d['district'] not in ('0', ''): bad['senate_district'] += 1
        tl.sort()
        print('rows', n, 'unique uid', len(uids), 'dup uid', dup)
        print('problems:', dict(bad) or 'none')
        print('values not seen in the masters:', {k: dict(v.most_common(6)) for k, v in newvals.items()} or 'none')
        for k, v in cnt.items(): print(k, dict(v.most_common(8)))
        if tl: print('text chars: median', tl[len(tl) // 2], 'p90', tl[int(len(tl) * .9)], 'max', tl[-1], 'over 6000:', sum(x > 6000 for x in tl))
