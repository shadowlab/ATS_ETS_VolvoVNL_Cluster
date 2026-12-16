import pcbnew,json
D=json.load(open('design.json'))
b=pcbnew.LoadBoard('zoned.kicad_pcb')
for f in b.GetFootprints():
    r=f.GetReference()
    if r in D['comps']:
        lib,name=D['comps'][r]['footprint'].split(':'); f.SetFPID(pcbnew.LIB_ID(lib,name))
    elif r.startswith('H'): f.SetFPID(pcbnew.LIB_ID('MountingHole','MountingHole_3.2mm_M3'))
    if r=='J5':
        for p in f.Pads():
            if p.GetNetname()=='GND': p.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
ds=b.GetDesignSettings(); ds.m_HoleClearance=pcbnew.FromMM(0.15)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard('final.kicad_pcb',b)
pcbnew.WriteDRCReport(b,'drc2.txt',pcbnew.EDA_UNITS_MILLIMETRES,True)
