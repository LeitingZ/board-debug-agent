"""Copy with aht20.py and protocol.py to the RP2040 MicroPython root."""
import sys
import select
import machine
from aht20 import AHT20
from protocol import respond, MAX_LINE


def serve():
    # GP4/GP5 refer to GPIO labels, not physical header pin numbers.
    bus = machine.I2C(0, sda=machine.Pin(4), scl=machine.Pin(5), freq=100000)
    sensor = AHT20(bus)
    poller = select.poll()
    poller.register(sys.stdin, select.POLLIN)
    line = ''
    overflow = False
    while True:
        if not poller.poll(100):
            continue
        char = sys.stdin.read(1)
        if not char:
            continue
        if char == '\n':
            if overflow:
                sys.stdout.write('{"v":1,"id":0,"ok":false,"error":"request_too_long"}\n')
            elif line.strip():
                sys.stdout.write(respond(line, sensor))
            line = ''
            overflow = False
        elif not overflow:
            line += char
            if len(line.encode('utf-8')) > MAX_LINE:
                overflow = True
                line = ''


if __name__ == '__main__':
    serve()
