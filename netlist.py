"""Read an EDA netlist; report a proposed, never applied, I2C wiring map."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ALIASES = {
    "GND": {"GND", "VSS", "DGND"},
    "VTref": {"VTREF", "VREF", "VDD", "3V3", "+3V3", "1V8", "+1V8"},
    "SDA": {"SDA", "I2C_SDA", "I2C0_SDA"},
    "SCL": {"SCL", "I2C_SCL", "I2C0_SCL"},
}
TERMINAL = {"GND": 1, "VTref": 2, "SDA": 3, "SCL": 4}

def xml_netlist(text):
    root = ET.fromstring(text)
    if root.tag != "export" or root.find("nets") is None:
        raise ValueError("Not a KiCad XML schematic netlist")
    refs = {c.attrib["ref"].upper() for c in root.findall("./components/comp")}
    lines = [(n.attrib["name"], [(p.attrib["ref"], p.attrib["pin"]) for p in n.findall("node")])
             for n in root.findall("./nets/net")]
    return refs, lines

def allegro_netlist(text):
    blocks = re.split(r"(?m)^\s*(\$[A-Z_]+)\s*$", text)
    sections = dict(zip(blocks[1::2], blocks[2::2]))
    if not {"$PACKAGES", "$NETS", "$END"} <= sections.keys():
        raise ValueError("Expected Allegro $PACKAGES, $NETS and $END sections")
    refs = set()
    for m in re.finditer(r";\s*([A-Za-z0-9_#.,\s-]+?)(?=^\s*!|\Z)", sections["$PACKAGES"], re.M):
        refs.update(re.findall(r"[\w#.-]+", m.group(1).upper()))
    rows = []
    for line in sections["$NETS"].splitlines():
        if not line.strip():
            continue
        if ";" in line:
            name, atoms = line.split(";",1)
            name = name.strip().strip("'\042")
            if not name:
                raise ValueError("Empty Allegro net name")
            rows.append((name, []))
        elif rows:
            atoms = line
        else:
            raise ValueError("Unexpected Allegro continuation before first net")
        for atom in re.split(r"[\s,]+", atoms.strip()):
            if not atom:
                continue
            if not re.fullmatch(r"[\w#-]+\.[\w#-]+", atom):
                raise ValueError(f"Unsupported Allegro pin token: {atom}")
            ref, pin = atom.split(".")
            rows[-1][1].append((ref, pin))
    return refs, rows

def wiring(ref, refs, rows):
    ref = ref.upper()
    pin_nets = defaultdict(set)
    for name, nodes in rows:
        for r, pin in nodes:
            if r.upper() == ref:
                pin_nets[pin].add(name)
    if not pin_nets and ref not in refs:
        raise ValueError(f"Connector reference not found: {ref}")
    signals = defaultdict(list)
    entries=[]
    for pin in sorted(pin_nets,key=lambda p:(not p.isdecimal(), int(p) if p.isdecimal() else p)):
        nets = sorted(pin_nets[pin])
        signal = None
        if len(nets) == 1:
            name = nets[0].split("/")[-1].upper()
            signal = next((k for k,v in ALIASES.items() if name in v),None)
        entry = {"pin":pin,"nets":nets,"signal":signal,"reader_terminal":None,
                 "issue":None if signal else ("multiple nets" if len(nets)>1 else "unrecognized or unconnected net")}
        if signal:
            signals[signal].append(entry)
        entries.append(entry)
    missing=[]
    for sig, terminal in TERMINAL.items():
        claimed=signals[sig]
        if not claimed:
            missing.append(sig)
        elif len(claimed)>1:
            for entry in claimed:
                entry["issue"]="duplicate signal on connector"
        else:
            claimed[0]["reader_terminal"]=f"J1.{terminal}"
    status = "review_required" if missing or any(e["issue"] for e in entries) else "mapped"
    return {"connector":ref,"scope":"pins listed in export only; verify physical pinout and target voltage",
            "status":status,"pins":entries,"missing_signals":missing}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("file",type=Path)
    p.add_argument("--connector",required=True)
    p.add_argument("--format",choices=["kicadxml","allegro"])
    v=p.parse_args(argv)
    mode=v.format or {".xml":"kicadxml",".tel":"allegro"}.get(v.file.suffix.lower())
    try:
        if not mode:
            raise ValueError("Unsupported file extension; select Allegro (.tel) or KiCad XML (.xml)")
        text=v.file.read_text(encoding="utf-8-sig")
        refs, rows=(xml_netlist if mode=="kicadxml" else allegro_netlist)(text)
        result=wiring(v.connector,refs,rows)
        print(json.dumps(result,indent=2,ensure_ascii=False))
        return 0 if result["status"]=="mapped" else 2
    except (OSError,ValueError,KeyError,ET.ParseError) as e:
        print(f"netlist: {e}",file=sys.stderr)
        return 1
if __name__=="__main__":
    raise SystemExit(main())
