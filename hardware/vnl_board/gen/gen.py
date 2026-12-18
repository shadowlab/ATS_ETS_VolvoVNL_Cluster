import copy, uuid, sys, re
from kiutils.symbol import SymbolLib
LIB='/usr/share/kicad/symbols'
_libs={}
def lib(n):
    if n not in _libs: _libs[n]=SymbolLib.from_file(f'{LIB}/{n}.kicad_sym')
    return _libs[n]
def getsym(lid):
    ln,name=lid.split(':')
    L=lib(ln); d={s.entryName:s for s in L.symbols}
    s=copy.deepcopy(d[name])
    if s.extends:
        p=copy.deepcopy(d[s.extends])
        props={pp.key:pp for pp in s.properties}
        for pp in p.properties:
            if pp.key in props: pp.value=props[pp.key].value
        p.entryName=name
        for u in p.units: u.entryName=name
        s=p; s.extends=None
    s.libraryNickname=ln
    return s
U=lambda: str(uuid.uuid4())
F=lambda v: f'{v:.2f}'.rstrip('0').rstrip('.')

POWER={'GND','+3V3','+5V','+12V'}
class Sch:
    def __init__(s):
        s.syms={}; s.items=[]; s.pwrn=0; s.root=U(); s.conns=[]
    def libsym(s,lid):
        if lid not in s.syms: s.syms[lid]=getsym(lid)
        return s.syms[lid]
    def place(s,lid,ref,val,fp,x,y,unit=1,pins=None,hide_ref=False,dnp=False,ds='~',rot=0):
        sym=s.libsym(lid)
        nm=lid.split(':')[1]
        if nm in ('R','C','L','Polyfuse'):
            rp=(x+2.2,y-1,'left'); vp=(x+2.2,y+1.5,'left')
        elif nm.startswith('D') and lid.startswith('Device:'):
            rp=(x,y-5.5,''); vp=(x,y-3,'')
        else:
            rp=(x+6,y-2,'left'); vp=(x+6,y+0.5,'left')
        allpins=[]
        for u in sym.units:
            if u.unitId in (0,unit):
                allpins+=u.pins
        J=lambda j: f' (justify {j})' if j else ''
        refprop=f'(property "Reference" "{ref}" (at {F(rp[0])} {F(rp[1])} 0) (effects (font (size 1.27 1.27)){" hide" if hide_ref else ""}{J(rp[2])}))'
        valprop=f'(property "Value" "{val}" (at {F(vp[0])} {F(vp[1])} 0) (effects (font (size 1.27 1.27)){J(vp[2])}))'
        fpprop=f'(property "Footprint" "{fp}" (at {F(x)} {F(y)} 0) (effects (font (size 1.27 1.27)) hide))'
        dsprop=f'(property "Datasheet" "{ds}" (at {F(x)} {F(y)} 0) (effects (font (size 1.27 1.27)) hide))'
        pinx=' '.join(f'(pin "{p.number}" (uuid {U()}))' for p in allpins)
        s.items.append(f'(symbol (lib_id "{lid}") (at {F(x)} {F(y)} {rot}) (unit {unit}) (in_bom {"no" if ref.startswith("#") else "yes"}) (on_board {"no" if ref.startswith("#") else "yes"}) (dnp {"yes" if dnp else "no"}) (uuid {U()})\n  {refprop}\n  {valprop}\n  {fpprop}\n  {dsprop}\n  {pinx}\n  (instances (project "vnl_board" (path "/{s.root}" (reference "{ref}") (unit {unit})))))')
        pins=pins or {}
        seen=set()
        for p in allpins:
            if p.electricalType=='no_connect' and p.number not in pins: continue
            key=(p.position.X,p.position.Y)
            net=pins.get(p.number)
            if net is None:
                raise SystemExit(f'{ref} pin {p.number} {p.name} unassigned')
            px,py=x+p.position.X, y-p.position.Y
            if key in seen: 
                s.conns.append((ref,p.number,net)); continue
            seen.add(key)
            a=p.position.angle%360
            dx,dy={0:(-1,0),180:(1,0),90:(0,1),270:(0,-1)}[a]
            if net=='NC':
                s.items.append(f'(no_connect (at {F(px)} {F(py)}) (uuid {U()}))'); continue
            s.conns.append((ref,p.number,net))
            L=2.54
            ex,ey=px+dx*L,py+dy*L
            s.items.append(f'(wire (pts (xy {F(px)} {F(py)}) (xy {F(ex)} {F(ey)})) (stroke (width 0) (type default)) (uuid {U()}))')
            if net in POWER:
                s.pwrn+=1
                rotp=0
                if net=='GND':
                    rotp={(0,1):0,(0,-1):180,(-1,0):270,(1,0):90}[(dx,dy)]
                else:
                    rotp={(0,-1):0,(0,1):180,(-1,0):90,(1,0):270}[(dx,dy)]
                s.power(net,ex,ey,rotp)
            else:
                ang={(1,0):0,(-1,0):180,(0,-1):90,(0,1):270}[(dx,dy)]
                just='left' if ang in (0,90) else 'right'
                s.items.append(f'(label "{net}" (at {F(ex)} {F(ey)} {ang}) (fields_autoplaced) (effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid {U()}))')
    def power(s,net,x,y,rot=0):
        lid='power:'+net
        sym=s.libsym(lid)
        ref=f'#PWR{s.pwrn:03d}'; s.pwrn+=1
        s.items.append(f'(symbol (lib_id "{lid}") (at {F(x)} {F(y)} {rot}) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid {U()})\n  (property "Reference" "{ref}" (at {F(x)} {F(y)} 0) (effects (font (size 1.27 1.27)) hide))\n  (property "Value" "{net}" (at {F(x)} {F(y-3.5 if net!="GND" else y+3.5)} 0) (effects (font (size 1.27 1.27))))\n  (property "Footprint" "" (at {F(x)} {F(y)} 0) (effects (font (size 1.27 1.27)) hide))\n  (property "Datasheet" "" (at {F(x)} {F(y)} 0) (effects (font (size 1.27 1.27)) hide))\n  (pin "1" (uuid {U()}))\n  (instances (project "vnl_board" (path "/{s.root}" (reference "{ref}") (unit 1)))))')
    def flag(s,net,x,y):
        # PWR_FLAG with wire down to a power symbol or label
        n=s.pwrn; s.pwrn+=1
        s.items.append(f'(symbol (lib_id "power:PWR_FLAG") (at {F(x)} {F(y)} 0) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid {U()})\n  (property "Reference" "#FLG{n:03d}" (at {F(x)} {F(y)} 0) (effects (font (size 1.27 1.27)) hide))\n  (property "Value" "PWR_FLAG" (at {F(x)} {F(y-3.8)} 0) (effects (font (size 1.27 1.27))))\n  (property "Footprint" "" (at {F(x)} {F(y)} 0) (effects (font (size 1.27 1.27)) hide))\n  (property "Datasheet" "~" (at {F(x)} {F(y)} 0) (effects (font (size 1.27 1.27)) hide))\n  (pin "1" (uuid {U()}))\n  (instances (project "vnl_board" (path "/{s.root}" (reference "#FLG{n:03d}") (unit 1)))))')
        s.libsym('power:PWR_FLAG')
        ex,ey=x,y+2.54
        s.items.append(f'(wire (pts (xy {F(x)} {F(y)}) (xy {F(ex)} {F(ey)})) (stroke (width 0) (type default)) (uuid {U()}))')
        if net in POWER: s.power(net,ex,ey,0 if net=='GND' else 180)
        else: s.items.append(f'(label "{net}" (at {F(ex)} {F(ey)} 270) (effects (font (size 1.27 1.27)) (justify right bottom)) (uuid {U()}))')
    def text(s,t,x,y,size=1.27):
        t=t.replace('"','\\"').replace('\n','\\n')
        s.items.append(f'(text "{t}" (at {F(x)} {F(y)} 0) (effects (font (size {size} {size})) (justify left bottom)) (uuid {U()}))')
    def rect(s,x1,y1,x2,y2,title):
        for a,b,c,d in ((x1,y1,x2,y1),(x2,y1,x2,y2),(x2,y2,x1,y2),(x1,y2,x1,y1)):
            s.items.append(f'(polyline (pts (xy {F(a)} {F(b)}) (xy {F(c)} {F(d)})) (stroke (width 0.25) (type dash)) (uuid {U()}))')
        s.text(title,x1+1.5,y1+4,2)
    def write(s,path,title,date,rev):
        ls=[]
        for lid,sym in s.syms.items():
            ls.append(sym.to_sexpr(indent=4))
        hdr=f'(kicad_sch (version 20230121) (generator eeschema)\n  (uuid {s.root})\n  (paper "A1")\n  (title_block (title "{title}") (date "{date}") (rev "{rev}") (company "ATS_ETS_VolvoVNL_Cluster"))\n  (lib_symbols\n'+'\n'.join(ls)+'\n  )\n'
        body='\n'.join('  '+i for i in s.items)
        tail=f'\n  (sheet_instances (path "/" (page "1")))\n)\n'
        open(path,'w').write(hdr+body+tail)
