import sys; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from gen import Sch
s=Sch()
G=2.54
SC=1.4
def g(v): return round(v*SC/G)*G
def RECT(a,b,c,d,t): s.rect(g(a),g(b),g(c),g(d),t)
def TEXT(t,x,y,size=1.27): s.text(t,g(x),g(y),size)
R0805='Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder'
R1206='Resistor_SMD:R_1206_3216Metric_Pad1.30x1.75mm_HandSolder'
C0805='Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder'
C1206='Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder'
SOT23='Package_TO_SOT_SMD:SOT-23'
SOIC8='Package_SO:SOIC-8_3.9x4.9mm_P1.27mm'
def R(ref,val,a,b,x,y,fp=R0805): s.place('Device:R',ref,val,fp,g(x),g(y),pins={'1':a,'2':b})
def C(ref,val,a,b,x,y,fp=C0805): s.place('Device:C',ref,val,fp,g(x),g(y),pins={'1':a,'2':b})
def P(lid,ref,val,fp,x,y,**k): s.place(lid,ref,val,fp,g(x),g(y),**k)
def PHX(n): return f'Connector_Phoenix_MC:PhoenixContact_MC_1,5_{n}-G-3.81_1x0{n}_P3.81mm_Horizontal'

# ---------------- Power input + buck ----------------
X,Y=20,20
RECT(X-5,Y-5,X+215,Y+75,'12 V input, protection, buck 12->5.4 V, 5 V OR')
P('Connector_Generic:Conn_01x04','J1','J1A Power 1803293',PHX(4),X+8,Y+30,pins={'1':'VIN_RAW','2':'GND','3':'KEY_RAW','4':'GND'})
TEXT('1 12 V always-on (A:1 feed)\n2 GND (A:2)\n3 Key 12 V (A:3 line)\n4 GND spare',X,Y+50)
P('Device:Polyfuse','F1','1812L050PR 0.5A','Fuse:Fuse_1812_4532Metric_Pad1.30x3.40mm_HandSolder',X+30,Y+30,pins={'1':'VIN_RAW','2':'VIN_F'})
P('Device:D_Schottky','D1','SS24-E3/52T','Diode_SMD:D_SMA_Handsoldering',X+45,Y+20,pins={'2':'VIN_F','1':'+12V'})
P('Device:D_Zener','D2','SMBJ18A-E3/52 TVS','Diode_SMD:D_SMB_Handsoldering',X+45,Y+45,pins={'1':'+12V','2':'GND'})
C('C1','10uF 25V','+12V','GND',X+65,Y+30,C1206)
C('C2','100nF 50V','+12V','GND',X+75,Y+30)
P('Regulator_Switching:TPS54202DDC','U1','TPS54202DDCR','Package_TO_SOT_SMD:SOT-23-6',X+100,Y+30,
  pins={'3':'+12V','1':'GND','5':'NC','6':'BUCK_BOOT','2':'BUCK_SW','4':'BUCK_FB'})
C('C3','100nF','BUCK_BOOT','BUCK_SW',X+122,Y+18)
P('Device:L','L1','15uH SRN6045TA-150M','Inductor_SMD:L_Bourns_SRN6045TA',X+132,Y+30,pins={'1':'BUCK_SW','2':'BUCK_OUT'})
R('R1','100k 1%','BUCK_OUT','BUCK_FB',X+147,Y+30)
C('C4','75pF','BUCK_OUT','BUCK_FB',X+157,Y+30)
R('R2','12.4k 1%','BUCK_FB','GND',X+147,Y+55)
C('C5','22uF 25V','BUCK_OUT','GND',X+167,Y+30,C1206)
C('C6','22uF 25V','BUCK_OUT','GND',X+177,Y+30,C1206)
TEXT('Vout = 0.596 x (1 + R1/R2) = 5.40 V. EN floats = enabled (internal pull-up; 7 V max, never tie to 12 V).',X+85,Y+70)
P('Device:D_Schottky','D3','SS14-E3/61T','Diode_SMD:D_SMA_Handsoldering',X+197,Y+22,pins={'2':'BUCK_OUT','1':'+5V'})
P('Device:D_Schottky','D4','SS14-E3/61T','Diode_SMD:D_SMA_Handsoldering',X+197,Y+42,pins={'2':'VBUS','1':'+5V'})
TEXT('5 V OR: buck or USB VBUS, ~5.1 V',X+183,Y+55)
s.flag('+12V',g(X+60),g(Y+8)); s.flag('GND',g(X+22),g(Y+62)); s.flag('+5V',g(X+210),g(Y+8))

