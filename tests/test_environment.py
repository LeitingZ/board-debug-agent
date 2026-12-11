import json
import io
import unittest
from unittest.mock import patch

from agent import execute_tool, OfflineModel, run_agent, ModelError, APIModel
from environment import FakeClock, FakeI2C, SimulatedEnvironmentPort, read_environment
from firmware.aht20 import AHT20, SensorError, crc8, decode_frame
from firmware.protocol import respond
from host_cdc import TransportError


class EnvironmentTests(unittest.TestCase):
    def test_known_crc_vector(self):
        self.assertEqual(crc8(b'123456789'), 0xF7)

    def test_fixed_frame(self):
        result = read_environment(SimulatedEnvironmentPort(), 'simulation')
        self.assertEqual(result['source'], 'simulation')
        data = result['measurement']
        self.assertEqual((data['temperature_C'], data['humidity_pct']), (25.0, 50.0))
        self.assertTrue(data['crc_ok'])
        self.assertEqual(data['status_hex'], '0x08')

    def test_calibrated_status_without_reserved_bit(self):
        for status in (0x08, 0x0C, 0x18, 0x1C):
            raw = bytes([status, 0x80, 0, 6, 0, 0])
            with self.subTest(status=status):
                self.assertEqual(decode_frame(raw + bytes([crc8(raw)]))['temperature_C'], 25)

    def test_initializes_uncalibrated_sensor(self):
        class NeedsInitialization(FakeI2C):
            def __init__(self):
                super().__init__()
                self.ready = False
                self.commands = []

            def writeto(self, address, data):
                self.commands.append(data)
                if data == b'\xbe\x08\x00':
                    self.ready = True
                return super().writeto(address, data)

            def readfrom(self, address, length):
                if length == 1:
                    return b'\x08' if self.ready else b'\x00'
                return super().readfrom(address, length)

        bus = NeedsInitialization()
        sensor = AHT20(bus, FakeClock())
        self.assertEqual(sensor.read()['temperature_C'], 25)
        self.assertEqual(bus.commands.count(b'\xbe\x08\x00'), 1)
        sensor.read()
        self.assertEqual(bus.commands.count(b'\xbe\x08\x00'), 1)

    def test_reserved_bit_does_not_substitute_for_calibration(self):
        raw = bytes([0x10, 0x80, 0, 6, 0, 0])
        with self.assertRaisesRegex(SensorError, 'calibration_required_status_0x10'):
            decode_frame(raw + bytes([crc8(raw)]))

    def test_negative_temperature_and_shared_nibble(self):
        humidity, temperature = 0xABCDE, 0x30000
        raw = bytes([0x18, humidity >> 12, (humidity >> 4) & 255,
                     ((humidity & 15) << 4) | (temperature >> 16), 0, 0])
        result = decode_frame(raw + bytes([crc8(raw)]))
        self.assertEqual(result['temperature_C'], -12.5)
        self.assertEqual(result['humidity_pct'], round(humidity / 1048576 * 100, 3))

    def test_faults_reach_host(self):
        for fault, message in [('crc', 'crc_mismatch'), ('busy', 'measurement_timeout'),
                               ('disconnected', 'i2c_io_error'), ('uncalibrated', 'calibration_required')]:
            with self.subTest(fault=fault), self.assertRaisesRegex(TransportError, message):
                read_environment(SimulatedEnvironmentPort(fault), 'simulation')

    def test_reconnect_same_driver(self):
        bus = FakeI2C('disconnected')
        sensor = AHT20(bus, FakeClock())
        with self.assertRaises(OSError):
            sensor.read()
        bus.fault = None
        self.assertEqual(sensor.read()['temperature_C'], 25)

    def test_short_frame(self):
        with self.assertRaisesRegex(SensorError, 'short_frame'):
            decode_frame(b'\x18')

    def test_protocol_rejects_bad_requests(self):
        sensor = AHT20(FakeI2C(), FakeClock())
        for line in ['{', '[]', '{"v":true,"id":1,"op":"info"}',
                     '{"v":1,"id":true,"op":"info"}',
                     '{"v":1,"id":1,"op":"write"}',
                     '{"v":1,"id":1,"op":"info","extra":1}', ' ' * 513]:
            with self.subTest(line=line):
                self.assertFalse(json.loads(respond(line, sensor))['ok'])
        good = json.loads(respond('{"v":1,"id":42,"op":"info"}', sensor))
        self.assertEqual(good['id'], 42)
        self.assertFalse(good['result']['voltage_measured'])

    def test_agent_round_trip(self):
        trace = []
        answer = run_agent('读取当前温湿度', OfflineModel(),
                           lambda: read_environment(SimulatedEnvironmentPort(), 'simulation'), trace)
        self.assertIn('25.0', answer)
        self.assertIn('simulation', answer)
        self.assertEqual(len(trace), 1)
        self.assertTrue(trace[0]['result']['ok'])

    def test_agent_error_feedback(self):
        trace = []
        answer = run_agent('读取温湿度', OfflineModel(),
                           lambda: read_environment(SimulatedEnvironmentPort('crc'), 'simulation'), trace)
        self.assertIn('crc_mismatch', answer)
        self.assertFalse(trace[0]['result']['ok'])

    def test_tools_do_not_execute_unknown_functions(self):
        def forbidden():
            self.fail('Unexpected tool execution')
        for name, args in [('shell', '{}'), ('read_environment', '{'),
                           ('read_environment', '{"port":"COM3"}')]:
            call = {'type': 'function', 'function': {'name': name, 'arguments': args}}
            self.assertFalse(execute_tool(call, forbidden)['ok'])

    def test_repeated_model_calls_are_bounded(self):
        class Loop:
            def __call__(self, messages):
                return {'role': 'assistant', 'tool_calls': [{
                    'type': 'function', 'id': str(len(messages)),
                    'function': {'name': 'read_environment', 'arguments': '{}'}}]}
        with self.assertRaisesRegex(ModelError, 'limit'):
            run_agent('读取', Loop(), lambda: {}, [])

    def test_live_api_message_exchange_with_mock_http(self):
        fixture = OfflineModel()
        requests = []

        def http(request, timeout):
            payload = json.loads(request.data)
            requests.append(payload)
            self.assertEqual(payload['model'], 'test-model')
            self.assertEqual(payload['tools'][0]['function']['name'], 'read_environment')
            message = fixture(payload['messages'])
            return io.StringIO(json.dumps({'choices': [{'message': message}]}))

        with patch('agent.urllib.request.urlopen', side_effect=http):
            trace = []
            answer = run_agent('读取温湿度', APIModel('test-model', 'fixture-key'),
                               lambda: read_environment(SimulatedEnvironmentPort(), 'simulation'), trace,
                               project_context={'connector': 'J1', 'signal': 'SDA'})
        self.assertEqual(len(requests), 2)
        self.assertIn('J1', requests[0]['messages'][1]['content'])
        self.assertEqual(requests[1]['messages'][-1]['role'], 'tool')
        self.assertIn('25.0', answer)

    def test_malformed_model_call_fails_before_execution(self):
        with self.assertRaisesRegex(ModelError, 'Invalid tool call'):
            run_agent('读取', lambda messages: {'role': 'assistant', 'tool_calls': ['invalid']},
                      lambda: self.fail('Unexpected read'), [])


if __name__ == '__main__':
    unittest.main()
