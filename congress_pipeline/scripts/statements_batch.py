"""Run the CSUMF three-model batch machinery (06_code/war_batch.py) on a CSUMF-layout statement pilot corpus.

Registers one extra corpus, "hearings_pilot", without editing war_batch.py, then hands over to its submit /
retrieve / status commands. Run from the directory you used for the summer runs (it needs .env with the three API
keys, data/ and out/), with 06_code on the path:

  python3 statements_batch.py PILOT_CORPUS.csv submit   hearings_pilot luna   tri
  python3 statements_batch.py PILOT_CORPUS.csv submit   hearings_pilot gemini tri
  python3 statements_batch.py PILOT_CORPUS.csv submit   hearings_pilot grok   tri
  (same with 8item), then:  ... status hearings_pilot  /  ... retrieve hearings_pilot luna tri  etc.

Outputs: out/hp_<provider>_<scheme>.jsonl keyed by speech_id (= the dataset's uid).
The pilot corpus carries the columns war_batch.meta() reads (speech_id, date, chamber, lastname, firstname, party,
state, speakerid) plus crisis_name, start_date, end_date, document_type, text, prev_context.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.environ.get('CSUMF_CODE', os.path.expanduser('~/Documents/CSUMF_WARS_RELEASE/06_code'))
for p in (HERE, CODE):
    if p not in sys.path: sys.path.insert(0, p)
corpus = os.path.abspath(sys.argv.pop(1))
import war_batch as wb
from hearings_quorum_prompt import SYSTEM_HQ, SYSTEM_HQ8, RF, RF8, user_prompt_hq, user_prompt_hq8

CFG = dict(tag='hp', corpus=corpus,
           tri=dict(system=SYSTEM_HQ, rf=RF, up=user_prompt_hq, maxtok=220),
           **{'8item': dict(system=SYSTEM_HQ8, rf=RF8, up=user_prompt_hq8, maxtok=400)})
_orig = wb.war_config
wb.war_config = lambda w: CFG if w == 'hearings_pilot' else _orig(w)

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'status': wb.status(sys.argv[2])
    elif cmd == 'submit': wb.submit(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == 'retrieve': wb.retrieve(sys.argv[2], sys.argv[3], sys.argv[4])
