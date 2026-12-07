"""Local simulation of an AI-controlled I²C bridge."""
import json
from dataclasses import dataclass
from secrets import token_urlsafe


@dataclass(frozen=True)
class PendingWrite:
    token: str
    register: int
    before: int
    after: int


class SimulatedSensor:
    def __init__(self):
        self.config = 0

    def read(self, register):
        if register == 0:
            return 0xA5
        if register == 1:
            return self.config
        if register == 2:
            return 24 if self.config & 1 else None
        raise ValueError("Unknown register")

    def write_config(self, value):
        self.config = value


class Bridge:
    def __init__(self, sensor):
        self.sensor = sensor
        self.pending = None

    def read(self, register):
        if type(register) is not int:
            raise ValueError("Register must be an integer")
        return {"register": register, "value": self.sensor.read(register)}

    def preview(self, register, value):
        if type(register) is not int or register != 1:
            raise ValueError("Only the configuration register is writable")
        if type(value) is not int or value not in (0, 1):
            raise ValueError("Configuration must be 0 or 1")
        self.pending = PendingWrite(token_urlsafe(12), register,
                                    self.sensor.read(register), value)
        return self.pending

    def confirm_local(self, token):
        pending = self.pending
        if pending is None or pending.token != token:
            raise ValueError("Invalid or consumed confirmation token")
        self.pending = None
        if self.sensor.read(pending.register) != pending.before:
            raise ValueError("Register changed. Generate a fresh preview.")
        self.sensor.write_config(pending.after)
        result = self.read(pending.register)
        if result["value"] != pending.after:
            raise RuntimeError("Write readback mismatch")
        return result


def demo():
    bridge = Bridge(SimulatedSensor())
    print(json.dumps({"chip_id": bridge.read(0), "temperature_before": bridge.read(2)}))
    pending = bridge.preview(1, 1)
    print(f"Config register 0x01: {pending.before} -> {pending.after}")
    if input("Type APPLY to confirm on this terminal: ") != "APPLY":
        print("Cancelled")
        return
    print(json.dumps({"readback": bridge.confirm_local(pending.token),
                      "temperature_after": bridge.read(2)}))


if __name__ == "__main__":
    demo()
