# RP2040-Zero 与 AHT20 上手说明

本次软件适用于已购 RP2040-Zero 和 AHT20＋BMP280 模块。温湿度读取、USB 固件、电脑端工具和 Agent 函数调用入口已实现。BMP280 气压读取留待后续扩展。

## 先运行软件

在仓库根目录打开 PowerShell，Python 3 可直接运行模拟案例。

```powershell
python -m unittest discover -s tests -v
python environment.py --simulate --count 3 --report reports/aht20-simulation.json
python agent.py '读取当前温湿度' --simulate --offline-model --report reports/agent-offline.json
```

模拟温度固定为 25 °C，湿度固定为 50%RH。模拟链路复用板端 AHT20 驱动及 JSON 协议，测试实际转换公式、CRC 和错误处理。输出包含 `source=simulation`。

`--offline-model` 使用固定的工具调用步骤，报告标记 `offline_fixture`。真实模型的自然语言理解和工具选择需要单独验证。

## 烧录与接线方案

实物到货后核对引脚丝印。以下 GP 编号是 GPIO 标签。

| RP2040-Zero | 模块 |
|---|---|
| 3V3 | VDD |
| GND | GND |
| GP4 | SDA |
| GP5 | SCL |

模块使用开发板 3.3V 供电，上拉电阻应连接同一 3.3V 电源。开发板演示配置通过 `info` 返回 `power_mode=board_3v3_demo`、`voltage_measured=false`，电压测量尚未实现。原有 TMP117 接口板入口仍使用 `host_cdc.py`。

按照微雪教程选择适用于 RP2040-Zero 的 MicroPython UF2 固件。按住 BOOT 按钮接入 USB，把 UF2 复制到启动盘。在 Thonny 中选择 MicroPython（Raspberry Pi Pico）解释器，把 `firmware/main.py`、`firmware/aht20.py`、`firmware/protocol.py` 以原文件名保存到设备根目录，然后重启。`main.py` 将启动 USB JSON 服务。Ctrl+C 可中断以便编辑。

电脑端安装串口依赖并查找端口。

```powershell
python -m pip install -r requirements.txt
python -m serial.tools.list_ports
```

关闭 Thonny 对串口的连接，把 COM5 替换为实际端口。

```powershell
python environment.py --port COM5 --count 10 --interval 2 --report reports/aht20-hardware.json
```

实物验收应看到 `source=serial`、`crc_ok=true`、真实读数和 `raw_hex`。靠近传感器观察温度变化。每次测试用新的报告文件名保留证据。

## 固件协议

`firmware/protocol.py` 沿用 USB JSON 单行协议 v1，请求和回复匹配编号。每行最多 512 字节，支持 `info` 和 `read_aht20` 两个操作。

```json
{"v":1,"id":1,"op":"read_aht20"}
```

成功结果包含 `sensor`、`address`、`temperature_C`、`humidity_pct`、`raw_hex`、`crc_ok`。错误结果为 `ok=false`，携带 `i2c_io_error`、`crc_mismatch`、`measurement_timeout` 或 `calibration_required` 等原因。

`firmware/aht20.py` 使用 0x38 地址，等待上电 100 ms，检查状态后发送 AC 33 00，至少等待 80 ms，再读取 7 字节并检查 CRC8。测量忙状态最多等待约 500 ms。

驱动检查校准使能位 Bit3（0x08），兼容保留位不同的状态值。校准使能位未置位时，发送 AHT20 手册 V1.2 的 BE 08 00 初始化命令，等待后重新检查。如果仍未就绪，返回带原始状态的 calibration_required_status_0xNN。成功结果包含 status_hex，便于排查。此步骤启用器件内部校准系数，测量精度仍需通过参考仪器验证。

## 验证错误和复测

以下故障案例预期退出码为 1，报告保留失败原因。

```powershell
python environment.py --simulate --fault crc --report reports/aht20-crc.json
python environment.py --simulate --fault disconnected --report reports/aht20-disconnected.json
python environment.py --simulate --fault busy --report reports/aht20-busy.json
python agent.py '读取当前温湿度' --simulate --offline-model --fault crc --report reports/agent-crc.json
```

实物测试时关闭串口程序并断电，再断开传感器，运行读取命令应报告通信错误。重新断电接好后，再运行同一命令应恢复读取。`--fault uncalibrated` 可验证模块未就绪状态。

## 接入真实模型

`agent.py` 使用 Chat Completions 函数调用接口，将 `read_environment` 工具提供给模型。工具返回真实数据或错误后，交由模型生成回答。每次最多 4 轮模型请求，每轮一个工具调用。

在本机配置 `OPENAI_API_KEY` 和 `OPENAI_MODEL` 环境变量。模型 ID 选择账号可用、支持函数调用的型号。运行在线模式会把用户指令及工具结果发送给 OpenAI API，并产生 API 用量。报告只保存工具结果和回答。

```powershell
python agent.py '读取当前温湿度' --simulate --live-model --report reports/agent-live-simulation.json
python agent.py '读取当前温湿度' --port COM5 --live-model --report reports/agent-live-hardware.json
```

报告的 `ok` 表示 Agent 流程成功结束，`measurement_ok` 表示最后一次测量结果。读取出错时，即使模型完成了解释，`measurement_ok` 仍为 false，命令退出码为 1。检查 `tool_trace` 确认实际调用工具。修正问题后重新运行命令复测。

目前已完成离线模型流程和模拟传感器测试。在线模型调用、开发板固件烧录、真实测量与断开恢复，均待进一步验收。

## 官方参考

- [AHT20 厂商手册](https://www.aosong.com/userfiles/files/media/AHT20%E4%BA%A7%E5%93%81%E8%A7%84%E6%A0%BC%E4%B9%A6%28%E4%B8%AD%E6%96%87%E7%89%88%29%20A5.pdf)
- [RP2040-Zero 教程](https://www.waveshare.com/wiki/RP2040-Zero)
- [MicroPython RP2 文档](https://docs.micropython.org/en/latest/rp2/quickref.html)
- [OpenAI 函数调用文档](https://developers.openai.com/api/docs/guides/function-calling)
