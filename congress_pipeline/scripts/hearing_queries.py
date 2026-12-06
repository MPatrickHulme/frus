"""Hearing search queries: same terms as CQ (scripts_cq_queries.py) for crises up to 2010, plus hand-written
overrides for post-2010 crises whose auto names are too long for an AND search."""
import json
H_OVERRIDES = {
 '10105':'ISIS','10109':'Iran tanker','10110':'Iran Soleimani','10117':'Turkey Syria Kurds',
 '20001':'Taiwan China','20002':'Russia nuclear','20003':'North Korea missile','20004':'Syria war powers',
 '20005':'Mexico cartels','20006':'Syria','20007':'Iran Persian Gulf','20008':'Mexico cartels','20009':'Gaza',
 '20010':'Iraq Syria attacks','20011':'Houthi','20012':'Jordan drone attack','20013':'Iraq Syria strikes',
 '20014':'Yemen Houthi','20015':'Iran Israel','20016':'Hamas Iran','20017':'Lebanon Hezbollah','20018':'Iran Israel',
 '20019':'Syria Assad','20020':'cartels terrorist','20021':'Panama Canal','20022':'Somalia ISIS','20023':'Gaza',
 '20024':'Houthi','20025':'Houthi','20026':'Houthi','20027':'Iran Israel','20028':'Ukraine security guarantee',
 '20029':'Venezuela Caribbean','20030':'drug boat strikes','20031':'Estonia NATO','20032':'Bagram',
 '20033':'Nigeria','20034':'Maduro','20035':'Colombia','20036':'Cuba','20037':'Greenland','20038':'Mexico cartels',
 '20039':'Iran','20040':'Houthi Saudi','20041':'Syria ISIS','20042':'Saudi Arabia Houthi',
 '467':'South China Sea','468':'Syria Turkey','469':'North Korea nuclear','470':'Syria chemical weapons',
 '471':'Ukraine Russia','472':'South China Sea','474':'Yemen','476':'Turkey Russia','477':'North Korea nuclear',
 '479':'East China Sea','481':'Turkey Syria','486':'Syria chemical weapons','487':'North Korea nuclear',
}
q = json.load(open('data/cq_scan/queries.json'))
h = [dict(c=x['c'], name=x['name'], q=H_OVERRIDES.get(x['c'], x['q']), y0=x['y0'], y1=x['y1']) for x in q]
json.dump(h, open('data/hearing_scan/queries.json', 'w'), indent=0)
print(len(h))
