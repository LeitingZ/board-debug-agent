import json
import pathlib
import subprocess
import sys
import unittest

from netlist import allegro_netlist, wiring

ROOT=pathlib.Path(__file__).resolve().parents[1]
def cli(name,ref="J1"):
    return subprocess.run([sys.executable,"netlist.py",name,"--connector",ref],
                          cwd=ROOT,capture_output=True,text=True)
def pins(result):
    return {entry["pin"]:entry["signal"] for entry in result["pins"]}

class NetlistTests(unittest.TestCase):
    def test_exported_swap(self):
        for ext in ("tel","xml"):
            before=cli(f"fixtures/tmp117-before.{ext}")
            after=cli(f"fixtures/tmp117-after.{ext}")
            self.assertEqual([before.returncode,after.returncode],[0,0])
            self.assertEqual(pins(json.loads(before.stdout)),{"1":"GND","2":"VTref","3":"SDA","4":"SCL"})
            self.assertEqual(pins(json.loads(after.stdout)),{"1":"GND","2":"VTref","3":"SCL","4":"SDA"})
    def test_unknown_connector(self):
        result=cli("fixtures/tmp117-before.tel","J404")
        self.assertEqual(result.returncode,1)
        self.assertIn("Connector reference not found: J404",result.stderr)
    def test_unknown_net_not_assigned(self):
        result=wiring("J1",{"J1"},[("BUS_UNKNOWN",[("J1","1")])])
        self.assertEqual(result["status"],"review_required")
        self.assertIsNone(result["pins"][0]["reader_terminal"])
    def test_double_assignment_refused(self):
        result=wiring("J1",{"J1"},[("SDA",[("J1","1"),("J1","2")]),("SCL",[("J1","1")])])
        self.assertIsNone(result["pins"][0]["signal"])
        result=wiring("J1",{"J1"},[("SDA",[("J1","1"),("J1","2")])])
        self.assertTrue(all(e["reader_terminal"] is None for e in result["pins"]))
    def test_reject_unknown_allegro_pin_syntax(self):
        with self.assertRaisesRegex(ValueError,"Unsupported Allegro pin token"):
            allegro_netlist("$PACKAGES\n! x ; J1\n$NETS\nSDA; J1-1\n$END\n")

if __name__=="__main__":
    unittest.main()
