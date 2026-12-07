"""USB JSON-lines v1, restricted to board information and AHT20 reads."""
import json
try:
    from aht20 import SensorError
except ImportError:
    from firmware.aht20 import SensorError

MAX_LINE = 512


def respond(line, sensor):
    reply = {'v': 1, 'id': 0, 'ok': False}
    try:
        if len(line.encode('utf-8')) > MAX_LINE:
            raise ValueError('request_too_long')
        request = json.loads(line)
        if not isinstance(request, dict):
            raise ValueError('invalid_request')
        req_id = request.get('id')
        if type(req_id) is not int or not 1 <= req_id <= 2147483647:
            raise ValueError('invalid_id')
        reply['id'] = req_id
        if type(request.get('v')) is not int or request['v'] != 1:
            raise ValueError('unsupported_version')
        if set(request) != {'v', 'id', 'op'}:
            raise ValueError('unexpected_fields')
        if request['op'] == 'info':
            data = {
                'device': 'rp2040-zero-aht20', 'protocol': 1,
                'capabilities': ['read_aht20'], 'sda_gp': 4, 'scl_gp': 5,
                'power_mode': 'board_3v3_demo', 'voltage_measured': False,
            }
        elif request['op'] == 'read_aht20':
            data = sensor.read()
        else:
            raise ValueError('unsupported_operation')
        reply.update(ok=True, result=data)
    except (ValueError, SensorError) as exc:
        reply['error'] = str(exc)
    except OSError:
        reply['error'] = 'i2c_io_error'
    return json.dumps(reply) + '\n'
