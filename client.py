"""Task-oriented desktop client built on the existing debug window services."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import xml.etree.ElementTree as ET

from agent import APIModel, OfflineModel, run_agent
from client_tasks import plan_task, summarize
from desktop import DebugWindow
from environment import connection, read_environment
from netlist import allegro_netlist, xml_netlist, wiring


class TaskWindow(DebugWindow):
    def __init__(self, root):
        self.root = root
        root.title('板卡调试助手 · 任务工作台')
        root.geometry('1180x800')
        root.minsize(1040, 740)
        root.configure(bg='#edf2f8')
        self.events = queue.Queue()
        self.stop_event = threading.Event()
        self.running = False
        self.records = []
        self.project = None
        self.project_rows = None
        self.source = tk.StringVar(value='模拟设备')
        self.port = tk.StringVar()
        self.mode = tk.StringVar(value='本地任务（无需模型）')
        self.status = tk.StringVar(value='就绪 · 先连接设备，或使用模拟设备体验任务流程')
        self.question = tk.StringVar(value='检查温湿度传感器，每隔2秒采样10次')
        self.temperature = tk.StringVar(value='— °C')
        self.humidity = tk.StringVar(value='— %RH')
        self.count = tk.StringVar(value='10')
        self.interval = tk.StringVar(value='2')
        self.project_name = tk.StringVar(value='尚未导入网表')
        self.connector = tk.StringVar()
        self.model_name = tk.StringVar(value=os.getenv('OPENAI_MODEL', ''))
        self.api_key = tk.StringVar(value=os.getenv('OPENAI_API_KEY', ''))
        style = ttk.Style(root)
        style.theme_use('clam')
        style.configure('.', font=('Microsoft YaHei UI', 10))
        style.configure('TFrame', background='#edf2f8')
        style.configure('TLabel', background='#edf2f8', foreground='#263650')
        style.configure('TLabelframe', background='#edf2f8', padding=12)
        style.configure('TLabelframe.Label', background='#edf2f8', foreground='#263650')
        style.configure('Accent.TButton', background='#155ee8', foreground='white', padding=(15, 9))
        style.map('Accent.TButton', background=[('active', '#104ab8'), ('disabled', '#9aa8bf')])
        style.configure('Treeview', rowheight=27)
        outer = ttk.Frame(root, padding=18)
        outer.pack(fill='both', expand=True)
        header = ttk.Frame(outer)
        header.pack(fill='x', pady=(0, 14))
        ttk.Label(header, text='板卡调试助手', font=('Microsoft YaHei UI', 21, 'bold')).pack(side='left')
        ttk.Label(header, text='任务工作台  ·  RP2040-Zero / AHT20', foreground='#657791').pack(side='right')
        body = ttk.Frame(outer)
        body.pack(fill='both', expand=True)
        sidebar = ttk.Frame(body, width=270)
        sidebar.pack(side='left', fill='y', padx=(0, 16))
        sidebar.pack_propagate(False)
        device = ttk.LabelFrame(sidebar, text='连接设备')
        device.pack(fill='x')
        self.source_box = ttk.Combobox(device, textvariable=self.source, values=['模拟设备', 'USB 串口设备'], state='readonly')
        self.source_box.pack(fill='x', pady=(0, 8))
        self.port_box = ttk.Combobox(device, textvariable=self.port, state='readonly')
        self.port_box.pack(fill='x', pady=(0, 8))
        self.refresh_button = ttk.Button(device, text='刷新串口', command=self.refresh_ports)
        self.refresh_button.pack(fill='x')
        ttk.Label(device, text='模拟值固定为 25 °C、50%RH。\n实物使用 3.3V，GP4/SDA、GP5/SCL。', wraplength=235).pack(anchor='w', pady=(10, 0))
        settings = ttk.LabelFrame(sidebar, text='执行方式')
        settings.pack(fill='x', pady=12)
        self.mode_box = ttk.Combobox(settings, textvariable=self.mode, values=['本地任务（无需模型）', 'Agent 离线流程测试', 'Agent 在线模型'], state='readonly')
        self.mode_box.pack(fill='x')
        ttk.Label(settings, text='本地任务按明确规则解析次数和间隔。\n在线 Agent 当前支持单次读取工具。', wraplength=235).pack(anchor='w', pady=8)
        grid = ttk.Frame(settings)
        grid.pack(fill='x')
        ttk.Label(grid, text='默认次数').grid(row=0, column=0, sticky='w')
        self.count_entry = ttk.Entry(grid, textvariable=self.count, width=8)
        self.count_entry.grid(row=0, column=1, padx=8, pady=4)
        ttk.Label(grid, text='间隔 / 秒').grid(row=1, column=0, sticky='w')
        self.interval_entry = ttk.Entry(grid, textvariable=self.interval, width=8)
        self.interval_entry.grid(row=1, column=1, padx=8, pady=4)
        ttk.Button(settings, text='模型设置', command=self.model_settings).pack(fill='x', pady=(8, 0))
        project = ttk.LabelFrame(sidebar, text='EDA 工程')
        project.pack(fill='x')
        ttk.Label(project, textvariable=self.project_name, wraplength=230).pack(anchor='w', pady=(0, 8))
        self.import_button = ttk.Button(project, text='导入网表 .tel / .xml', command=self.choose_project)
        self.import_button.pack(fill='x')
        self.example_button = ttk.Button(project, text='查看示例网表', command=lambda: self.load_project(Path(__file__).parent / 'fixtures' / 'tmp117-before.tel'))
        self.example_button.pack(fill='x', pady=(6, 0))
        ttk.Label(project, text='选择连接器').pack(anchor='w', pady=(8, 3))
        self.connector_box = ttk.Combobox(project, textvariable=self.connector, state='readonly')
        self.connector_box.pack(fill='x')
        self.connector_box.bind('<<ComboboxSelected>>', lambda event: self.update_mapping())
        ttk.Label(project, text='导入结果供核对工程接线，开发板\n演示固定使用 GP4、GP5。', wraplength=235).pack(anchor='w', pady=(8, 0))
        main = ttk.Frame(body)
        main.pack(side='left', fill='both', expand=True)
        readings = ttk.Frame(main)
        readings.pack(fill='x', pady=(0, 12))
        for title, value in [('温度', self.temperature), ('相对湿度', self.humidity)]:
            card = ttk.LabelFrame(readings, text=title)
            card.pack(side='left', fill='x', expand=True, padx=(0, 10))
            ttk.Label(card, textvariable=value, font=('Microsoft YaHei UI', 28)).pack(anchor='w')
        tabs = ttk.Notebook(main)
        tabs.pack(fill='both', expand=True)
        dialogue = ttk.Frame(tabs, padding=10)
        detail = ttk.Frame(tabs, padding=10)
        eda = ttk.Frame(tabs, padding=10)
        needs = ttk.Frame(tabs, padding=10)
        tabs.add(dialogue, text='任务对话')
        tabs.add(detail, text='原始记录')
        tabs.add(eda, text='工程引脚')
        tabs.add(needs, text='需求与板卡')
        self.chat = self.text_panel(dialogue)
        self.output = self.text_panel(detail)
        ttk.Label(eda, text='网表连接关系 · 引脚映射仍需与实物丝印和电平核对', wraplength=700).pack(anchor='w', pady=(0, 8))
        self.pin_table = ttk.Treeview(eda, columns=('pin', 'net', 'signal', 'issue'), show='headings')
        for key, label, width in [('pin', '引脚', 55), ('net', '网络名', 200), ('signal', '识别信号', 110), ('issue', '核对项', 200)]:
            self.pin_table.heading(key, text=label)
            self.pin_table.column(key, width=width)
        self.pin_table.pack(fill='both', expand=True)
        ttk.Label(needs, text='填写使用场景和验收要求，导出记录时一并保存。板卡选型与接口方案据此继续细化。', wraplength=720).pack(anchor='w')
        self.requirements = tk.Text(needs, height=5, wrap='word', font=('Microsoft YaHei UI', 10))
        self.requirements.pack(fill='x', pady=10)
        self.requirements.insert('1.0', '使用场景：研发与样机调试\n首个任务：检查 AHT20 通信，连续采样并保存报告\n供电与接口：USB-C、3.3V、I²C\n后续设备：RS-485 / CAN，参数待确认')
        table = ttk.Treeview(needs, columns=('need', 'hardware', 'state'), show='headings', height=5)
        for key, label, width in [('need', '客户任务', 190), ('hardware', '对应板卡功能', 220), ('state', '当前状态', 190)]:
            table.heading(key, text=label)
            table.column(key, width=width)
        for row in [('读取温湿度', 'RP2040-Zero + AHT20 / I²C', '软件具备，实物待测'), ('连接电脑', 'USB-C / USB CDC', 'EXE 具备，实物待测'), ('检查设备接线', 'EDA 网表导入', '可查看与核对'), ('RS-485 / CAN 调试', '收发器、控制器、接口保护', '后续硬件与实测')]:
            table.insert('', 'end', values=row)
        table.pack(fill='x')
        examples = ttk.Frame(main)
        examples.pack(fill='x', pady=(10, 6))
        for text in ['读取当前温湿度', '检查传感器，每隔2秒采样10次']:
            ttk.Button(examples, text=text, command=lambda t=text: self.question.set(t)).pack(side='left', padx=(0, 8))
        compose = ttk.Frame(main)
        compose.pack(fill='x')
        self.prompt_entry = ttk.Entry(compose, textvariable=self.question)
        self.prompt_entry.pack(side='left', fill='x', expand=True)
        self.prompt_entry.bind('<Return>', lambda event: self.start())
        self.start_button = ttk.Button(compose, text='执行任务', style='Accent.TButton', command=self.start)
        self.start_button.pack(side='left', padx=(8, 0))
        buttons = ttk.Frame(main)
        buttons.pack(fill='x', pady=(8, 0))
        self.stop_button = ttk.Button(buttons, text='停止任务', command=self.stop, state='disabled')
        self.stop_button.pack(side='left')
        ttk.Button(buttons, text='导出调试报告', command=self.save).pack(side='left', padx=8)
        ttk.Label(main, textvariable=self.status, wraplength=800).pack(anchor='w', pady=(10, 0))
        self.say('助手', '描述你要检查的设备和任务。可以先用模拟设备体验采样、错误记录与报告导出；硬件接入后切换 USB 串口。')
        self.refresh_ports()
        self.root.after(100, self.poll)
        self.root.protocol('WM_DELETE_WINDOW', self.close)

    def text_panel(self, parent):
        frame = ttk.Frame(parent)
        frame.pack(fill='both', expand=True)
        text = tk.Text(frame, wrap='word', state='disabled', bg='white', fg='#25344d', relief='flat', padx=14, pady=12, font=('Microsoft YaHei UI', 10))
        scrollbar = ttk.Scrollbar(frame, command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        text.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')
        return text

    def say(self, role, text):
        self.chat.configure(state='normal')
        self.chat.insert('end', role + '\n' + text + '\n\n')
        self.chat.see('end')
        self.chat.configure(state='disabled')

    def model_settings(self):
        popup = tk.Toplevel(self.root)
        popup.title('模型设置')
        popup.geometry('520x250')
        pane = ttk.Frame(popup, padding=18)
        pane.pack(fill='both', expand=True)
        ttk.Label(pane, text='模型 ID').pack(anchor='w')
        ttk.Entry(pane, textvariable=self.model_name).pack(fill='x', pady=(4, 10))
        ttk.Label(pane, text='API Key（仅当前程序会话使用）').pack(anchor='w')
        ttk.Entry(pane, textvariable=self.api_key, show='●').pack(fill='x', pady=4)
        ttk.Label(pane, text='在线模式使用 OpenAI API，会发送指令和工具结果并产生 API 用量。', wraplength=470).pack(anchor='w', pady=8)
        ttk.Button(pane, text='完成', command=popup.destroy).pack(anchor='e')

    def choose_project(self):
        path = filedialog.askopenfilename(filetypes=[('EDA 导出网表', '*.tel *.xml')])
        if path:
            try:
                self.load_project(path)
            except (OSError, ValueError, KeyError, ET.ParseError) as exc:
                messagebox.showerror('网表导入失败', str(exc))

    def load_project(self, path):
        path = Path(path)
        parse = {'.tel': allegro_netlist, '.xml': xml_netlist}.get(path.suffix.lower())
        if not parse:
            raise ValueError('请选择 .tel 或 .xml 导出网表。')
        refs, rows = parse(path.read_text(encoding='utf-8-sig'))
        if not refs:
            raise ValueError('网表中没有器件位号。')
        self.project_rows = (refs, rows)
        self.project = {'file': path.name}
        connectors = sorted(ref for ref in refs if ref.upper().startswith(('J', 'P', 'CN')))
        options = connectors or sorted(refs)
        self.connector_box['values'] = options
        self.connector.set(options[0])
        self.project_name.set(path.name)
        self.update_mapping()
        self.say('工程', '已导入 ' + path.name + '。请在“工程引脚”页核对连接器。')

    def update_mapping(self):
        if not self.project_rows:
            return
        refs, rows = self.project_rows
        mapping = wiring(self.connector.get(), refs, rows)
        self.project['mapping'] = mapping
        self.pin_table.delete(*self.pin_table.get_children())
        for item in mapping['pins']:
            self.pin_table.insert('', 'end', values=(item['pin'], ', '.join(item['nets']), item['signal'] or '待核对', item['issue'] or ''))

    def start(self):
        if self.running:
            return
        question = self.question.get().strip()
        if not question:
            return
        simulate = self.source.get() == '模拟设备'
        if not simulate and not self.port.get():
            messagebox.showinfo('选择设备', '请连接开发板并选择串口。')
            return
        mode = self.mode.get()
        try:
            plan = plan_task(question, int(self.count.get()), float(self.interval.get())) if mode == '本地任务（无需模型）' else None
            model = APIModel(self.model_name.get().strip(), self.api_key.get().strip()) if mode == 'Agent 在线模型' else OfflineModel()
        except (ValueError, RuntimeError) as exc:
            self.say('助手', str(exc))
            return
        self.stop_event.clear()
        self.running = True
        self.temperature.set('— °C')
        self.humidity.set('— %RH')
        self.say('你', question)
        if plan:
            self.say('任务', '使用' + ('模拟设备' if simulate else self.port.get()) + '，采样 %s 次，间隔 %s 秒。完成后汇总通信结果和数据范围。' % (plan['count'], plan['interval_s']))
        else:
            self.say('任务', '执行' + mode + '，记录实际工具调用。')
        self.set_running(True)
        self.status.set('执行中 · ' + ('模拟数据' if simulate else 'USB 串口'))
        context = json.loads(json.dumps(self.project)) if self.project else None
        self.records.append({'event': 'task', 'data': {
            'started_at': datetime.now(timezone.utc).isoformat(), 'question': question,
            'source': 'simulation' if simulate else 'serial', 'mode': mode,
            'project': context, 'plan': plan,
            'customer_requirements': self.requirements.get('1.0', 'end').strip()}})
        threading.Thread(target=self.task_worker, args=(simulate, self.port.get(), plan, model, question, context), daemon=True).start()

    def set_running(self, value):
        state = 'disabled' if value else 'normal'
        for item in [self.start_button, self.refresh_button, self.prompt_entry, self.import_button, self.example_button, self.count_entry, self.interval_entry]:
            item.configure(state=state)
        for item in [self.source_box, self.port_box, self.mode_box, self.connector_box]:
            item.configure(state='disabled' if value else 'readonly')
        self.stop_button.configure(state='normal' if value else 'disabled')

    def task_worker(self, simulate, name, plan, model, question, context=None):
        source = 'simulation' if simulate else 'serial'
        samples = []
        error = None
        try:
            if plan:
                with connection(simulate, name) as port:
                    for index in range(plan['count']):
                        if self.stop_event.is_set():
                            break
                        reading = read_environment(port, source)
                        samples.append(reading)
                        self.events.put(('reading', reading))
                        self.events.put(('progress', '%s / %s 次 · %s' % (index + 1, plan['count'], source)))
                        if index + 1 < plan['count'] and self.stop_event.wait(plan['interval_s']):
                            break
            else:
                trace = []

                def read():
                    if self.stop_event.is_set():
                        raise ValueError('operation_cancelled')
                    with connection(simulate, name) as port:
                        reading = read_environment(port, source)
                        samples.append(reading)
                        self.events.put(('reading', reading))
                        return reading

                answer = run_agent(question, model, read, trace, project_context=context)
                if trace and not trace[-1]['result']['ok']:
                    error = trace[-1]['result']['error']
                self.events.put(('agent', {'source': source, 'model_mode': 'offline_fixture' if isinstance(model, OfflineModel) else 'live_api', 'answer': answer, 'tool_trace': trace}))
        except Exception as exc:
            error = str(exc)
            self.events.put(('error', {'source': source, 'error': error}))
        finally:
            summary = summarize(samples, plan['count'] if plan else max(1, len(samples)), self.stop_event.is_set(), error)
            summary.update(question=question, source=source)
            self.events.put(('summary', summary))
            self.events.put(('done', None))

    def poll(self):
        while not self.events.empty():
            event, data = self.events.get_nowait()
            if event == 'done':
                self.running = False
                self.set_running(False)
                continue
            if event == 'progress':
                self.status.set(data)
                continue
            self.records.append({'event': event, 'data': data})
            self.output.configure(state='normal')
            self.output.insert('end', json.dumps(data, ensure_ascii=False, indent=2) + '\n\n')
            self.output.see('end')
            self.output.configure(state='disabled')
            if event == 'reading':
                m = data['measurement']
                self.temperature.set(str(m['temperature_C']) + ' °C')
                self.humidity.set(str(m['humidity_pct']) + ' %RH')
            elif event == 'error':
                self.temperature.set('— °C')
                self.humidity.set('— %RH')
                self.say('助手', '读取失败，错误为 ' + data['error'] + '。请核对供电、共地和 SDA/SCL 接线，修正后再次执行任务。')
            elif event == 'agent':
                self.say('Agent · ' + data['model_mode'], data['answer'])
            elif event == 'summary':
                state = '任务完成' if data['completed'] else ('任务已停止' if data['cancelled'] else '任务未通过')
                self.status.set(state + ' · ' + data['source'])
                message = state + '，收到 %s / %s 组有效数据。' % (data['received_samples'], data['requested_samples'])
                if data['received_samples']:
                    message += '\n温度 %s～%s °C，湿度 %s～%s %%RH。' % (data['temperature_min_C'], data['temperature_max_C'], data['humidity_min_pct'], data['humidity_max_pct'])
                message += '\n数据来源为 ' + data['source'] + '。本结果检查通信及数据校验，传感器精度需另用参考仪器验证。'
                self.say('结果', message)
        self.root.after(100, self.poll)

    def report(self):
        return {'created_at': datetime.now(timezone.utc).isoformat(),
                'customer_requirements': self.requirements.get('1.0', 'end').strip(),
                'project': self.project, 'records': list(self.records)}

    def save(self):
        name = filedialog.asksaveasfilename(defaultextension='.json', initialfile='board-debug-report.json', filetypes=[('JSON 调试报告', '*.json')])
        if name:
            try:
                Path(name).write_text(json.dumps(self.report(), ensure_ascii=False, indent=2), encoding='utf-8')
                self.status.set('调试报告已导出')
            except OSError as exc:
                messagebox.showerror('导出失败', str(exc))


def self_test(path):
    import time
    root = tk.Tk()
    root.withdraw()
    window = TaskWindow(root)
    window.load_project(Path(__file__).parent / 'fixtures' / 'tmp117-before.tel')
    assert len(window.pin_table.get_children()) == 4
    assert window.project['mapping']['status'] == 'mapped'
    window.question.set('读取当前温湿度')
    window.start()
    deadline = time.monotonic() + 8
    while window.running and time.monotonic() < deadline:
        root.update()
        time.sleep(0.03)
    assert not window.running
    assert window.temperature.get() == '25.0 °C'
    summaries = [x['data'] for x in window.records if x['event'] == 'summary']
    assert summaries[-1]['completed'] and summaries[-1]['received_samples'] == 1
    window.question.set('检查温湿度传感器，每隔1秒采样10次')
    window.start()
    deadline = time.monotonic() + 4
    while len([r for r in window.records if r['event'] == 'reading']) < 2 and time.monotonic() < deadline:
        root.update()
        time.sleep(0.03)
    window.stop()
    deadline = time.monotonic() + 3
    while window.running and time.monotonic() < deadline:
        root.update()
        time.sleep(0.03)
    assert not window.running
    assert [x['data'] for x in window.records if x['event'] == 'summary'][-1]['cancelled']
    report = window.report()
    assert 'customer_requirements' in report
    assert 'API' not in json.dumps(report)
    root.destroy()
    Path(path).write_text(json.dumps({'ok': True, 'single_task': True, 'stop_task': True, 'report': True, 'eda_import': True}), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--self-test', type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test(args.self_test)
    else:
        root = tk.Tk()
        TaskWindow(root)
        root.mainloop()
