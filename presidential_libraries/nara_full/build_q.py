# Build NARA download queue: objects with no OCR text (<80 chars) or text cut at ~11,199 chars.
# Usage: python3 -I build_q.py outdir LIB [LIB...]
import gzip,json,sys,re,collections,os
out=sys.argv[1]; libs=sys.argv[2:]
SKIP=re.compile(r"Photograph|Twitter|Audio|Film|Video|Motion Picture|Sound Record|Gallery|Artifact|Condolence|Gift",re.I)
WAR=re.compile(r"Korea|Berlin|Formosa|Taiwan|China|Indochina|Vietnam|Laos|Cambodia|Lebanon|Suez|Cuba|Dominican|Congo|Iran|Greece|Turkey|Trieste|Palestine|Israel|Middle East|Quemoy|Matsu|Tachen|Guatemala|Panama|Pueblo|Mayaguez|Angola|Afghan|Iraq|Kuwait|Gulf|Somalia|Haiti|Bosnia|Kosovo|Libya|Syria|Grenada|Nicaragua|Salvador|Terror|Hostage|MacArthur|War\b|Military|Defense|Armed Forces|Troops|Atomic|Nuclear|NATO|Soviet|Russia|Bomb|Mobiliz|Emergency|Declaration",re.I)
CONG=re.compile(r"Congress|Legislat|Senat|House of Rep|Representative|Bipartisan|Resolution|Authoriz|War Powers|Leadership|Connally|Vandenberg|Taft|Fulbright|Russell|Mansfield|Dirksen|Rayburn|Johnson, Lyndon|Byrd|Barkley",re.I)
NS=re.compile(r"PSF|President's Secretary|NSC|National Security|Security Council|Intelligence|Department of State|State Department|Foreign|Kissinger|Rostow|Bundy|Komer|Acheson|Marshall|Elsey|Souers|Lay\b|Situation Room|Map Room|Naval Aide|Military Aide|Diar|Cabinet|Chief of Staff|Counsel|Murphy|Clifford|Staff Secretary|President's Office|Meeting",re.I)
LOW=re.compile(r"Public Opinion Mail|Press Release|Name File|Investigative Name|Invitation|Appointments|Bess Abell|Social|Gifts|Herbert Stein|Desmond J. Barker|Sterrett|Administrative History|Campaign",re.I)
seen=set(); rows=[]; later=[]; stats=collections.Counter()
for lib in libs:
    fs=sorted(f for f in os.listdir('/mnt/project-files/presidential_libraries/nara_bulk') if f.startswith('nara_pages_'+lib+'.') or f.startswith('nara_pages_'+lib+'_'))
    for f in fs:
        for l in gzip.open('/mnt/project-files/presidential_libraries/nara_bulk/'+f,'rt'):
            r=json.loads(l); u=r.get('url') or ''; t=r.get('text') or ''
            ot=r.get('objectType') or ''
            if not (ot.startswith('Image') or ot.startswith('Portable')): continue
            n=len(t); cut=n>=11000; none=n<80
            if not (cut or none): continue
            ser=r.get('series') or ''; coll=r.get('coll') or ''
            meta=' '.join([r.get('title') or '',r.get('file_unit') or '',ser])
            if SKIP.search(ser+' '+coll) or coll.endswith('PHC') or coll.endswith('WHPO') or coll.endswith('PHOT'): stats[(lib,'skip_photo')]+=1; continue
            if u in seen: continue
            seen.add(u)
            kind='pdf' if ot.startswith('Portable') else 'img'
            w=bool(WAR.search(meta)); c=bool(CONG.search(meta)); s=bool(NS.search(meta+' '+coll))
            if LOW.search(meta): tier=4
            elif (w and (c or s)) or (c and s): tier=1
            elif w or c or s: tier=2
            else: tier=3
            if cut and tier>1: tier-=1  # cut PDFs already have partial text, but are whole folders: keep them early
            rec=(lib,str(r['naId']),u,tier,kind,coll,ser[:60],(r.get('file_unit') or r.get('title') or '')[:100])
            if '/lz/presidential-libraries/' in u: rows.append(rec); stats[(lib,kind,tier)]+=1
            else: later.append(rec); stats[(lib,'later')]+=1
order={l:i for i,l in enumerate(libs)}
rows.sort(key=lambda x:(order[x[0]],x[3]))
with open(out+'/naraq_v1.txt','w') as o:
    for x in rows: o.write('|'.join([x[0],x[1],x[2].split('/lz/',1)[1],str(x[3]),x[4]])+'\n')
import csv
with open(out+'/naraq_v1_meta.csv','w',newline='') as o:
    w=csv.writer(o); w.writerow(['idx','lib','naid','path','tier','kind','coll','series','folder'])
    for i,x in enumerate(rows): w.writerow([i,x[0],x[1],x[2].split('/lz/',1)[1],x[3],x[4],x[5],x[6],x[7]])
with open(out+'/naraq_later_v1.txt','w') as o:
    for x in later: o.write('|'.join([x[0],x[1],x[2],str(x[3]),x[4]])+'\n')
for k,v in sorted(stats.items(),key=str): print(k,v)
