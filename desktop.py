"""Windows desktop entry point for environment readings and Agent calls."""
import argparse
import json
import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from agent import APIModel, OfflineModel, run_agent
from environment import connection, read_environment


class DebugWindow:
    def __init__(self, root):
        self.root = root
        self.root.title('板卡调试助手')
        self.root.geometry('900x650')
        self.root.minsize(740, 530)
        self.events = queue.Queue()
        self.stop_event = threading.Event()
        self.running = False
        self.records = []
        self.source = tk.StringVar(value='模拟设备')
        self.port = tk.StringVar()
        self.mode = tk.StringVar(value='连续温湿度读取')
        self.status = tk.StringVar(value='就绪。模拟模式使用固定的 25 °C、50%RH 数据。')
        self.question = tk.StringVar(value='读取当前温湿度')
        self.temperature = tk.StringVar(value='— °C')
        self.humidity = tk.StringVar(value='— %RH')
        panel = ttk.Frame(root, padding=20)
        panel.pack(fill='both', expand=True)
        ttk.Label(panel, text='板卡调试助手', font=('Microsoft YaHei UI', 20, 'bold')).pack(anchor='w')
        ttk.Label(panel, text='RP2040-Zero · AHT20 温湿度', padding=(0, 6)).pack(anchor='w')
        controls = ttk.Frame(panel)
        controls.pack(fill='x', pady=12)
        ttk.Label(controls, text='数据来源').grid(row=0, column=0, sticky='w')
        self.source_box = ttk.Combobox(controls, textvariable=self.source, values=['模拟设备', 'USB 串口设备'], state='readonly', width=16)
        self.source_box.grid(row=0, column=1, padx=8)
        ttk.Label(controls, text='串口').grid(row=0, column=2)
        self.port_box = ttk.Combobox(controls, textvariable=self.port, state='readonly', width=17)
        self.port_box.grid(row=0, column=3, padx=8)
        self.refresh_button = ttk.Button(controls, text='刷新串口', command=self.refresh_ports)
        self.refresh_button.grid(row=0, column=4)
        ttk.Label(controls, text='运行方式').grid(row=1, column=0, sticky='w', pady=12)
        self.mode_box = ttk.Combobox(controls, textvariable=self.mode, values=['连续温湿度读取', 'Agent 离线流程测试', 'Agent 在线模型'], state='readonly', width=24)
        self.mode_box.grid(row=1, column=1, columnspan=2, sticky='w', padx=8)
        prompt = ttk.Frame(panel)
        prompt.pack(fill='x')
        ttk.Label(prompt, text='Agent 指令').pack(side='left')
        self.prompt_entry = ttk.Entry(prompt, textvariable=self.question)
        self.prompt_entry.pack(side='left', fill='x', expand=True, padx=(10, 0))
        ttk.Label(panel, text='在线模型读取本机 OPENAI_API_KEY 和 OPENAI_MODEL 环境变量，调用会产生 API 用量。', wraplength=820).pack(anchor='w', pady=9)
        values = ttk.Frame(panel)
        values.pack(fill='x', pady=8)
        ttk.Label(values, textvariable=self.temperature, font=('Microsoft YaHei UI', 26)).pack(side='left', padx=(0, 45))
        ttk.Label(values, textvariable=self.humidity, font=('Microsoft YaHei UI', 26)).pack(side='left')
        buttons = ttk.Frame(panel)
        buttons.pack(fill='x', pady=8)
        self.start_button = ttk.Button(buttons, text='开始', command=self.start)
        self.start_button.pack(side='left')
        self.stop_button = ttk.Button(buttons, text='停止', command=self.stop, state='disabled')
        self.stop_button.pack(side='left', padx=8)
        ttk.Button(buttons, text='保存记录', command=self.save).pack(side='left')
        ttk.Label(panel, textvariable=self.status, wraplength=820).pack(anchor='w', pady=8)
        output_frame = ttk.Frame(panel)
        output_frame.pack(fill='both', expand=True)
        self.output = tk.Text(output_frame, wrap='word', font=('Microsoft YaHei UI', 10), state='disabled')
        scroll = ttk.Scrollbar(output_frame, command=self.output.yview)
        self.output.configure(yscrollcommand=scroll.set)
        self.output.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')
        self.refresh_ports()
        self.root.after(100, self.poll)
        self.root.protocol('WM_DELETE_WINDOW', self.close)

    def refresh_ports(self):
        from serial.tools import list_ports
        ports = [port.device for port in list_ports.comports()]
        self.port_box['values'] = ports
        if self.port.get() not in ports:
            self.port.set(ports[0] if ports else '')

    def start(self):
        if self.running:
            return
        simulate = self.source.get() == '模拟设备'
        port = self.port.get()
        mode = self.mode.get()
        question = self.question.get().strip()
        if not simulate and not port:
            messagebox.showinfo('选择串口', '请连接开发板并刷新串口，或选择模拟设备。')
            return
        if mode != '连续温湿度读取' and not question:
            messagebox.showinfo('填写指令', '请输入 Agent 指令。')
            return
        if mode == 'Agent 在线模型' and not (os.getenv('OPENAI_API_KEY') and os.getenv('OPENAI_MODEL')):
            messagebox.showinfo('配置在线模型', '请在本机配置 OPENAI_API_KEY 和 OPENAI_MODEL 环境变量，重启程序后再运行。')
            return
        self.stop_event.clear()
        self.running = True
        self.temperature.set('— °C')
        self.humidity.set('— %RH')
        self.status.set('模拟数据运行中' if simulate else '正在读取 USB 串口设备')
        for control in [self.source_box, self.port_box, self.mode_box, self.refresh_button, self.prompt_entry, self.start_button]:
            control.configure(state='disabled')
        self.stop_button.configure(state='normal')
        threading.Thread(target=self.worker, args=(simulate, port, mode, question), daemon=True).start()

    def worker(self, simulate, port_name, mode, question):
        source = 'simulation' if simulate else 'serial'
        try:
            if mode == '连续温湿度读取':
                with connection(simulate, port_name) as port:
                    while not self.stop_event.is_set():
                        reading = read_environment(port, source)
                        self.events.put(('reading', reading))
                        if self.stop_event.wait(2):
                            break
            else:
                model = OfflineModel() if mode == 'Agent 离线流程测试' else APIModel(os.getenv('OPENAI_MODEL'), os.getenv('OPENAI_API_KEY'))
                trace = []

                def read():
                    if self.stop_event.is_set():
                        raise ValueError('operation_cancelled')
                    with connection(simulate, port_name) as port:
                        reading = read_environment(port, source)
                        self.events.put(('reading', reading))
                        return reading

                answer = run_agent(question, model, read, trace)
                self.events.put(('agent', {'source': source, 'model_mode': 'offline_fixture' if mode == 'Agent 离线流程测试' else 'live_api', 'answer': answer, 'tool_trace': trace}))
        except Exception as exc:
            self.events.put(('error', {'source': source, 'error': str(exc)}))
        finally:
            self.events.put(('done', None))

    def stop(self):
        self.stop_event.set()
        self.status.set('正在停止，等待当前读取或模型请求结束……')

    def poll(self):
        while not self.events.empty():
            event, data = self.events.get_nowait()
            if event == 'done':
                self.running = False
                for box in [self.source_box, self.port_box, self.mode_box]:
                    box.configure(state='readonly')
                for control in [self.refresh_button, self.prompt_entry, self.start_button]:
                    control.configure(state='normal')
                self.stop_button.configure(state='disabled')
                if self.stop_event.is_set():
                    self.status.set('已停止')
                continue
            self.records.append({'event': event, 'data': data})
            self.output.configure(state='normal')
            self.output.insert('end', json.dumps(data, ensure_ascii=False, indent=2) + '\n\n')
            self.output.see('end')
            self.output.configure(state='disabled')
            if event == 'reading':
                self.temperature.set(str(data['measurement']['temperature_C']) + ' °C')
                self.humidity.set(str(data['measurement']['humidity_pct']) + ' %RH')
                self.status.set(('模拟数据' if data['source'] == 'simulation' else '串口实物数据') + ' · CRC 校验通过 · ' + data['timestamp'])
            elif event == 'error':
                self.temperature.set('— °C')
                self.humidity.set('— %RH')
                self.status.set('读取失败 · ' + data['error'])
            elif event == 'agent':
                self.status.set('Agent 流程结束 · ' + data['model_mode'])
        self.root.after(100, self.poll)

    def save(self):
        name = filedialog.asksaveasfilename(defaultextension='.json', initialfile='board-debug-report.json', filetypes=[('JSON 记录', '*.json')])
        if name:
            try:
                Path(name).write_text(json.dumps(self.records, ensure_ascii=False, indent=2), encoding='utf-8')
                self.status.set('记录已保存')
            except OSError as exc:
                messagebox.showerror('保存失败', str(exc))

    def close(self):
        self.stop_event.set()
        self.root.destroy()


