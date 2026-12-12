import gzip,json,sys,collections
f=sys.argv[1]; c=collections.Counter(); other=collections.Counter(); ex={}
for l in gzip.open(f,'rt'):
    r=json.loads(l); u=r.get('url') or ''; t=r.get('text') or ''
    if '/lz/' not in u and 'arcmedia' not in u: other[u.split('/')[2] if '//' in u else u[:40]]+=1; ex.setdefault('o',u)
    if len(t)<80 and (r.get('objectType') or '').startswith('Image'):
        c[(r.get('coll'),(r.get('series') or '')[:60])]+=1
print('other hosts',other.most_common(5),ex)
for k,v in c.most_common(45): print(v,k)
