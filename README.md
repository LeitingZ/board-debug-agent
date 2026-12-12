# 板卡调试助手（AI Agent）

#嘉立创EDA AI生态热身赛

面向设备研发与样机调试，把测试需求、EDA 网表和真实板卡通信串起来。

在线工作台：https://board-debug-agent-web.onrender.com/  
网站源码：https://github.com/LeitingZ/board-debug-agent-web  
[目标验收表与提交材料](CONTEST.md) · [AHT20 上手说明](AHT20-START.md) · [视频发布信息](VIDEO-PUBLISH.md)

## 已实现

- 网表解析与连接器接线映射；修改 SDA/SCL 网络后可比较引脚变化。
- RP2040-Zero + AHT20 MicroPython 固件、Windows 写入工具、温湿度读取和 JSON 报告。
- 电脑客户端与受限工具调用 Agent；离线固定流程与在线 API 模式分别标识。
- I²C、RS-485、CAN 模拟案例。模拟结果不作为这些总线的实物验收。
- 网站可输入测试需求、导入部分 EDA 数据、生成测试程序和配套测试接口板设计草稿。

用户 2026-12-11 实物截图显示 AHT20 连续三次读取成功：19.267℃/52.222%RH、19.287℃/52.234%RH、19.287℃/52.259%RH，CRC 均通过。此记录来自截图，尚需归档原始 JSON；[证据说明](evidence/aht20-user-confirmed.md)。

## 实物快速开始

接线：模块 VDD→RP2040 3V3，GND→GND，SDA→GP4，SCL→GP5。使用支持数据传输的 USB-C 线。实际串口号以设备列表为准。

```powershell
python -m pip install -r requirements.txt
python environment.py --port COM3 --count 3 --interval 1 --report reports/aht20-live.json
```

固件安装见 [BOARD-SETUP.md](BOARD-SETUP.md)。AHT20-Board-Setup-v1.1 修复了校准状态位判断，接受 CAL 位有效且保留位为 0 的状态。BMP280 暂未参与采样。

## 软件验证

```powershell
python -m unittest discover -s tests -v
python netlist.py fixtures/tmp117-before.tel --connector J1
python netlist.py fixtures/tmp117-after.tel --connector J1
python environment.py --simulate --count 3 --interval 1 --report reports/aht20-simulation.json
python agent.py "读取温湿度并解释结果" --simulate --offline-model --report reports/agent-offline.json
```

2026-12-12 本仓库 31 项测试通过。网站另有 Python 与浏览器串口回归检查，以及 `verify_contest.py` 三案例复现入口，运行方式见网站仓库 README。

## 在线 Agent

在本地配置 `OPENAI_API_KEY` 与实际可用的 `OPENAI_MODEL`，然后运行：

```powershell
python agent.py "读取板卡当前温湿度并解释测试结果" --port COM3 --live-model --report reports/agent-live.json
```

密钥留在本地，录屏时隐藏密钥。只有记录了真实模型调用及工具返回，才算在线 Agent 验收通过。离线模式使用固定调用流程，不会请求模型。

## 当前边界

- 板载 3.3V 是接线供电方案，不是 VTref 电压实测，也没有隔离或自动保护的实物证明。
- 嘉立创 EDA 真实接入需要保留自己的源工程、导出网表和修改前后输出；仓库 KiCad 样例用于软件回归。
- 网站生成的 PCB、原理图、BOM 和项目 JSON 为设计草稿，需完成封装引脚复核、ERC/DRC 和原生导入验证。
- 在线模型实测记录、最终演示视频发布链接和新版网站实物复测仍需补齐。
