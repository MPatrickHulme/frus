"""Write the exact prompts of every coding run to text files, for the replication package (Dec 8 2026).

For each prompt version (PROMPT_V 1, 2, 3) and family, and for each war x family, writes
  OUT/v<k>/<family>_system.txt            the system prompt sent to all three models (tripartite)
  OUT/v<k>/<family>_user_example.txt      the user message for one real corpus row (shows the layout)
  OUT/war/<war>_<family>_system.txt, ..._user_example.txt
  OUT/response_format.json                the JSON schema (Luna response_format; Gemini/Grok JSON mode)
  8-item scheme (v3 crisis families and every war x family, added Dec 8 for the 8-item runs): the same files with
  an _8item suffix, and OUT/response_format_8item.json
  OUT/prompts_sha256.csv
Runs: PROMPT_V=1 Dec 7 CMC/Vietnam runs; 2 Dec 7 evening re-codes and the five Dec 8 pilots; 3 the full run and the war
run. CSUMF_CODE must point at CSUMF_WARS_RELEASE/06_code (quorum_tri_pilot, quorum_8item, *_war_prompt modules).

usage: CSUMF_CODE=.../06_code python3 render_prompts.py OUT EXAMPLE_CORPUS_DIR WAR_CORPUS_DIR
"""
import csv, hashlib, importlib, json, os, subprocess, sys
from pathlib import Path

csv.field_size_limit(10 ** 9)
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
EX = Path(sys.argv[2]); WEX = Path(sys.argv[3])
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, os.environ['CSUMF_CODE'])


def first_row(path):
    with open(path, newline='') as fh:
        return next(csv.DictReader(fh))


if len(sys.argv) > 4 and sys.argv[4] == 'one':     # child process: one prompt version
    v = os.environ['PROMPT_V']
    import statements_pilot_prompts as SP
    d = OUT / f'v{v}'; d.mkdir(exist_ok=True)
    fams = {'first': 'all_corpus_first.csv', 'first_v2': 'all_corpus_first.csv', 'third': 'all_corpus_third.csv',
            'pres': 'all_corpus_pres.csv', 'bill': 'all_corpus_bill.csv', 'report': 'all_corpus_report.csv',
            'letter': 'all_corpus_letter.csv'}
    for fam, corpus in fams.items():
        if fam not in SP.SYS:
            continue
        cfgs = SP.config(fam, fam, corpus)
        for sch, sfx in (('tri', ''), ('8item', '_8item')):
            if sch == '8item' and v != '3':
                continue
            cfg = cfgs[sch]
            (d / f'{fam}{sfx}_system.txt').write_text(cfg['system'])
            if (EX / corpus).exists():
                (d / f'{fam}{sfx}_user_example.txt').write_text(cfg['up'](first_row(EX / corpus)))
    (OUT / 'response_format.json').write_text(json.dumps(SP.RF, indent=1))
    (OUT / 'response_format_8item.json').write_text(json.dumps(SP.RF8, indent=1))
    if v == '3':
        import statements_war_prompts as WP
        w = OUT / 'war'; w.mkdir(exist_ok=True)
        for war in WP.MOD:
            for fam in ('first', 'third', 'pres', 'bill', 'report', 'letter'):
                for sch, sfx in (('tri', ''), ('8item', '_8item')):
                    cfg = WP.config(war, fam, fam, '')[sch]
                    (w / f'{war}_{fam}{sfx}_system.txt').write_text(cfg['system'])
                    c = WEX / f'war_corpus_{war}_{fam}.csv'
                    if c.exists():
                        (w / f'{war}_{fam}{sfx}_user_example.txt').write_text(cfg['up'](first_row(c)))
    sys.exit(0)

for v in ('1', '2', '3'):
    subprocess.run([sys.executable, __file__, *sys.argv[1:4], 'one'], check=True, env=dict(os.environ, PROMPT_V=v))
with open(OUT / 'prompts_sha256.csv', 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['file', 'chars', 'sha256'])
    for p in sorted(OUT.rglob('*.txt')) + sorted(OUT.glob('response_format*.json')):
        b = p.read_bytes(); w.writerow([str(p.relative_to(OUT)), len(b.decode()), hashlib.sha256(b).hexdigest()])
print('done', sum(1 for _ in OUT.rglob('*.txt')))
