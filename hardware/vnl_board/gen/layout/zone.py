import pcbnew
b=pcbnew.LoadBoard('routed.kicad_pcb')
b.BuildConnectivity()
c=b.GetConnectivity()
for n in set():pass
# list unrouted
for e in c.GetRatsnestForNet if False else []: pass
gnd=b.FindNet('GND')
for L in (pcbnew.F_Cu,pcbnew.B_Cu):
    z=pcbnew.ZONE(b); z.SetLayer(L); z.SetNet(gnd)
    o=z.Outline(); o.NewOutline()
    for x,y in [(100,100),(200,100),(200,180),(100,180)]: o.Append(pcbnew.FromMM(x),pcbnew.FromMM(y))
    z.SetLocalClearance(pcbnew.FromMM(0.3)); z.SetMinThickness(pcbnew.FromMM(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(pcbnew.FromMM(0.4)); z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.4))
    z.SetIsFilled(False); b.Add(z)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.BuildConnectivity()
print('unrouted',b.GetConnectivity().GetUnconnectedCount(True))
pcbnew.SaveBoard('zoned.kicad_pcb',b)
pcbnew.WriteDRCReport(b,'drc.txt',pcbnew.EDA_UNITS_MILLIMETRES,True)