# LDO
X,Y=245,20
RECT(X-5,Y-5,X+80,Y+75,'3.3 V LDO')
P('Regulator_Linear:AP2112K-3.3','U2','AP2112K-3.3TRG1','Package_TO_SOT_SMD:SOT-23-5',X+30,Y+30,pins={'1':'+5V','2':'GND','3':'+5V','4':'NC','5':'+3V3'})
C('C7','1uF','+5V','GND',X+8,Y+30)
C('C8','10uF 25V','+3V3','GND',X+50,Y+30,C1206)
C('C9','22uF 25V','+3V3','GND',X+60,Y+30,C1206)
C('C10','100nF','+3V3','GND',X+70,Y+30)

# ---------------- USB ----------------
X,Y=335,20
RECT(X-5,Y-5,X+120,Y+75,'USB-C (native USB: PC link + flashing)')
P('Connector:USB_C_Receptacle_USB2.0_16P','J5','USB4105-GF-A','Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal',X+15,Y+35,
  pins={'A1':'GND','A12':'GND','B1':'GND','B12':'GND','A4':'VBUS','A9':'VBUS','B4':'VBUS','B9':'VBUS','A5':'CC1','B5':'CC2','A6':'USB_DP','B6':'USB_DP','A7':'USB_DN','B7':'USB_DN','A8':'NC','B8':'NC','S1':'GND'})
R('R3','5.1k','CC1','GND',X+50,Y+30)
R('R4','5.1k','CC2','GND',X+60,Y+30)
P('Power_Protection:USBLC6-2SC6','U3','USBLC6-2SC6','Package_TO_SOT_SMD:SOT-23-6',X+88,Y+35,pins={'1':'USB_DN','6':'USB_DN','3':'USB_DP','4':'USB_DP','5':'VBUS','2':'GND'})
s.flag('VBUS',g(X+110),g(Y+50))

# ---------------- MCU ----------------
X,Y=20,110
RECT(X-5,Y-5,X+150,Y+95,'MCU ESP32-S3-WROOM-1-N8')
pins={'1':'GND','40':'GND','41':'GND','2':'+3V3','3':'EN','27':'IO0','39':'KEY_SENSE','4':'CAN_TX','5':'CAN_RX','12':'SDA_3V3','17':'SCL_3V3',
      '8':'CAN_RS','10':'J1708_DE','11':'J1708_RX','13':'USB_DN','14':'USB_DP','25':'LED_DIO'}
for n in ['6','7','9','15','16','18','19','20','21','22','23','24','26','28','29','30','31','32','33','34','35','36','37','38']: pins.setdefault(n,'NC')
P('RF_Module:ESP32-S3-WROOM-1','U4','ESP32-S3-WROOM-1-N8','RF_Module:ESP32-S3-WROOM-1',X+55,Y+45,pins=pins)
R('R5','10k','+3V3','EN',X+95,Y+20)
C('C11','1uF','EN','GND',X+105,Y+20)
P('Switch:SW_Push','SW1','RESET TL3342F160QG','Button_Switch_SMD:SW_SPST_TL3342',X+125,Y+20,pins={'1':'EN','2':'GND'})
R('R6','10k','+3V3','IO0',X+95,Y+55)
P('Switch:SW_Push','SW2','BOOT TL3342F160QG','Button_Switch_SMD:SW_SPST_TL3342',X+125,Y+55,pins={'1':'IO0','2':'GND'})
TEXT('GPIO: 1 KEY_SENSE, 4/5 CAN TX/RX, 8/9 I2C, 15 CAN_RS, 17 J1708 DE (UART1 TX inverted), 18 J1708 RX, 19/20 USB, 48 LED',X,Y+90)

# ---------------- CAN ----------------
X,Y=185,110
RECT(X-5,Y-5,X+120,Y+95,'CAN1 (J1939, 250k)')
P('Interface_CAN_LIN:SN65HVD230','U5','SN65HVD230DR',SOIC8,X+30,Y+40,pins={'1':'CAN_TX','4':'CAN_RX','8':'CAN_RS','5':'NC','3':'+3V3','2':'GND','7':'CANH','6':'CANL'})
R('R7','10k','+3V3','CAN_RS',X+10,Y+68)
TEXT('R7 holds Rs high = standby at boot: no ACKs until firmware drives CAN_RS low',X,Y+88)
C('C12','100nF','+3V3','GND',X+55,Y+20)
R('R8','120 1206','CANH','CAN_TERM',X+75,Y+40,R1206)
P('Jumper:SolderJumper_2_Bridged','JP1','TERM bridged','Jumper:SolderJumper-2_P1.3mm_Bridged_Pad1.0x1.5mm',X+75,Y+66,pins={'1':'CAN_TERM','2':'CANL'})
P('Diode:SM712_SOT23','D5','PESD1CAN,215',SOT23,X+100,Y+40,pins={'1':'CANH','2':'CANL','3':'GND'})

