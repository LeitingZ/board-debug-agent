import unittest

from client_tasks import plan_task, summarize


class ClientTaskTests(unittest.TestCase):
    def test_explicit_count_and_interval(self):
        self.assertEqual(plan_task('检查传感器，每隔2秒采样10次')['count'], 10)
        self.assertEqual(plan_task('读取温度，每3秒采集4次')['interval_s'], 3)

    def test_current_read_is_single(self):
        self.assertEqual(plan_task('读取当前温湿度')['count'], 1)

    def test_unsupported_task_is_clear(self):
        with self.assertRaisesRegex(ValueError, '支持'):
            plan_task('驱动 CAN 电机')

    def test_bounds(self):
        for text in ['读取温度0次', '读取湿度1001次', '每隔0秒读取温度', '读取温度-1次', '读取温度1.5次', '读取温度持续一分钟']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                plan_task(text)

    def test_incomplete_and_cancelled_tasks(self):
        self.assertFalse(summarize([], 2)['completed'])
        self.assertFalse(summarize([], 2, cancelled=True)['completed'])
        sample = {'source': 'simulation', 'measurement': {'temperature_C': 25, 'humidity_pct': 50}}
        self.assertTrue(summarize([sample], 1)['completed'])
        self.assertFalse(summarize([sample], 1, error='crc_mismatch')['completed'])
