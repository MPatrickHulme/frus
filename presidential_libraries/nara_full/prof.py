import gzip,json,sys,collections
for f in sys.argv[1:]:
    c=collections.Counter(); sz=collections.Counter()
    lib=f.split('nara_pages_')[1].split('.')[0]
    for l in gzip.open(f,'rt'):
        r=json.loads(l); u=r.get('url') or ''; t=r.get('text') or ''
        route='lz' if '/lz/' in u else ('arcmedia' if 'arcmedia' in u else 'other')
        ot=(r.get('objectType') or '?').split(' ')[0]
        st='cut' if len(t)>=11000 else ('none' if len(t)<80 else 'ok')
        c[(ot,route,st)]+=1
    print(lib); [print('  ',k,v) for k,v in sorted(c.items(),key=lambda x:-x[1])[:14]]
