set -e
cd /tmp/chk
/usr/bin/python3 build.py vnl_board.kicad_pcb
/usr/bin/python3 -c "import pcbnew;b=pcbnew.LoadBoard('vnl_board.kicad_pcb');print(pcbnew.ExportSpecctraDSN(b,'vnl.dsn'))"
/usr/bin/python3 - <<'P'
import re
s=open('vnl.dsn').read()
pw=['/VIN_RAW','/VIN_F','+12V','/BUCK_SW','/BUCK_OUT']
m=re.search(r'\(class kicad_default "" (.*?)\n\s*\(circuit',s,re.S)
names=m.group(1).split()
s=s[:m.start(1)]+' '.join(n for n in names if n not in pw)+'\n    '+s[m.end(1):]
s=re.sub(r'\(class Power[^\n]*', '(class Power '+' '.join(pw),s,1)
open('vnl2.dsn','w').write(s)
P
grep -A2 "class Power" vnl2.dsn | head -3
timeout 1200 xvfb-run -a java -jar /opt/fr/freerouting.jar -de vnl2.dsn -do vnl.ses -mp 40 > fr.log 2>&1 || true
tail -3 fr.log
/usr/bin/python3 imp.py
/usr/bin/python3 zone.py
