"""Install the AHT20 firmware on a locally connected MicroPython RP2040."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox
import uuid
import zipfile

from mpremote.transport_serial import SerialTransport
from serial.tools import list_ports
from environment import connection, read_environment

FIRMWARE = ('aht20.py', 'protocol.py', 'main.py')


def install(transport, files, backup_dir, log):
    """Stage and verify all files, then commit main.py last. Restore on failure."""
    existing = json.loads(transport.exec("import os, json; print(json.dumps(os.listdir('/')))"))
    previous = {name: transport.fs_readfile('/' + name) for name in FIRMWARE if name in existing}
    if previous:
        backup_dir.mkdir(parents=True, exist_ok=True)
        archive = backup_dir / ('firmware-' + uuid.uuid4().hex + '.zip')
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
            for name, data in previous.items():
                z.writestr(name, data)
        log('现有程序已备份到 ' + str(archive))
    prefix = '/.bda-' + uuid.uuid4().hex[:10] + '-'
    staged = []
    try:
        for name in FIRMWARE:
            temporary = prefix + name
            staged.append(temporary)
            transport.fs_writefile(temporary, files[name])
            if transport.fs_readfile(temporary) != files[name]:
                raise RuntimeError('文件校验失败：' + name)
            log('已传输并核对 ' + name)
        for name, temporary in zip(FIRMWARE, staged):
            transport.exec('import os; os.rename(%r, %r)' % (temporary, '/' + name))
    except Exception as failure:
        rollback_errors = []
        for name in reversed(FIRMWARE):
            try:
                if name in previous:
                    transport.fs_writefile('/' + name, previous[name])
                elif transport.fs_exists('/' + name):
                    transport.fs_rmfile('/' + name)
            except Exception as exc:
                rollback_errors.append(str(exc))
        if rollback_errors:
            raise RuntimeError('写入中断，自动恢复未全部完成，请保留备份并重试：' + '; '.join(rollback_errors)) from failure
        raise
    finally:
        for temporary in staged:
            try:
                transport.fs_rmfile(temporary)
            except Exception:
                pass


def work(port_name, log):
    ports = list(list_ports.comports())
    selected = next((p for p in ports if p.device == port_name), None)
    if not selected:
        raise RuntimeError('串口已断开，请刷新后重新选择。')
    serial_number = selected.serial_number
    data_dir = Path(os.getenv('LOCALAPPDATA') or Path.home()) / 'BoardDebugAgent'
    files = {name: (Path(__file__).parent / 'firmware' / name).read_bytes() for name in FIRMWARE}
    transport = None
    try:
        log('正在连接 ' + port_name + '，请保持 USB 连接。')
        transport = SerialTransport(port_name, timeout=2)
        transport.enter_raw_repl()
        identity = json.loads(transport.exec("import sys, os, json; print(json.dumps({'runtime':sys.implementation.name,'machine':os.uname().machine}))"))
        if identity.get('runtime') != 'micropython' or 'RP2040' not in identity.get('machine', ''):
            raise RuntimeError('所选设备未报告 MicroPython RP2040，已停止写入。')
        log('已确认 ' + identity['machine'])
        addresses = json.loads(transport.exec("from machine import I2C, Pin; import json; print(json.dumps(I2C(0,sda=Pin(4),scl=Pin(5),freq=100000).scan()))"))
        log('I²C 扫描结果：' + ', '.join(hex(a) for a in addresses))
        if 0x38 not in addresses:
            raise RuntimeError('没有找到 AHT20（0x38）。请断电后核对 VDD→3V3、GND→GND、SDA→4、SCL→5。')
        status = json.loads(transport.exec("_i2c=I2C(0,sda=Pin(4),scl=Pin(5),freq=100000); _i2c.writeto(0x38,b'\\x71'); print(json.dumps(_i2c.readfrom(0x38,1)[0]))"))
        log('AHT20 写入前原始状态：0x%02X，CAL 位为 %s。' % (status, 1 if status & 0x08 else 0))
        install(transport, files, data_dir / 'backups', log)
        log('程序写入完成，正在重启开发板……')
        try:
            transport.exec_raw_no_follow('import machine; machine.reset()')
        except Exception:
            # The USB connection may close as soon as reset executes.
            pass
    finally:
        if transport:
            transport.close()
    time.sleep(1)
    deadline = time.monotonic() + 15
    samples = []
    last_error = None
    while time.monotonic() < deadline:
        current = list(list_ports.comports())
        candidate = next((p.device for p in current if
                          (serial_number and p.serial_number == serial_number) or
                          (not serial_number and p.device == port_name)), None)
        if not candidate:
            time.sleep(0.5)
            continue
        try:
            with connection(port=candidate) as port:
                for _ in range(3):
                    sample = read_environment(port, 'serial')
                    samples.append(sample)
                    value = sample['measurement']
                    log('真实读取：温度 %s °C，湿度 %s %%RH，CRC 通过，状态 %s。' % (value['temperature_C'], value['humidity_pct'], value.get('status_hex', 'unknown')))
                    time.sleep(1)
            break
        except Exception as exc:
            samples = []
            last_error = str(exc)
            time.sleep(0.5)
    if len(samples) != 3:
        raise RuntimeError('固件已写入，重启后的读取未通过：' + str(last_error or '设备未重新连接'))
    report_dir = data_dir / 'reports'
    report_dir.mkdir(parents=True, exist_ok=True)
    report = report_dir / ('aht20-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6] + '.json')
    report.write_text(json.dumps({'source': 'serial', 'ok': True, 'samples': samples}, ensure_ascii=False, indent=2), encoding='utf-8')
    log('实物读取报告已保存：' + str(report))


class SetupWindow:
    def __init__(self, root):
        self.root = root
        self.busy = False
        root.title('AHT20 程序写入与实物测试 v1.1')
        root.geometry('780x560')
        self.queue = queue.Queue()
        self.port = tk.StringVar()
        self.state = tk.StringVar(value='选择开发板串口，点击写入并测试。')
        pane = ttk.Frame(root, padding=20)
        pane.pack(fill='both', expand=True)
        ttk.Label(pane, text='AHT20 程序写入与实物测试', font=('Microsoft YaHei UI', 18, 'bold')).pack(anchor='w')
        ttk.Label(pane, text='接线：VDD→3V3，GND→GND，SDA→4，SCL→5。保持 USB 正常连接。', wraplength=730).pack(anchor='w', pady=10)
        row = ttk.Frame(pane)
        row.pack(fill='x', pady=8)
        self.ports = ttk.Combobox(row, textvariable=self.port, state='readonly', width=18)
        self.ports.pack(side='left')
        self.refresh = ttk.Button(row, text='刷新串口', command=self.refresh_ports)
        self.refresh.pack(side='left', padx=10)
        self.start = ttk.Button(row, text='写入并测试', command=self.begin)
        self.start.pack(side='left')
        ttk.Label(pane, text='将写入 aht20.py、protocol.py、main.py。现有同名文件会先备份到本机 AppData/Local/BoardDebugAgent。', wraplength=730).pack(anchor='w', pady=10)
        ttk.Label(pane, textvariable=self.state, wraplength=730).pack(anchor='w', pady=8)
        self.output = tk.Text(pane, wrap='word', font=('Microsoft YaHei UI', 10), state='disabled')
        self.output.pack(fill='both', expand=True)
        self.refresh_ports()
        root.after(100, self.poll)
        root.protocol('WM_DELETE_WINDOW', self.close)

    def close(self):
        if self.busy:
            messagebox.showinfo('正在操作开发板', '请等待当前写入与读取结束后关闭窗口。')
        else:
            self.root.destroy()

    def refresh_ports(self):
        ports = [p.device for p in list_ports.comports() if p.vid == 0x2E8A]
        self.ports['values'] = ports
        self.port.set('COM3' if 'COM3' in ports else ports[0] if ports else '')

    def begin(self):
        if not self.port.get():
            self.state.set('没有找到 RP2040 串口，请确认已烧入 MicroPython 并使用数据线连接。')
            return
        port = self.port.get()
        self.busy = True
        for widget in (self.start, self.refresh, self.ports):
            widget.configure(state='disabled')
        self.state.set('正在操作开发板，请保持连接并等待完成。')

        def run():
            try:
                work(port, lambda text: self.queue.put(('log', text)))
                self.queue.put(('done', '已完成写入，连续 3 次实物读取通过。'))
            except Exception as exc:
                message = str(exc)
                if isinstance(exc, PermissionError) or 'PermissionError' in message or 'Access is denied' in message:
                    message += '\n请关闭 Thonny、串口助手或其他占用串口的程序，再重试。'
                self.queue.put(('done', '未完成：' + message))
        threading.Thread(target=run, daemon=True).start()

    def poll(self):
        while not self.queue.empty():
            event, text = self.queue.get_nowait()
            self.output.configure(state='normal')
            self.output.insert('end', text + '\n')
            self.output.see('end')
            self.output.configure(state='disabled')
            if event == 'done':
                self.busy = False
                self.state.set(text)
                self.start.configure(state='normal')
                self.refresh.configure(state='normal')
                self.ports.configure(state='readonly')
        self.root.after(100, self.poll)


def self_test(destination):
    import tempfile

    class FakeBoard:
        def __init__(self, fail=False):
            self.files = {'/main.py': b'old'}
            self.fail = fail

        def exec(self, code):
            if 'listdir' in code:
                return json.dumps([name[1:] for name in self.files]).encode()
            if 'os.rename' in code:
                import ast
                args = ast.parse(code).body[-1].value.args
                source, target = [ast.literal_eval(a) for a in args]
                if self.fail and target == '/protocol.py':
                    raise OSError('injected commit failure')
                self.files[target] = self.files.pop(source)
            return b''

        def fs_readfile(self, path):
            return self.files[path]

        def fs_writefile(self, path, data):
            self.files[path] = data

        def fs_rmfile(self, path):
            self.files.pop(path)

        def fs_exists(self, path):
            return path in self.files

    blobs = {name: (Path(__file__).parent / 'firmware' / name).read_bytes() for name in FIRMWARE}
    with tempfile.TemporaryDirectory() as folder:
        device = FakeBoard()
        install(device, blobs, Path(folder), lambda text: None)
        assert device.files == {'/' + k: v for k, v in blobs.items()}
        archives = list(Path(folder).glob('*.zip'))
        assert archives
        with zipfile.ZipFile(archives[0]) as backup:
            assert backup.read('main.py') == b'old'
        device = FakeBoard(fail=True)
        try:
            install(device, blobs, Path(folder), lambda text: None)
            raise AssertionError('Expected failure')
        except OSError:
            pass
        assert device.files == {'/main.py': b'old'}
    Path(destination).write_text(json.dumps({'ok': True, 'file_transfer_simulation': True, 'backup': True, 'rollback': True, 'hardware_tested': False}), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--self-test')
    args = parser.parse_args()
    if args.self_test:
        self_test(args.self_test)
    else:
        root = tk.Tk()
        SetupWindow(root)
        root.mainloop()
