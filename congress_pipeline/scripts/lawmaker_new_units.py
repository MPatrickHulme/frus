"""One lawmaker's new-media units with their Luna / Gemini / Grok / ensemble labels (Dec 8 full run), for lawmaker_war_plot.py.
Usage: python3 lawmaker_new_units.py ICPSR CIDS(comma) RESULTS_DIR FULL_DIR OUT.csv
Units: rows of FULL_DIR/all_csumf.csv for the lawmaker in the given crises; a bill or report view is labelled once per
unit (sidecar 'unit'), so its label is joined through the unit id. Also counts the lawmaker's uncoded war-file units
when WAR_DIR is set (env)."""
import glob, json, os, sys
import pandas as pd


def main(ic, cids, res, full, out):
    cids = cids.split(',')
    d = pd.read_csv(f'{full}/all_csumf.csv', dtype=str, keep_default_na=False,
                    usecols=['uid', 'crisis_id', 'date', 'icpsr', 'document_type', 'corpus'])
    d = d[(d.icpsr == ic) & d.crisis_id.isin(cids)]
    s = pd.read_csv(f'{full}/all_sidecar.csv', dtype=str, keep_default_na=False, usecols=['uid', 'unit', 'family'])
    d = d.merge(s, on='uid', how='left')
    d['key'] = [u or x for u, x in zip(d.unit.fillna(''), d.uid)]
    lab = {}
    for m in ('luna', 'gemini', 'grok', 'ensemble'):
        L = {}
        for f in glob.glob(f'{res}/*_{m}_tri.jsonl'):
            for l in open(f):
                try: j = json.loads(l)
                except ValueError: continue
                if j.get('classification'): L[j['speech_id']] = j['classification']
        d[m] = d.key.map(L).fillna('')
    d['year'] = d.date.str[:4]
    d[['uid', 'year', 'date', 'document_type', 'family', 'luna', 'gemini', 'grok', 'ensemble']].to_csv(out, index=False)
    print(ic, len(d), 'units', d.groupby('year').size().to_dict())
    print(pd.crosstab(d.year, d.luna))


if __name__ == '__main__':
    main(*sys.argv[1:6])
