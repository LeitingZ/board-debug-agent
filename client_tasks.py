"""Bounded, explicit temperature sampling tasks for the local client mode."""
import math
import re


def plan_task(text, count=10, interval=2.0):
    if not any(word in text.lower() for word in ('温度', '湿度', '温湿度', '传感器', 'aht20')):
        raise ValueError('当前本地任务支持 AHT20 温湿度读取和通信检查。请描述要读取或检查的内容。')
    if any(word in text for word in ('持续', '分钟', '小时')):
        raise ValueError('本地任务请使用“每隔2秒采样10次”描述次数和间隔，持续时长任务尚待支持。')
    times = re.search(r'(?<![\d.])([+-]?\d+(?:\.\d+)?)\s*次', text)
    spacing = re.search(r'每(?:隔)?\s*([+-]?\d+(?:\.\d+)?)\s*秒', text)
    if times:
        number = float(times.group(1))
        if not number.is_integer():
            raise ValueError('采样次数应为整数。')
        count = int(number)
    if spacing:
        interval = float(spacing.group(1))
    if not times and any(word in text for word in ('当前', '现在', '单次')):
        count = 1
    if not 1 <= count <= 1000 or not math.isfinite(interval) or not 1 <= interval <= 3600:
        raise ValueError('采样次数应为 1～1000，每次间隔应为 1～3600 秒。')
    return {'question': text, 'count': count, 'interval_s': interval}


def summarize(samples, expected, cancelled=False, error=None):
    complete = len(samples) == expected and not cancelled and not error
    result = {'completed': complete, 'cancelled': cancelled,
              'requested_samples': expected, 'received_samples': len(samples), 'error': error}
    if samples:
        temperatures = [r['measurement']['temperature_C'] for r in samples]
        humidity = [r['measurement']['humidity_pct'] for r in samples]
        result.update(source=samples[0]['source'],
                      temperature_min_C=min(temperatures), temperature_max_C=max(temperatures),
                      humidity_min_pct=min(humidity), humidity_max_pct=max(humidity))
    return result
