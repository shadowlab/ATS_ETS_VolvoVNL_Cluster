import pcbnew,json,sys
D=json.load(open('design.json'))
FP='/usr/share/kicad/footprints/'
PRJ='/home/user/ats_ets_volvovnl_cluster/hardware/vnl_board/vnl_board'
SYMNETS={'GND','+3V3','+5V','+12V'}
MM=pcbnew.FromMM
B=pcbnew.BOARD()
# ---- rules (OSH Park 2-layer: 6/6 mil, 10 mil drill, 5 mil ring) ----
ds=B.GetDesignSettings()
ds.m_TrackMinWidth=MM(0.2); ds.m_MinClearance=MM(0.2); ds.m_ViasMinSize=MM(0.6); ds.m_MinThroughDrill=MM(0.3)
ds.m_ViasMinAnnularWidth=MM(0.13); ds.m_CopperEdgeClearance=MM(0.4); ds.m_HoleToHoleMin=MM(0.3); ds.m_HoleClearance=MM(0.15)
ns=ds.m_NetSettings
dflt=ns.m_DefaultNetClass
dflt.SetClearance(MM(0.2)); dflt.SetTrackWidth(MM(0.25)); dflt.SetViaDiameter(MM(0.6)); dflt.SetViaDrill(MM(0.3))
pw=pcbnew.NETCLASS('Power'); pw.SetClearance(MM(0.25)); pw.SetTrackWidth(MM(0.8)); pw.SetViaDiameter(MM(0.8)); pw.SetViaDrill(MM(0.4))
ns.m_NetClasses['Power']=pw
POWER=['VIN_RAW','VIN_F','+12V','BUCK_SW','BUCK_OUT','+5V','VBUS','+3V3','GND','SGND','FUEL','KEY_RAW','STALK_COM']
nets={}
def net(n):
    if n not in nets:
        ni=pcbnew.NETINFO_ITEM(B,n if n in SYMNETS else '/'+n); B.Add(ni); nets[n]=ni
        if n in POWER: ni.SetNetClass(pw)
    return nets[n]