def self_test(path):
    from environment import SimulatedEnvironmentPort
    from host_cdc import TransportError
    reading = read_environment(SimulatedEnvironmentPort(), 'simulation')
    assert reading['measurement']['temperature_C'] == 25
    assert reading['measurement']['humidity_pct'] == 50
    try:
        read_environment(SimulatedEnvironmentPort('crc'), 'simulation')
        raise AssertionError('CRC fault was accepted')
    except TransportError:
        pass
    trace = []
    answer = run_agent('读取当前温湿度', OfflineModel(), lambda: reading, trace)
    assert 'simulation' in answer and trace[0]['result']['ok']
    root = tk.Tk()
    root.withdraw()
    window = DebugWindow(root)
    window.start()
    import time
    deadline = time.monotonic() + 8
    while not window.records and time.monotonic() < deadline:
        root.update()
        time.sleep(0.05)
    window.stop()
    deadline = time.monotonic() + 3
    while window.running and time.monotonic() < deadline:
        root.update()
        time.sleep(0.05)
    assert window.records and window.temperature.get() == '25.0 °C'
    assert not window.running
    root.destroy()
    Path(path).write_text(json.dumps({'ok': True, 'temperature_C': 25, 'humidity_pct': 50, 'crc_fault_rejected': True, 'agent_offline': True, 'gui_start_stop': True}), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--self-test', type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test(args.self_test)
    else:
        root = tk.Tk()
        DebugWindow(root)
        root.mainloop()
