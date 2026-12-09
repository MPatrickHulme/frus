"""Run the CSUMF three-model batch machinery (06_code/war_batch.py) on the CMC all-sources pilot corpora, one corpus
(and output tag) per prompt family, without editing war_batch.py.

Tripartite only from the Dec 8 runs on (the 8-item instrument is kept only for the first CMC/Vietnam runs).
Keep the Mac awake for the whole run: prefix every command with `caffeinate -i` (macOS), e.g.
  cd ~/css-relabel && caffeinate -i env CSUMF_CODE=~/css-relabel PILOT_DIR=~/css-relabel/dbp_pilot \
      .venv/bin/python dbp_pilot/statements_pilot_batch.py submit

Run from the directory used for the summer runs (it holds .env with the three API keys, data/ and out/), with this
file, statements_pilot_prompts.py and the cmc_corpus_*.csv files in one folder (PILOT_DIR, default = this file's
folder), and 06_code (war_batch.py, quorum_tri_pilot.py, quorum_8item.py, src/) on CSUMF_CODE:

  python3 cmc_pilot/statements_pilot_batch.py submit            # every run x luna/gemini/grok x its schemes
  python3 cmc_pilot/statements_pilot_batch.py status
  python3 cmc_pilot/statements_pilot_batch.py retrieve          # safe to repeat; appends only new results
  (add run names after the command to limit it, e.g. ... submit cmc_bill)

Outputs: out/<tag>_<provider>_<scheme>.jsonl keyed by speech_id; tags below. Re-running submit skips chunks already
submitted (war_batch manifests in data/).
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.environ.get('CSUMF_CODE', os.path.expanduser('~/Documents/CSUMF_WARS_RELEASE/06_code'))
for p in (HERE, CODE):
    if p not in sys.path: sys.path.insert(0, p)
import war_batch as wb
from statements_pilot_prompts import config

PILOT = os.environ.get('PILOT_DIR', HERE)
RUNS = {  # run name: (prompt family, output tag, corpus file, schemes)
    'cmc_first':    ('first',    'cmf',  'cmc_corpus_first.csv', ('tri', '8item')),
    'cmc_first_v2': ('first_v2', 'cmf2', 'cmc_corpus_first.csv', ('tri',)),
    'cmc_third':    ('third',    'cmt',  'cmc_corpus_third.csv', ('tri', '8item')),
    'cmc_pres':     ('pres',     'cmp',  'cmc_corpus_pres.csv',  ('tri', '8item')),
    'cmc_bill':     ('bill',     'cmb',  'cmc_corpus_bill.csv',  ('tri', '8item')),
    'cmc_report':   ('report',   'cmr',  'cmc_corpus_report.csv', ('tri', '8item')),
    # Vietnam 1964-65 pilot (crises 210 Tonkin, 213 Pleiku, 10121 escalation)
    'vn_first':     ('first',    'vnf',  'vn_corpus_first.csv',  ('tri', '8item')),
    'vn_first_v2':  ('first_v2', 'vnf2', 'vn_corpus_first.csv',  ('tri',)),
    'vn_third':     ('third',    'vnt',  'vn_corpus_third.csv',  ('tri', '8item')),
    'vn_pres':      ('pres',     'vnp',  'vn_corpus_pres.csv',   ('tri', '8item')),
    'vn_bill':      ('bill',     'vnb',  'vn_corpus_bill.csv',   ('tri', '8item')),
    'vn_report':    ('report',   'vnr',  'vn_corpus_report.csv', ('tri', '8item')),
    'vn_letter':    ('letter',   'vnl',  'vn_corpus_letter.csv', ('tri', '8item')),
    # From here on: tripartite only (Michael, Dec 8: drop the 8-item instrument).
    # Re-code after the Dec 7 fixes (corpus v2.3 + prompt v2; run from cmc_pilot_v2 / vn_pilot_v2 folders with
    # PROMPT_V=2, the default). Bills are unchanged and keep their first-run labels.
    'cmc2_first':    ('first',    'c2f',  'cmc_corpus_first.csv', ('tri',)),
    'cmc2_first_v2': ('first_v2', 'c2f2', 'cmc_corpus_first.csv', ('tri',)),
    'cmc2_third':    ('third',    'c2t',  'cmc_corpus_third.csv', ('tri',)),
    'cmc2_pres':     ('pres',     'c2p',  'cmc_corpus_pres.csv',  ('tri',)),
    'vn2_first':     ('first',    'v2f',  'vn_corpus_first.csv',  ('tri',)),
    'vn2_first_v2':  ('first_v2', 'v2f2', 'vn_corpus_first.csv',  ('tri',)),
    'vn2_third':     ('third',    'v2t',  'vn_corpus_third.csv',  ('tri',)),
    'vn2_pres':      ('pres',     'v2p',  'vn_corpus_pres.csv',   ('tri',)),
    'vn2_letter':    ('letter',   'v2l',  'vn_corpus_letter.csv', ('tri',)),
    # Lebanon 1983-84 pilot (crisis 10104), built on the v2.3 corpus with prompt v2; run from ~/css-relabel/leb_pilot
    'leb_first':     ('first',    'lbf',  'leb_corpus_first.csv',  ('tri',)),
    'leb_first_v2':  ('first_v2', 'lbf2', 'leb_corpus_first.csv',  ('tri',)),
    'leb_third':     ('third',    'lbt',  'leb_corpus_third.csv',  ('tri',)),
    'leb_pres':      ('pres',     'lbp',  'leb_corpus_pres.csv',   ('tri',)),
    'leb_bill':      ('bill',     'lbb',  'leb_corpus_bill.csv',   ('tri',)),
    'leb_report':    ('report',   'lbr',  'leb_corpus_report.csv', ('tri',)),
    # Gulf War 1990-91 pilot (crisis 393); run from ~/css-relabel/gulf_pilot. No FRUS, so no third-person FRUS rows.
    'gulf_first':    ('first',    'gff',  'gulf_corpus_first.csv',  ('tri',)),
    'gulf_first_v2': ('first_v2', 'gff2', 'gulf_corpus_first.csv',  ('tri',)),
    'gulf_third':    ('third',    'gft',  'gulf_corpus_third.csv',  ('tri',)),
    'gulf_pres':     ('pres',     'gfp',  'gulf_corpus_pres.csv',   ('tri',)),
    'gulf_bill':     ('bill',     'gfb',  'gulf_corpus_bill.csv',   ('tri',)),
    'gulf_report':   ('report',   'gfr',  'gulf_corpus_report.csv', ('tri',)),
    # Dien Bien Phu 1954 pilot (crisis 145); run from ~/css-relabel/dbp_pilot
    'dbp_first':     ('first',    'dbf',  'dbp_corpus_first.csv',  ('tri',)),
    'dbp_first_v2':  ('first_v2', 'dbf2', 'dbp_corpus_first.csv',  ('tri',)),
    'dbp_third':     ('third',    'dbt',  'dbp_corpus_third.csv',  ('tri',)),
    'dbp_letter':    ('letter',   'dbl',  'dbp_corpus_letter.csv', ('tri',)),
    'dbp_pres':      ('pres',     'dbpp', 'dbp_corpus_pres.csv',   ('tri',)),
    'dbp_bill':      ('bill',     'dbb',  'dbp_corpus_bill.csv',   ('tri',)),
    'dbp_report':    ('report',   'dbr',  'dbp_corpus_report.csv', ('tri',)),
    # Full run, every crisis (Michael, Dec 8 11:46 UTC: "two hundred ish. Let's run it once we fixed the bugs").
    # all_build.py corpora (hearing file v2.4, FRUS whole short documents / group statements, president party, bills
    # with text or a real summary, multi-signer views); prompt v3 (PROMPT_V=3, the default); run from ~/css-relabel/full_run
    'all_first':     ('first',    'af',   'all_corpus_first.csv',  ('tri',)),
    'all_third':     ('third',    'at',   'all_corpus_third.csv',  ('tri',)),
    'all_letter':    ('letter',   'al',   'all_corpus_letter.csv', ('tri',)),
    'all_pres':      ('pres',     'ap',   'all_corpus_pres.csv',   ('tri',)),
    'all_bill':      ('bill',     'ab',   'all_corpus_bill.csv',   ('tri',)),
    'all_report':    ('report',   'ar',   'all_corpus_report.csv', ('tri',)),
    # Dec 8 add-on: CQ Almanac 2000-2010 articles the full run missed (cq_year bug; 18 crises, 18 units)
    'all_third_cq2000': ('third', 'ax',   'all_corpus_third_cq2000.csv', ('tri',)),
    # Dec 8 (Michael: "lets also get PRIVATe. SO use FRUS"): the President's private record from FRUS, every crisis
    # (frus_president.py); three-way + 8-point; the war counterpart is statements_war_batch war_<war>_pres_private
    'frus_pres_crises': ('pres_private', 'fq', 'frus_pres_corpus_crises.csv', ('tri', '8item')),
    # Dec 9 (Michael typed "OK code unidentified hearing turns $15"): hearing turns whose speaker the parser could not
    # tie to one lawmaker (unid_build.py); same 'first' prompts as all_first; three-way + 8-point
    'unid_first':  ('first',    'uf',   'unid_corpus_first.csv', ('tri', '8item')),
    # Dec 9 new sources (newsrc_kit.py; submit only after Michael's typed OK with an amount): Congress Press releases
    # Quorum lacks (family 'quorum' = CSUMF's released Quorum instrument, unmodified) and MediaSum broadcast interview
    # remarks (family 'interview'); three-way + 8-point
    'newsrc_quorum':    ('quorum',    'npq', 'newsrc_corpus_quorum.csv',    ('tri', '8item')),
    'newsrc_interview': ('interview', 'nmi', 'newsrc_corpus_interview.csv', ('tri', '8item')),
}
_orig = wb.war_config


def _cfg(w):
    if w in RUNS:
        fam, tag, f, _ = RUNS[w]
        return config(fam, tag, os.path.join(PILOT, f))
    return _orig(w)


wb.war_config = _cfg
PROVS = ('luna', 'gemini', 'grok')

if __name__ == '__main__':
    cmd = sys.argv[1]
    for w in (sys.argv[2:] or list(RUNS)):
        fam, tag, f, schemes = RUNS[w]
        if not os.path.exists(os.path.join(PILOT, f)):
            print(f'{w}: no corpus file {f}, skipped', flush=True); continue
        if cmd == 'status':
            print(f'== {w} ({tag})', flush=True); wb.status(w); continue
        for p in PROVS:
            for s in schemes:
                print(f'== {cmd} {w} ({tag}) {p} {s}', flush=True)
                try:
                    if cmd == 'submit': wb.submit(w, p, s)
                    elif cmd == 'retrieve': wb.retrieve(w, p, s)
                except Exception as e:
                    print(f'ERROR {w} {p} {s}: {str(e)[:300]}', flush=True)
