"""Read AHT20 via USB, or run the same protocol against a labelled simulator."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time

from host_cdc import transact, TransportError


class SimulatedEnvironmentPort:
    def __init__(self, fault=None):
        from firmware.aht20 import AHT20
        self.sensor = AHT20(FakeI2C(fault), FakeClock())
        self.result = b''

    def write(self, raw):
        from firmware.protocol import respond
        self.result = respond(raw.decode('utf-8'), self.sensor).encode('utf-8')
        return len(raw)

    def readline(self, size):
        return self.result[:size]


class FakeClock:
    def __init__(self):
        self.now = 0

    def sleep_ms(self, ms):
        self.now += ms

    def ticks_ms(self):
        return self.now

    def ticks_diff(self, now, start):
        return now - start


class FakeI2C:
    """Fixed 25 C / 50% fixture; exercises driver command and CRC processing."""
    def __init__(self, fault=None):
        self.fault = fault

    def writeto(self, address, data):
        if self.fault == 'disconnected':
            raise OSError('fixture disconnected')
        if address != 0x38 or data not in (b'\x71', b'\xac\x33\x00', b'\xbe\x08\x00'):
            raise ValueError('unexpected fixture command')

    def readfrom(self, address, length):
        from firmware.aht20 import crc8
        if length == 1:
            return b'\x00' if self.fault == 'uncalibrated' else b'\x08'
        # RH=0x80000, T=0x60000; CAL enable=1, reserved bit 4=0.
        frame = bytearray(b'\x08\x80\x00\x06\x00\x00')
        if self.fault == 'busy':
            frame[0] |= 0x80
        frame.append(crc8(frame))
        if self.fault == 'crc':
            frame[-1] ^= 1
        return bytes(frame)


@contextmanager
def connection(simulate=False, port=None, fault=None):
    if simulate:
        yield SimulatedEnvironmentPort(fault)
    else:
        if not port:
            raise ValueError('Specify --port or --simulate')
        import serial
        with serial.Serial(port, 115200, timeout=2, write_timeout=2) as device:
            time.sleep(0.3)
            device.reset_input_buffer()
            yield device


def read_environment(port, source):
    info = transact(port, 'info')
    if info.get('protocol') != 1 or 'read_aht20' not in info.get('capabilities', []):
        raise TransportError('Device does not support read_aht20')
    data = transact(port, 'read_aht20')
    for name, low, high in [('temperature_C', -50, 150), ('humidity_pct', 0, 100)]:
        value = data.get(name)
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
            raise TransportError('Invalid ' + name)
    if data.get('crc_ok') is not True or data.get('sensor') != 'AHT20' or data.get('address') != 0x38:
        raise TransportError('Invalid sensor identity or CRC result')
    return {'source': source, 'timestamp': datetime.now(timezone.utc).isoformat(),
            'device': info, 'measurement': data}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--simulate', action='store_true')
    mode.add_argument('--port')
    parser.add_argument('--count', type=int, default=1)
    parser.add_argument('--interval', type=float, default=2)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--fault', choices=['disconnected', 'crc', 'busy', 'uncalibrated'])
    args = parser.parse_args()
    if not 1 <= args.count <= 1000 or not math.isfinite(args.interval) or args.interval < 1:
        parser.error('count must be 1..1000 and interval >= 1 second')
    if args.fault and not args.simulate:
        parser.error('--fault requires --simulate')
    report = {'source': 'simulation' if args.simulate else 'serial', 'samples': [], 'ok': False}
    try:
        with connection(args.simulate, args.port, args.fault) as port:
            for index in range(args.count):
                sample = read_environment(port, report['source'])
                report['samples'].append(sample)
                print(json.dumps(sample, ensure_ascii=False))
                if index + 1 < args.count:
                    time.sleep(args.interval)
        report['ok'] = True
    except (OSError, ImportError, ValueError, TransportError) as exc:
        report['error'] = str(exc)
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))
    finally:
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
