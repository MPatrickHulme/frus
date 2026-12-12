import gzip,json,sys,os
D='/mnt/project-files/presidential_libraries/nara_bulk/'
out=open(sys.argv[1],'w')
for f in sorted(os.listdir(D)):
    if not f.startswith('nara_pages_'): continue
    lib=f[11:].split('.')[0].split('_part')[0]
    s=set()
    for l in gzip.open(D+f,'rt'):
        r=json.loads(l)
        if (r.get('objectType') or '').startswith('Portable'): s.add(r['naId'])
    for n in s: out.write(f'{lib}|{n}\n')
