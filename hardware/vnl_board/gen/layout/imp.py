import pcbnew,sys
sys.path.insert(0,'.')
from sx import parse,find,one
b=pcbnew.LoadBoard('vnl_board.kicad_pcb')
for t in list(b.GetTracks()): b.Remove(t)
s=parse(open('vnl.ses').read())
no=one(one(s,'routes'),'network_out')
U=10  # um per unit*... resolution um 10 -> 1 unit = 0.1 um
def P(x,y): return pcbnew.VECTOR2I(int(float(x)*100), int(-float(y)*100))  # 0.1um -> nm
lay={'F.Cu':pcbnew.F_Cu,'B.Cu':pcbnew.B_Cu}
nw=nv=0
for n in find(no,'net'):
    net=b.FindNet(n[1])
    for w in find(n,'wire'):
        p=one(w,'path'); L=lay[p[1]]; wd=int(float(p[2])*100); c=p[3:]
        pts=[P(c[i],c[i+1]) for i in range(0,len(c),2)]
        for a,bb in zip(pts,pts[1:]):
            t=pcbnew.PCB_TRACK(b); t.SetStart(a);t.SetEnd(bb);t.SetWidth(wd);t.SetLayer(L);t.SetNet(net);b.Add(t);nw+=1
    for v in find(n,'via'):
        ps=v[1]; d,dr=ps.split('_')[1].split(':'); dr=dr.replace('_um','')
        vv=pcbnew.PCB_VIA(b); vv.SetPosition(P(v[2],v[3])); vv.SetWidth(int(d)*1000); vv.SetDrill(int(dr)*1000); vv.SetNet(net); b.Add(vv); nv+=1
print(nw,nv)
b.BuildConnectivity()
print('unrouted',b.GetConnectivity().GetUnconnectedCount(True))
pcbnew.SaveBoard('routed.kicad_pcb',b)