# ---------------- J1708 ----------------
X,Y=320,110
RECT(X-5,Y-5,X+135,Y+95,'J1708 / J1587 (9600)')
P('Interface_UART:MAX3485','U6','THVD1450DR',SOIC8,X+35,Y+45,pins={'1':'J1708_RX','2':'GND','3':'J1708_DE','4':'GND','5':'GND','6':'J1708_A','7':'J1708_B','8':'+3V3'})
R('R9','10k','J1708_DE','GND',X+10,Y+75)
C('C13','100nF','+3V3','GND',X+60,Y+20)
R('R10','4.7k','+5V','J1708_A',X+78,Y+30)
R('R11','4.7k','J1708_B','GND',X+88,Y+60)
P('Diode:SM712_SOT23','D6','SM712.TCT',SOT23,X+112,Y+45,pins={'1':'J1708_A','2':'J1708_B','3':'GND'})
TEXT('DI and RE tied low; DE = UART1 TX inverted (drives only dominant bits). R9 keeps the bus free at boot. No 120 ohm.',X,Y+88)

# ---------------- Data terminal ----------------
X,Y=470,110
RECT(X-5,Y-5,X+60,Y+95,'Cluster data')
P('Connector_Generic:Conn_01x04','J2','J1B Data 1803293',PHX(4),X+20,Y+40,pins={'1':'CANH','2':'CANL','3':'J1708_A','4':'J1708_B'})
TEXT('1 A:15 CAN H\n2 A:16 CAN L\n3 A:17 J1708 +\n4 A:18 J1708 -',X+5,Y+62)

# ---------------- Analog ----------------
X,Y=20,225
RECT(X-5,Y-5,X+290,Y+100,'Gauges: MCP4728 DAC (air) + fuel sink')
R('R12','10k','+3V3','SDA_3V3',X+5,Y+20)
R('R13','10k','+3V3','SCL_3V3',X+15,Y+20)
P('Transistor_FET:BSS138','Q1','BSS138',SOT23,X+35,Y+30,pins={'1':'+3V3','2':'SDA_3V3','3':'SDA_5V'})
P('Transistor_FET:BSS138','Q2','BSS138',SOT23,X+35,Y+62,pins={'1':'+3V3','2':'SCL_3V3','3':'SCL_5V'})
R('R14','10k','+5V','SDA_5V',X+55,Y+20)
R('R15','10k','+5V','SCL_5V',X+65,Y+20)
P('Analog_DAC:MCP4728','U7','MCP4728-E/UN','Package_SO:MSOP-10_3x3mm_P0.5mm',X+100,Y+45,pins={'1':'+5V','10':'GND','2':'SCL_5V','3':'SDA_5V','4':'GND','5':'NC','6':'DAC_A','7':'DAC_B','8':'FUEL_SET','9':'NC'})
C('C14','100nF','+5V','GND',X+127,Y+20)
C('C15','1uF','+5V','GND',X+137,Y+20)
TEXT('VREF = VDD (~5.1 V): 4.89 V = 180 psi. LDAC tied low (address 0x60).',X+75,Y+78)
R('R16','1k','DAC_A','AIR_FRONT',X+150,Y+45)
R('R17','1k','DAC_B','AIR_REAR',X+160,Y+45)
P('Amplifier_Operational:MCP6002-xSN','U8','MCP6002-I/SN',SOIC8,X+200,Y+40,unit=1,pins={'3':'FUEL','2':'FUEL_SET','1':'FUEL_OPOUT'})
P('Amplifier_Operational:MCP6002-xSN','U8','MCP6002-I/SN',SOIC8,X+200,Y+80,unit=2,pins={'5':'GND','6':'OPB_FB','7':'OPB_FB'})
P('Amplifier_Operational:MCP6002-xSN','U8','MCP6002-I/SN',SOIC8,X+178,Y+80,unit=3,pins={'8':'+5V','4':'GND'})
C('C16','100nF','+5V','GND',X+163,Y+80)
R('R18','100','FUEL_OPOUT','FUEL_GATE',X+225,Y+40)
P('Transistor_FET:2N7002','Q3','2N7002LT1G',SOT23,X+250,Y+45,pins={'1':'FUEL_GATE','3':'FUEL','2':'SGND'})
C('C17','10nF','FUEL','SGND',X+272,Y+45)
TEXT('Fuel: B:3 on +in, DAC on -in (MOSFET inverts). Holds B:3 at FUEL_SET against the ~212 ohm pull-up (~20 mA).',X+150,Y+95)

