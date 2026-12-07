"""USB CDC JSON-lines read-only host prototype (serial transport needs pyserial)."""
import argparse
import itertools
import json
import sys

MAX_LINE = 512
REQUEST_IDS = itertools.count(1)

class TransportError(RuntimeError):
    pass

def transact(port, op, *args):
    req_id = next(REQUEST_IDS)
    request = {"v":1,"id":req_id,"op":op}
    if op == "read_tmp117":
        request["address"], request["register"] = args
    raw = (json.dumps(request,separators=(",",":"))+"\n").encode()
    if port.write(raw) != len(raw):
        raise TransportError("Incomplete serial write")
    line = port.readline(MAX_LINE+1)
    if not line:
        raise TransportError("Device did not reply before timeout")
    if len(line)>MAX_LINE or not line.endswith(b"\n"):
        raise TransportError("Overlong or incomplete reply")
    try:
        reply=json.loads(line)
    except (ValueError, UnicodeError) as exc:
        raise TransportError("Unreadable device reply") from exc
    if not isinstance(reply,dict) or type(reply.get("v")) is not int or reply["v"]!=1 or type(reply.get("id")) is not int or reply["id"]!=req_id:
        raise TransportError("Reply version or request ID mismatch")
    if reply.get("ok") is not True or not isinstance(reply.get("result"),dict):
        raise TransportError(f"Device error: {reply.get('error', 'unrecognized result')}")
    return reply["result"]

class SimulatedPort:
    mode = "simulation"

    def write(self, raw):
        req=json.loads(raw)
        self.result={"v":1,"id":req["id"],"ok":True}
        if req["op"]=="info":
            data={"device":"dot-bridge-simulator","protocol":1}
        elif req["op"]=="vref":
            data={"mv":3300,"valid":True,"target_powered_by_bridge":False}
        elif req["op"]=="read_tmp117" and req["address"]==0x48:
            value={0x0F:0x0117,0x00:0x0C00}.get(req["register"])
            if value is None:
                raise TransportError("Simulated unsupported register")
            data={"value":value}
        else:
            raise TransportError("Simulated unsupported operation")
        self.result["result"]=data
        return len(raw)

    def readline(self, size):
        return (json.dumps(self.result)+"\n").encode()[:size]

def run(port, source):
    info=transact(port,"info")
    if type(info.get("protocol")) is not int or info["protocol"]!=1:
        raise TransportError("Bridge does not report host protocol v1")
    vref=transact(port,"vref")
    mv=vref.get("mv")
    if vref.get("valid") is not True or vref.get("target_powered_by_bridge") is not False or type(mv) is not int or not (1700 <= mv <= 1900 or 3100 <= mv <= 3500):
        raise TransportError("Target reference missing, unsafe or outside the supported windows")
    device_id=transact(port,"read_tmp117",0x48,0x0F).get("value")
    if type(device_id) is not int or not 0<=device_id<=0xffff or device_id & 0xfff != 0x117:
        raise TransportError("TMP117 ID did not match; refusing temperature read")
    raw=transact(port,"read_tmp117",0x48,0x00).get("value")
    if type(raw) is not int or not 0<=raw<=0xffff:
        raise TransportError("Invalid temperature register data")
    signed=raw if raw<0x8000 else raw-0x10000
    return {"source":source,"device":info,"vref":vref,"chip_id":f"0x{device_id:04X}","temperature_C":signed/128}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--simulate",action="store_true")
    mode.add_argument("--port")
    a=p.parse_args()
    try:
        if a.simulate:
            result=run(SimulatedPort(),"simulation")
        else:
            import serial
            with serial.Serial(a.port,115200,timeout=2,write_timeout=2) as port:
                result=run(port,"serial transport (unverified hardware)")
        print(json.dumps(result,indent=2))
        return 0
    except (OSError, ImportError, TransportError) as exc:
        print(f"bridge: {exc}",file=sys.stderr)
        return 1

if __name__=="__main__":
    raise SystemExit(main())
