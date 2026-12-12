import gzip,json,sys,collections
f=sys.argv[1]; c=collections.Counter()
for l in gzip.open(f,'rt'):
    r=json.loads(l); u=r.get('url') or ''; t=r.get('text') or ''
    if len(t)<80 and (r.get('objectType') or '').startswith('Image') and '/lz/' in u:
        c[(r.get('coll'),(r.get('series') or '')[:55])]+=1
lib=f.split('pages_')[1][:4]
for k,v in c.most_common(12): print(lib,v,k)