# ---------------- Gauge terminal ----------------
X,Y=320,225
RECT(X-5,Y-5,X+65,Y+100,'Cluster gauges')
P('Connector_Generic:Conn_01x05','J3','J2 Gauges 1803303',PHX(5),X+20,Y+40,pins={'1':'SGND','2':'FUEL','3':'AIR_FRONT','4':'AIR_REAR','5':'GND'})
R('R19','0 star','SGND','GND',X+50,Y+40)
TEXT('1 B:1 sensor gnd\n2 B:3 fuel\n3 B:13 front air\n4 B:14 rear air\n5 C:3 seat belt (gnd = latched)',X+5,Y+68)

# ---------------- Key sense + stalk ----------------
X,Y=395,225
RECT(X-5,Y-5,X+185,Y+100,'Key sense + stalk passthrough')
R('R20','100k','KEY_RAW','KEY_SENSE',X+10,Y+30)
R('R21','22k','KEY_SENSE','GND',X+10,Y+58)
P('Device:D_Zener','D7','BZT52C3V3-7-F','Diode_SMD:D_SOD-123',X+30,Y+45,pins={'1':'KEY_SENSE','2':'GND'})
C('C18','100nF','KEY_SENSE','GND',X+47,Y+45)
TEXT('14.4 V -> 2.6 V at GPIO1',X+2,Y+82)
P('Device:Polyfuse','F2','MF-NSMF012-2','Fuse:Fuse_1206_3216Metric_Pad1.42x1.75mm_HandSolder',X+65,Y+30,pins={'1':'KEY_RAW','2':'STALK_COM'})
P('Connector_Generic:Conn_01x05','J6','Stalk board','Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical',X+88,Y+45,pins={'1':'STALK_COM','2':'STALK_K1','3':'STALK_K2','4':'STALK_K3','5':'STALK_K4'})
R('R22','1k 1206','STALK_K1','STALK_UP',X+112,Y+45,R1206)
R('R23','1k 1206','STALK_K2','STALK_DOWN',X+122,Y+45,R1206)
R('R24','1k 1206','STALK_K3','STALK_ESC',X+132,Y+45,R1206)
R('R25','1k 1206','STALK_K4','STALK_ENTER',X+142,Y+45,R1206)
P('Connector_Generic:Conn_01x04','J4','J3 Stalk 1803293',PHX(4),X+165,Y+45,pins={'1':'STALK_ENTER','2':'STALK_ESC','3':'STALK_UP','4':'STALK_DOWN'})
TEXT('J3: 1 A:4 Enter, 2 A:5 Esc, 3 A:6 Up, 4 A:7 Down',X+105,Y+82)

# ---------------- LED ----------------
X,Y=20,340
RECT(X-5,Y-5,X+140,Y+60,'Status LED (SKC6812RGBW-WS, on hand)')
R('R26','330','LED_DIO','LED_DIN',X+10,Y+30)
P('Device:D','D8','1N4148W-E3-08','Diode_SMD:D_SOD-123',X+42,Y+15,pins={'2':'+5V','1':'LED_VDD'})
P('LED:SK6812','D9','SKC6812RGBW-WS','LED_SMD:LED_SK6812_PLCC4_5.0x5.0mm_P3.2mm',X+70,Y+30,pins={'1':'GND','2':'LED_DIN','3':'LED_VDD','4':'NC'})
C('C19','100nF','LED_VDD','GND',X+97,Y+30)
s.flag('LED_VDD',g(X+115),g(Y+15))
TEXT('VDD ~4.4 V so 3.3 V data meets VIH = 0.7 VDD. RGBW: 32-bit GRBW frames. Check pin order vs OPSCO datasheet.',X,Y+52)

s.write(sys.argv[1],'VNL cluster driver board','2026-12-16','0.1')
import json; json.dump(s.conns,open(sys.argv[1]+'.conns.json','w'))
