# Windows 桌面程序

入口为 `desktop.py`，使用 Tkinter 图形界面。支持模拟设备和 USB 串口，连续显示温湿度、停止采样、保存 JSON 记录，以及 Agent 离线流程和在线模型调用。

## 使用 EXE

解压发布包后双击 `BoardDebugAgent.exe`。程序已包含 Python 和串口依赖。

先保持“模拟设备”和“连续温湿度读取”，点击“开始”，应显示 25 °C、50%RH，来源明确为模拟。点击“停止”结束采样。“保存记录”可导出当前会话的 JSON 数据。

烧录开发板固件并检查接线后，选择“USB 串口设备”，刷新并选择实际端口，再开始读取。需要先关闭占用串口的 Thonny 等软件。

Agent 离线流程使用固定测试步骤。在线模式使用本机 `OPENAI_API_KEY` 和 `OPENAI_MODEL` 环境变量，配置后重启程序。在线请求会发送指令及工具结果，并产生 API 用量。

当前 EXE 已验证模拟采样、开始和停止、CRC 错误处理、离线 Agent 以及 Windows 串口枚举模块加载。真实硬件和在线模型调用仍待验收。停止在线模式时，会等待当前请求结束，网络请求超时为 60 秒。当前程序未进行代码签名。

## 从源码打包

在 Windows Python 环境安装依赖后构建。

```powershell
python -m pip install -r requirements.txt
python -m pip install pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name BoardDebugAgent --hidden-import serial.tools.list_ports_windows desktop.py
```

EXE 位于 `dist/BoardDebugAgent.exe`。分发时保留发布包中的第三方许可文件。

可以用下面的命令执行已打包程序的自检，报告写入指定路径。

```powershell
Start-Process .\dist\BoardDebugAgent.exe -ArgumentList '--self-test exe-test.json' -Wait
Get-Content exe-test.json
```