# ---- placement (x,y mm, rotation deg) board 100..200 x 100..180 ----
P={
# bottom-edge terminals (plug side down)
'J1':(113, 170, 0),'J2':(132, 170, 0),'J3':(151.5, 170, 0),'J4':(175, 170, 0),
# USB left edge near top
'J5':(104.5, 114, -90),'U3':(113, 114, 0),'R3':(110, 121.5, 90),'R4':(113, 121.5, 90),'D4':(120, 114, 0),
# power input + buck (left middle)
'F1':(106,158,90),'D1':(112,158,90),'D2':(106,150,90),'C1':(117,158,90),'C2':(120,158,90),
'U1':(125,152,180),'C3':(128,146,0),'L1':(132,152,0),'R1':(139.5, 146, 0),'C4':(139.5, 148.5, 0),'R2':(139.5, 151, 0),
'C5':(138,156,90),'C6':(141,156,90),'D3':(127,158,0),
# LDO
'U2':(125,126,0),'C7':(120,126,90),'C8':(130,126,90),'C9':(133,126,90),'C10':(136,126,90),
# MCU top right, antenna at top edge
'U4':(180,113.2,0),'R5':(155, 108, 0),'C11':(155, 111, 0),'SW1':(147, 108, 0),'R6':(155, 116, 0),'SW2':(147, 116, 0),
# CAN
'U5':(124,137,0),'R7':(118,133,90),'C12':(118,140,90),'R8':(133, 139, 90),'JP1':(136, 140, 90),'D5':(130, 133, 0),
# J1708
'U6':(146,137,0),'R9':(140,133,90),'C13':(140,140,90),'R10':(152,133,90),'R11':(152,141,90),'D6':(147,144,0),
# analog
'R12':(158, 130, 90),'R13':(161, 130, 90),'Q1':(165, 135, 0),'Q2':(165, 140, 0),'R14':(169, 130, 90),'R15':(172, 130, 90),
'U7':(162,146,0),'U9':(167.5,146,0),'U10':(167.5,152.5,0),'C20':(171.5,149.5,90),'C21':(171.5,154.5,90),'C14':(171, 145, 90),'C15':(174, 145, 90),'R16':(160, 154, 90),'R17':(163, 154, 90),
'U8':(152,152,0),'C16':(147,152,90),'R18':(156,158,0),'Q3':(151,160,0),'C17':(147,158,90),'R19':(158,162,0),
# key sense + stalk
'R20':(178,140,90),'R21':(181,140,90),'D7':(184,140,90),'C18':(187,140,90),'F2':(176,152,90),
'J6':(194,150,0),'R22':(182,158,90),'R23':(185,158,90),'R24':(188,158,90),'R25':(191,158,90),
# LED
'R26':(192, 130, 90),'JP2':(151,121,90),'R28':(157,123,90),'R27':(122,163.5,0),'D8':(192,134,0),'D9':(195,141,0),'C19':(197,134,90),
}
for ref,c in D['comps'].items():
    lib,name=c['footprint'].split(':')
    f=pcbnew.FootprintLoad((PRJ if lib=='vnl_board' else FP+lib)+'.pretty',name)
    assert f, c['footprint']
    f.SetReference(ref); f.SetValue(c['value'])
    f.SetPath(pcbnew.KIID_PATH('/'+c['uuid']))
    x,y,r=P[ref]
    B.Add(f)
    f.SetPosition(pcbnew.VECTOR2I(MM(x),MM(y))); f.SetOrientationDegrees(r)
    for p in f.Pads():
        if p.GetAttribute()==pcbnew.PAD_ATTRIB_PTH and p.GetDrillSize().x<MM(0.3): p.SetDrillSize(pcbnew.VECTOR2I(MM(0.3),MM(0.3))); p.SetSize(pcbnew.VECTOR2I(MM(0.6),MM(0.6)))
    if ref=='U4':
        for p in f.Pads():
            if p.GetNumber()=='41': p.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    pins=dict(c['pins'])
    for p in f.Pads():
        n=pins.get(p.GetNumber())
        if n: p.SetNet(net(n))
    f.Reference().SetTextSize(pcbnew.VECTOR2I(MM(0.8),MM(0.8))); f.Reference().SetTextThickness(MM(0.12))
# mounting holes
for i,(x,y) in enumerate([(104,104),(196,176),(104,176),(196,112)]):
    h=pcbnew.FootprintLoad(PRJ+'.pretty','MountingHole_3.2mm_M3'); h.SetReference(f'H{i+1}'); h.SetAttributes(h.GetAttributes()|pcbnew.FP_BOARD_ONLY); B.Add(h); h.SetPosition(pcbnew.VECTOR2I(MM(x),MM(y)))
# outline
def line(a,b):
    s=pcbnew.PCB_SHAPE(B); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetStart(pcbnew.VECTOR2I(MM(a[0]),MM(a[1]))); s.SetEnd(pcbnew.VECTOR2I(MM(b[0]),MM(b[1]))); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.1)); B.Add(s)
pts=[(100,100),(200,100),(200,180),(100,180)]
for i in range(4): line(pts[i],pts[(i+1)%4])
# U1 SW pin -> L1: fixed 0.6 mm stub (0.8 mm power width can't leave the SOT-23-6 pad)
t=pcbnew.PCB_TRACK(B); t.SetStart(pcbnew.VECTOR2I(MM(126.1375),MM(152))); t.SetEnd(pcbnew.VECTOR2I(MM(129.925),MM(152)))
t.SetWidth(MM(0.6)); t.SetLayer(pcbnew.F_Cu); t.SetNet(net('BUCK_SW')); t.SetLocked(True); B.Add(t)
pcbnew.SaveBoard(sys.argv[1],B)
print('saved',len(D['comps']))
