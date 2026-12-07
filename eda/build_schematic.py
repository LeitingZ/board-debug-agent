"""Generate reproducible, editable KiCad 10 schematics with embedded symbols."""
import json
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
NS = uuid.UUID("864ec8dc-35ec-4737-8fd3-002e2acbc9ad")
def uid(name):
    return str(uuid.uuid5(NS, name))
def q(s):
    return json.dumps(s, ensure_ascii=False)
def prop(key, text, x, y):
    return f'(property "{key}" {q(text)} (at {x} {y} 0) (effects (font (size 1.27 1.27))))'
def symbol_lib(name, ref, value, pins, foot):
    bottom = -2.54 * (len(pins)-1) - 2.54
    p = []
    for i,(num,label,kind) in enumerate(pins):
        p.append(f'(pin {kind} line (at -7.62 {-2.54*i:.2f} 0) (length 2.54) (name {q(label)} (effects (font (size 0.9 0.9)))) (number {q(num)} (effects (font (size 0.9 0.9)))))')
    return f'''(symbol "Bridge:{name}" (pin_names (offset 0.6)) (in_bom yes) (on_board yes)
    {prop("Reference", ref,0,5.08)} {prop("Value",value,0,2.54)} {prop("Footprint",foot,0,0)}
    (symbol "{name}_0_1" (rectangle (start -5.08 1.27) (end 8.89 {bottom:.2f}) (stroke (width 0.25) (type default)) (fill (type background))))
    (symbol "{name}_1_1" {" ".join(p)}))'''
U = ("TMP117", "U", "TMP117AIDRVR", [("1","SCL","input"),("2","GND","power_in"),("3","ALERT","open_collector"),("4","ADD0","input"),("5","V+","power_in"),("6","SDA","bidirectional"),("7","EP","passive")], "Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm")
J = ("Header", "J", "I2C_TARGET", [(str(i),"P"+str(i),"passive") for i in range(1,5)], "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical")
R = ("Pullup", "R", "4.7k", [("1","1","passive"),("2","2","passive")], "Resistor_SMD:R_0603_1608Metric")
C = ("Decoupling", "C", "100nF", R[3], "Capacitor_SMD:C_0603_1608Metric")
def build(variant, header):
    root = uid(variant)
    elems=[]
    def place(lib, ref, x, y, nets):
        name, _, value, pins, foot = lib
        elems.append(f'''(symbol (lib_id "Bridge:{name}") (at {x} {y} 0) (unit 1) (in_bom yes) (on_board yes) (dnp no)
         (uuid "{uid(variant+ref)}") {prop("Reference", ref,x,y-5.08)} {prop("Value",value,x,y-2.54)} {prop("Footprint",foot,x,y)}
         (instances (project "{variant}" (path "/{root}" (reference "{ref}") (unit 1)))))''')
        for i,net in enumerate(nets):
            py=y+i*2.54; px=x-7.62; ex=x-19.05
            k=variant+ref+str(i)
            if net is None:
                elems.append(f'(no_connect (at {px:.2f} {py:.2f}) (uuid "{uid(k)}"))')
            else:
                elems.append(f'(wire (pts (xy {ex:.2f} {py:.2f}) (xy {px:.2f} {py:.2f})) (stroke (width 0) (type default)) (uuid "{uid(k+"w")}"))')
                elems.append(f'(label "{net}" (at {ex:.2f} {py:.2f} 0) (effects (font (size 1.27 1.27)) (justify left bottom)) (uuid "{uid(k+"l")}"))')
    place(U,"U1",101.60,55.88,["SCL","GND",None,"GND","VDD","SDA",None])
    place(J,"J1",55.88,55.88,header)
    place(R,"R1",60.96,93.98,["VDD","SDA"])
    place(R,"R2",101.60,93.98,["VDD","SCL"])
    place(C,"C1",142.24,93.98,["VDD","GND"])
    text = f'''(kicad_sch (version 20250114) (generator "eeschema") (uuid "{root}") (paper "A4")
    (title_block (title "USB-C Bridge TMP117 target - {variant}") (comment 1 "Logic and connector regression; not an ERC/PCB release"))
    (lib_symbols {" ".join(symbol_lib(*x) for x in (U,J,R,C))})
    {" ".join(elems)}
    (sheet_instances (path "/" (page "1"))))\n'''
    (HERE/f"{variant}.kicad_sch").write_text(text,encoding="utf-8")
if __name__=="__main__":
    build("tmp117-before", ["GND","VDD","SDA","SCL"])
    build("tmp117-after", ["GND","VDD","SCL","SDA"])
