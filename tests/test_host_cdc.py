import unittest
from host_cdc import SimulatedPort, TransportError, run, transact

class HostTests(unittest.TestCase):
    def test_simulated_read(self):
        d=run(SimulatedPort(),"simulation")
        self.assertEqual((d["chip_id"],d["temperature_C"]),("0x0117",24.0))
        self.assertEqual(d["source"],"simulation")
    def test_bad_vref_does_not_read_sensor(self):
        class BadRef(SimulatedPort):
            def write(self,raw):
                if b"read_tmp117" in raw:
                    raise AssertionError("Must not read")
                n=super().write(raw)
                if b"vref" in raw:
                    self.result["result"]["mv"]=5000
                return n
        with self.assertRaisesRegex(TransportError,"outside"):
            run(BadRef(),"test")
    def test_signed_temperature(self):
        class Cold(SimulatedPort):
            def write(self,raw):
                n=super().write(raw)
                if b'"register":0' in raw:
                    self.result["result"]["value"]=0xFF80
                return n
        self.assertEqual(run(Cold(),"test")["temperature_C"],-1.0)
    def test_timeout(self):
        class Timeout(SimulatedPort):
            def readline(self,size):
                return b""
        with self.assertRaisesRegex(TransportError,"timeout"):
            transact(Timeout(),"info")
    def test_wrong_id(self):
        class Invalid(SimulatedPort):
            def write(self,raw):
                n=super().write(raw)
                self.result["id"]=0
                return n
        with self.assertRaisesRegex(TransportError,"ID mismatch"):
            transact(Invalid(),"info")
