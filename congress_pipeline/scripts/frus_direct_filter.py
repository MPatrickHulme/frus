"""Keep only FRUS units that carry the lawmaker's OWN words (2026-12-08).

Why: in third-person FRUS records the models often credit a lawmaker who is only mentioned with what the President,
Kissinger or a cable says (Vietnam check of 40 units: ~20% wrong or missed, errors leaning toward support).
Rule, per unit:
  letter   unit is a letter or memorandum written by a lawmaker (document_type 'written by a lawmaker')
  title    the FRUS document title names the target lawmaker as its author ('Letter From Senator Mansfield ...')
  turn     a transcript/minutes turn by the target ('Mansfield:', 'Senator Mansfield:', 'Rep. Ford:')
  speech   the target is the subject of a speech verb in the same clause ('Senator Russell said ...',
           'Fulbright replied that ...'); characterisations by others ('Mansfield strongly opposes ...',
           'the President thought Stennis ...') do not count
Letters sent TO a lawmaker are dropped.
Usage: python3 frus_direct_filter.py OUT.csv CORPUS.csv [CORPUS.csv ...]   (war/crisis third + letter corpora)
Writes OUT.csv: speech_id, target, date, rule ('' = not kept), keep (0/1). Only FRUS rows (source == 'frus').
"""
import re, sys
import pandas as pd

VERBS = (r'said|says|stated|states|replied|replies|asked|asks|remarked|commented|observed|noted|argued|told|tells|'
         r'urged|warned|added|responded|suggested|declared|indicated|emphasized|emphasised|expressed|agreed|'
         r'recommended|insisted|explained|pointed out|reported|answered|interjected|commented|wrote|writes|'
         r'proposed|stressed|asserted|maintained|contended|announced|predicted|questioned|queried|inquired|raised|'
         r'protested|complained|criticized|criticised|advised|informed|cautioned|conceded|acknowledged|'
         r'promised|pledged|called|telephoned|phoned|wrote|opened the questioning|took the position|made the point')
TITLE_AUTH = re.compile(r'\b(?:Letter|Memorandum|Telegram|Message|Note|Report|Paper|Statement)\s+(?:From|by)\s+([^,;]+?)'
                        r'(?:\s+to\s+|\s*$)', re.I)


def surname(target):
    # 'Sen. Michael Mansfield' -> 'Mansfield'; 'Rep. Gerald Ford Jr.' -> 'Ford'
    t = re.sub(r'\b(?:Jr|Sr|II|III|IV)\.?$', '', target.strip()).strip(' ,')
    return t.split()[-1] if t else ''


def rule(r):
    if 'written by a lawmaker' in r.document_type: return 'letter'
    if 'sent to a lawmaker' in r.document_type: return ''
    s = surname(r.target)
    if not s: return ''
    S = re.escape(s)
    m = TITLE_AUTH.search(r.doc_title or '')
    if m and re.search(rf'\b{S}\b', m.group(1)): return 'title'
    if re.search(rf'(?:^|[\n.;"”\]]\s*|\s{{2,}})(?:(?:Senator|Sen\.|Representative|Rep\.|Congressman|Mr\.|Mrs\.|Ms\.)\s+)?'
                 rf'(?:[A-Z][a-z]+\s+)?{S}\s*:', r.text):
        return 'turn'
    if re.search(rf'\b{S}\b(?:[^()]{{0,30}}\))?(?:\s*\([^)]{{0,30}}\))?(?:\s*,[^,.;]{{0,40}},)?\s+(?:had\s+|has\s+|then\s+|also\s+|later\s+|'
                 rf'again\s+|strongly\s+|firmly\s+|privately\s+|publicly\s+|flatly\s+){{0,2}}(?:{VERBS})\b', r.text):
        return 'speech'
    return ''


def main(out, *files):
    D = pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False) for f in files], ignore_index=True)
    D = D[D.source == 'frus'].drop_duplicates('speech_id')
    D['rule'] = [rule(r) for r in D.itertuples(index=False)]
    D['keep'] = (D.rule != '').astype(int)
    D[['speech_id', 'target', 'date', 'rule', 'keep']].to_csv(out, index=False)
    print(len(D), 'FRUS units;', D.keep.sum(), 'kept'); print(D.rule.replace('', '(dropped)').value_counts().to_string())


if __name__ == '__main__':
    main(*sys.argv[1:])
