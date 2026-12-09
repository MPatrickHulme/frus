"""Build CQ Almanac search queries for all non-pilot crises 1945-2010 (UF CQ Almanac volumes run 1945-2010).
Auto query = crisname stripped of years/roman numerals/abbreviations; OVERRIDES hand-written where the auto query is too vague or garbled.
Multi-word queries are AND searches in CQ Almanac; searches are restricted to the almanac volumes for the window years."""
import re, json
from csp.crises import load_crises
OVERRIDES = {
 '10101':'Syria','10103':'Rwanda','10115':'Suriname','10118':'Afghanistan troops','10119':'Iraq troop increase',
 '10122':'Vietnam bombing','10123':'Cambodia bombing','10124':'Persian Gulf reflagging','10125':'Cuba arms El Salvador',
 '10126':'Croatia','10127':'Kosovo Russia','10128':'Iran Soviet','10129':'Soviet brigade Cuba','10130':'Iraq assassination Bush',
 '10131':'Syria Turkey','10132':'Seventh Fleet Formosa','10133':'Formosa','10134':'EP-3','10135':'Taiwan','10136':'Taiwan China',
 '102':'Rumania','104':'Trieste','106':'Turkey Soviet','108':'Iran Soviet','110':'Poland','111':'Dardanelles',
 '113':'Hungary','114':'Greece Turkey aid','120':'Palestine','121':'Czechoslovakia','123':'Berlin airlift','125':'China Communists',
 '127':'Indonesia Dutch','131':'Yugoslavia','132':'Korea','133':'Korea','139':'Laos','140':'Korea armistice',
 '141':'East German','142':'Trieste','144':'Guatemala','145':'Indochina','146':'Formosa','147':'Costa Rica',
 '148':'Baghdad Pact','152':'Suez','154':'Poland','155':'Hungary','157':'Jordan','159':'Syria','164':'Indonesia',
 '165':'Lebanon','166':'Quemoy','168':'Berlin','170':'Cuba','178':'Cuba','180':'Laos','181':'Cuba invasion',
 '185':'Berlin','186':'Viet Nam','192':'Formosa','193':'Laos','194':'India China','195':'Yemen','197':'Malaysia',
 '198':'Haiti','206':'Panama','208':'Somalia','211':'Congo','215':'Dominican Republic','218':'Rhodesia',
 '221':'Bolivia','222':'Middle East war','224':'Pueblo','225':'Vietnam','227':'Czechoslovakia','230':'Vietnam offensive',
 '233':'EC-121','237':'Cambodia','238':'Jordan','239':'Cienfuegos','240':'Guinea','241':'Laos','242':'Pakistan India',
 '246':'Haiphong mining','249':'bombing North Vietnam','255':'Middle East war','256':'Oman','257':'Cyprus','258':'Vietnam aid',
 '259':'Mayaguez','260':'Angola','261':'Sahara','273':'Rhodesia','274':'Korea DMZ','277':'Zaire','281':'Libya Egypt',
 '282':'Ethiopia Somalia','292':'Zaire','294':'Nicaragua','301':'Yemen','303':'Afghanistan Soviet','306':'Pakistan Soviet',
 '309':'hostages Iran','311':'Tunisia','317':'Iran Iraq war','319':'Jordan Syria','326':'Nicaragua','330':'Libya Sidra',
 '335':'Iran Iraq war','338':'Somalia Ethiopia','340':'Sudan Libya','342':'Chad Libya','343':'Grenada','348':'Iran Iraq war',
 '350':'Sudan Libya','351':'Thailand Vietnam','354':'Nicaragua MiG','358':'EgyptAir hijacking','361':'Iran Iraq war',
 '362':'Chad Libya','363':'Libya Sidra','369':'contras','370':'Chad Libya','379':'Iran Saudi Arabia','380':'Angola',
 '383':'contras','385':'Iran Iraq war','386':'Libyan jets','391':'Panama invasion','393':'Persian Gulf war','399':'Zaire',
 '403':'Bosnia','406':'Iraq no-fly','408':'North Korea nuclear','411':'Haiti','412':'Iraq Kuwait troops','415':'Taiwan China',
 '419':'Iraq Kurds missile','421':'Zaire','422':'Iraq inspectors','425':'India Pakistan nuclear tests','426':'Congo',
 '427':'embassy bombings','429':'Iraq inspectors','430':'Kosovo','432':'East Timor','434':'Afghanistan','440':'Iraq war resolution',
 '441':'North Korea nuclear','448':'Iran nuclear','450':'North Korea nuclear','451':'Israel Lebanon','452':'Somalia Ethiopia',
 '454':'Ethiopia Eritrea','458':'Georgia Russia','459':'North Korea missile','461':'Cheonan','462':'North Korea','464':'Libya',
}
cs = load_crises(); c = cs[cs.start_date >= '1945']
c = c[~c.crisno.astype(str).isin(['196','10104','210','213','10121'])]
out = []
for r in c.itertuples():
    n = re.sub(r'\(.*?\)|—.*$|\b(I|II|III|IV)\b|\d{4}\w*|[./-]', ' ', r.crisname)
    q = OVERRIDES.get(str(r.crisno), ' '.join(n.split()))
    out.append(dict(c=str(r.crisno), name=r.crisname, q=q, y0=r.win_start.year, y1=r.win_end.year,
                    in_coverage=bool(r.win_start.year <= 2010)))
json.dump(out, open('data/cq_scan/queries.json', 'w'), indent=0)
print(len(out), sum(x['in_coverage'] for x in out))
