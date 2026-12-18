import sys,json,math,collections; sys.path.insert(0,'/tmp/chk')
from sx import parse,find,one
S=parse(open(sys.argv[1]).read())
libs={s[1]:s for s in one(S,'lib_symbols')[1:] if isinstance(s,list) and s[0]=='symbol'}
def libpins(name,unit):
    pins=[]
    for u in find(libs[name],'symbol'):
        uid=int(u[1].rsplit('_',2)[1])
        if uid in (0,unit):
            for p in find(u,'pin'):
                at=one(p,'at'); pins.append((one(p,'number')[1],float(at[1]),float(at[2])))
    return pins
R=lambda v: round(float(v)*100)
parent={}
def fnd(a):
    while parent.setdefault(a,a)!=a: a=parent[a]
    return a
def uni(a,b): parent[fnd(a)]=fnd(b)
names=collections.defaultdict(set); pinpts=[]; comps={}
for s in find(S,'symbol'):
    lid=one(s,'lib_id')[1]; at=one(s,'at'); x,y=float(at[1]),float(at[2])
    unit=int(one(s,'unit')[1])
    prop={p[1]:p[2] for p in find(s,'property')}
    ref=prop['Reference']
    for num,px,py in libpins(lid,unit):
        pt=(R(x+px),R(y-py)); fnd(pt)
        if ref.startswith('#PWR'): names[pt].add(prop['Value'])
        elif not ref.startswith('#'): pinpts.append((ref,num,pt))
    if not ref.startswith('#'):
        c=comps.setdefault(ref,{'value':prop['Value'],'footprint':prop['Footprint'],'uuid':one(s,'uuid')[1],'unit':unit,'pins':{}})
        if unit<c['unit']: c['uuid']=one(s,'uuid')[1]; c['unit']=unit
for w in find(S,'wire'):
    a=find(one(w,'pts'),'xy'); uni((R(a[0][1]),R(a[0][2])),(R(a[1][1]),R(a[1][2])))
for l in find(S,'label'):
    at=one(l,'at'); pt=(R(at[1]),R(at[2])); fnd(pt); names[pt].add(l[1])
nn=collections.defaultdict(set)
for pt,ns in names.items(): nn[fnd(pt)]|=ns
for ref,num,pt in pinpts:
    n=nn.get(fnd(pt))
    if n: comps[ref]['pins'][num]=sorted(n)[0]
json.dump({'root':one(S,'uuid')[1],'comps':comps},open(sys.argv[2],'w'),indent=1)
print(len(comps),sum(len(c['pins']) for c in comps.values()))
