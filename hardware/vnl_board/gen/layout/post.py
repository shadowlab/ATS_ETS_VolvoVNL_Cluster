import pcbnew,json
D=json.load(open('design.json'))
b=pcbnew.LoadBoard('zoned.kicad_pcb')
import pcbnew
for f in b.GetFootprints():
    r=f.GetReference()
    if r in D['comps']:
        lib,name=D['comps'][r]['footprint'].split(':'); f.SetFPID(pcbnew.LIB_ID(lib,name))
    elif r.startswith('H'): f.SetFPID(pcbnew.LIB_ID('vnl_board','MountingHole_3.2mm_M3'))
    if False:
        for p in f.Pads():
            if p.GetNetname()=='GND': p.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
# U1 SW pin -> L1: one straight 0.6 mm stub
MMf=pcbnew.FromMM
n=b.FindNet('/BUCK_SW')
for t in list(b.GetTracks()):
    if t.GetNetname()=='/BUCK_SW' and t.GetLayer()==pcbnew.F_Cu:
        xs=[pcbnew.ToMM(t.GetStart().x),pcbnew.ToMM(t.GetEnd().x)]; ys=[pcbnew.ToMM(t.GetStart().y),pcbnew.ToMM(t.GetEnd().y)]
        if all(125.5<=x<=130.0 for x in xs) and all(151.5<=y<=152.5 for y in ys): b.Delete(t)
t=pcbnew.PCB_TRACK(b); t.SetStart(pcbnew.VECTOR2I(MMf(126.1375),MMf(152))); t.SetEnd(pcbnew.VECTOR2I(MMf(129.925),MMf(152)))
t.SetWidth(MMf(0.6)); t.SetLayer(pcbnew.F_Cu); t.SetNet(n); b.Add(t)
b.GetDesignSettings().m_HoleClearance=pcbnew.FromMM(0.15)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard('final.kicad_pcb',b)
pcbnew.WriteDRCReport(b,'drc2.txt',pcbnew.EDA_UNITS_MILLIMETRES,True)
import json as _j
p='final.kicad_pro'
