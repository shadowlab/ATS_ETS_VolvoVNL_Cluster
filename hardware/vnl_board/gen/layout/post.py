import pcbnew,json
D=json.load(open('design.json'))
b=pcbnew.LoadBoard('zoned.kicad_pcb')
import pcbnew
for f in b.GetFootprints():
    r=f.GetReference()
    if r in D['comps']:
        lib,name=D['comps'][r]['footprint'].split(':'); f.SetFPID(pcbnew.LIB_ID(lib,name))
    elif r.startswith('H'): f.SetFPID(pcbnew.LIB_ID('MountingHole','MountingHole_3.2mm_M3'))
    if False:
        for p in f.Pads():
            if p.GetNetname()=='GND': p.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
# U1 SW pin -> L1: short 0.6 mm stub (0.8 mm power width won't fit the SOT-23-6 pad)
n=b.FindNet('/BUCK_SW')
t=pcbnew.PCB_TRACK(b); t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(126.1375),pcbnew.FromMM(152))); t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(129.925),pcbnew.FromMM(152)))
t.SetWidth(pcbnew.FromMM(0.6)); t.SetLayer(pcbnew.F_Cu); t.SetNet(n); b.Add(t)
ds=b.GetDesignSettings(); ds.m_HoleClearance=pcbnew.FromMM(0.15)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard('final.kicad_pcb',b)
pcbnew.WriteDRCReport(b,'drc2.txt',pcbnew.EDA_UNITS_MILLIMETRES,True)
