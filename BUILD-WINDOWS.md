# Windows 客户端

新版入口为 `client.py`，面向设备研发与样机调试，提供任务对话、设备连接、有限采样与汇总、EDA 网表导入、需求记录和报告导出。设计对应关系见 [客户任务与软硬件设计](CLIENT-SCOPE.md)。`desktop.py` 保留原有直接采样界面。

## 使用 EXE

解压发布包后双击 `BoardDebugAgent-Client.exe`，程序已包含 Python 和串口依赖。

1. 保持“模拟设备”和“本地任务（无需模型）”，输入“读取当前温湿度”，点击“执行任务”。模拟值为 25 °C、50%RH，来源标记为 simulation。
2. 输入“检查传感器，每隔2秒采样10次”，执行后会显示进度并汇总结果，也可以停止任务。
3. 点击“查看示例网表”，在“工程引脚”页检查 KiCad 样例的连接器映射。实际项目通过“导入网表”选择嘉立创 EDA 导出的 .tel，或 KiCad .xml。
4. 在“需求与板卡”页记录使用场景、接口与验收要求，然后导出 JSON 报告。
5. 实物接线并烧录后，选择“USB 串口设备”，刷新并选择实际串口。先关闭占用串口的 Thonny 等程序。

本地模式按明确规则解析阿拉伯数字的次数和间隔。在线 Agent 当前提供单次温湿度读取工具，离线 Agent 使用固定步骤验证调用流程。

模型 ID 和 API Key 可在“模型设置”填写，仅在当前内存会话使用，也支持读取 OPENAI_MODEL、OPENAI_API_KEY 环境变量。在线模式会发送指令、所选连接器工程数据和工具结果到 OpenAI API，并产生 API 用量。停止在线任务需要等待当前请求结束，网络超时为 60 秒。

EXE 已验证模拟任务、停止采样、报告生成、网表导入和串口枚举模块加载。驱动及 Agent 的测试覆盖 CRC 错误、超时和离线调用。实物通信、实际模块校准状态及在线模型调用待验收。当前程序未签名。

## 从源码打包

在 Windows 的项目根目录执行。

```powershell
python -m pip install -r requirements.txt
python -m pip install pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name BoardDebugAgent-Client --add-data 'fixtures;fixtures' --hidden-import serial.tools.list_ports_windows client.py
```

输出位于 `dist/BoardDebugAgent-Client.exe`，分发时保留第三方许可文件。

```powershell
Start-Process .\dist\BoardDebugAgent-Client.exe -ArgumentList '--self-test exe-test.json' -Wait
Get-Content exe-test.json
```
