"""AHT20 command driver, shared by MicroPython firmware and desktop tests."""
import time


class SensorError(Exception):
    pass


def crc8(data):
    crc = 0xFF
    for value in data:
        crc ^= value
        for _ in range(8):
            crc = ((crc << 1) ^ (0x31 if crc & 0x80 else 0)) & 0xFF
    return crc


def decode_frame(frame):
    if len(frame) != 7:
        raise SensorError('short_frame')
    if crc8(frame[:6]) != frame[6]:
        raise SensorError('crc_mismatch')
    if frame[0] & 0x80:
        raise SensorError('sensor_busy')
    # CAL enable is bit 3. Bit 4 is reserved in common AHT20 revisions.
    if not frame[0] & 0x08:
        raise SensorError('calibration_required_status_0x%02x' % frame[0])
    humidity = (frame[1] << 12) | (frame[2] << 4) | (frame[3] >> 4)
    temperature = ((frame[3] & 15) << 16) | (frame[4] << 8) | frame[5]
    return {
        'sensor': 'AHT20', 'address': 0x38,
        'temperature_C': round(temperature * 200 / 1048576 - 50, 3),
        'humidity_pct': round(humidity * 100 / 1048576, 3),
        'crc_ok': True, 'raw_hex': ''.join('%02x' % b for b in frame),
        'status_hex': '0x%02x' % frame[0],
    }


class Clock:
    def sleep_ms(self, ms):
        time.sleep_ms(ms)

    def ticks_ms(self):
        return time.ticks_ms()

    def ticks_diff(self, now, start):
        return time.ticks_diff(now, start)


class AHT20:
    def __init__(self, bus, clock=None):
        self.bus = bus
        self.clock = clock or Clock()
        self.clock.sleep_ms(100)

    def status(self):
        self.bus.writeto(0x38, b'\x71')
        status = self.bus.readfrom(0x38, 1)
        if len(status) != 1:
            raise SensorError('short_status')
        return status[0]

    def read(self):
        status = self.status()
        if status & 0x80:
            raise SensorError('sensor_busy')
        if not status & 0x08:
            # AHT20 V1.2 initialization command, only when CAL enable is clear.
            self.bus.writeto(0x38, b'\xbe\x08\x00')
            self.clock.sleep_ms(20)
            status = self.status()
            if status & 0x80:
                raise SensorError('sensor_busy_after_initialization')
            if not status & 0x08:
                raise SensorError('calibration_required_status_0x%02x' % status)
        self.clock.sleep_ms(10)
        self.bus.writeto(0x38, b'\xac\x33\x00')
        started = self.clock.ticks_ms()
        self.clock.sleep_ms(80)
        while True:
            frame = self.bus.readfrom(0x38, 7)
            if len(frame) != 7:
                raise SensorError('short_frame')
            if not frame[0] & 0x80:
                return decode_frame(frame)
            if self.clock.ticks_diff(self.clock.ticks_ms(), started) >= 500:
                raise SensorError('measurement_timeout')
            self.clock.sleep_ms(10)
