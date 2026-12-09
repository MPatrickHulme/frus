"""Three-model batch run (06_code/war_batch.py: Luna, Gemini, Grok; tripartite) on the new-media WAR files built by
war_build.py (2026-12-08), with CSUMF's war instruments adapted per source family (statements_war_prompts.py).
Same machinery and outputs as statements_pilot_batch.py; one run per war x family:

  run name  war_<war>_<family>    corpus war_corpus_<war>_<family>.csv    tag x<W><F>
  step 2    warh_<war>_first      corpus warh_corpus_<war>_first.csv      tag y<W>f   (new war-year hearings)
  unid      warn_<war>_first      corpus warn_corpus_<war>_first.csv      tag z<W>f   (unidentified speakers, Dec 9)
  newsrc    newsrcw_<war>_<fam>   corpus newsrcw_corpus_<war>_<fam>.csv   tag q<W>p (Congress Press) / q<W>m (MediaSum)
  W: 1 WWI, 2 WWII, k Korea, v Vietnam, g Gulf, a Afghanistan, i Iraq;  F: f first, t third, p pres, b bill, r report, l letter,
  q pres_private (the President's private FRUS record; corpus war_corpus_<war>_pres_private.csv)

Run from the summer-run folder (~/css-relabel: .env with the three keys, war_batch.py, data/, out/), with this file,
statements_war_prompts.py, statements_pilot_prompts.py and the corpora in PILOT_DIR, 06_code on CSUMF_CODE (for the
<war>_war_prompt.py instruments). Keep the Mac awake (caffeinate -i).
  python3 statements_war_batch.py submit|status|retrieve [run names]     (SCHEMES=tri default; SCHEMES=8item for the 8-item pass)
Tiebreak: statements_tiebreak.py with TB_BATCH=statements_war_batch uses RUNS and config_for() from here.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.environ.get('CSUMF_CODE', os.path.expanduser('~/Documents/CSUMF_WARS_RELEASE/06_code'))
for p in (HERE, CODE):
    if p not in sys.path: sys.path.insert(0, p)
import war_batch as wb
import statements_war_prompts as WP

PILOT = os.environ.get('PILOT_DIR', HERE)
WL = {'wwi': '1', 'wwii': '2', 'korea': 'k', 'vietnam': 'v', 'gulf': 'g', 'afghanistan': 'a', 'iraq': 'i'}
FL = {'first': 'f', 'third': 't', 'pres': 'p', 'bill': 'b', 'report': 'r', 'letter': 'l',
      'pres_private': 'q'}   # q: the President's private FRUS record (frus_president.py, Dec 8; WWI, WWII, Korea, Vietnam only)
SCHEMES = tuple(os.environ.get('SCHEMES', 'tri').split(','))   # SCHEMES=8item for the 8-item pass (Dec 8)
RUNS = {f'war_{w}_{f}': (f'{w}:{f}', f'x{wl}{fl}', f'war_corpus_{w}_{f}.csv', SCHEMES)
        for w, wl in WL.items() for f, fl in FL.items()}
# Step 2 (new war-year hearing searches, Dec 8): first-person hearing statements only, own corpora and tags y<W>f
RUNS.update({f'warh_{w}_first': (f'{w}:first', f'y{wl}f', f'warh_corpus_{w}_first.csv', SCHEMES) for w, wl in WL.items()})
# Dec 9 (Michael typed "OK code unidentified hearing turns $15"): war-file hearing turns whose speaker the parser could
# not tie to one lawmaker (unid_build.py); same '<war>:first' prompts; own corpora and tags z<W>f
RUNS.update({f'warn_{w}_first': (f'{w}:first', f'z{wl}f', f'warn_corpus_{w}_first.csv', SCHEMES) for w, wl in WL.items()})
# Dec 9 new sources (newsrc_kit.py; submit only after Michael's typed OK with an amount): Congress Press releases Quorum
# lacks ('quorum' = CSUMF's released Quorum war instruments, unmodified) and MediaSum broadcast remarks ('interview');
# Afghanistan and Iraq only (both sources start after 2000); tags q<W>p / q<W>m
RUNS.update({f'newsrcw_{w}_{f}': (f'{w}:{f}', f'q{WL[w]}{fl}', f'newsrcw_corpus_{w}_{f}.csv', SCHEMES)
             for w in ('afghanistan', 'iraq') for f, fl in (('quorum', 'p'), ('interview', 'm'))})


def config_for(fam, tag, corpus):
    """fam = '<war>:<family>' (RUNS); same return shape as statements_pilot_prompts.config."""
    war, f = fam.split(':', 1)
    return WP.config(war, f, tag, corpus)


_orig = wb.war_config


def _cfg(w):
    if w in RUNS:
        fam, tag, f, _ = RUNS[w]
        return config_for(fam, tag, os.path.join(PILOT, f))
    return _orig(w)


wb.war_config = _cfg
PROVS = ('luna', 'gemini', 'grok')

if __name__ == '__main__':
    cmd = sys.argv[1]
    for w in (sys.argv[2:] or list(RUNS)):
        fam, tag, f, schemes = RUNS[w]
        if not os.path.exists(os.path.join(PILOT, f)):
            continue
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
