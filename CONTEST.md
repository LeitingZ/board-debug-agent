# 板卡调试助手（AI Agent）验收表

面向设备研发与样机调试，板卡调试助手根据测试需求和网表生成接线表、测试程序和配套接口板设计草稿。用嘉立创 EDA 导出的三份网表验证了 J3 的 SDA、SCL 交换与恢复。RP2040-Zero 通过 I²C 读取 AHT20，连续三次温湿度采样均通过 CRC 校验。网页实录展示 USB 串口实时同步。Google Gemini 3.1 Flash-Lite 实际调用 read_environment 工具，分析第 13 轮历史实测数据。网站仓库另提供正常采样模拟、CRC 故障拦截、网表改线三个可复现案例。

| 验收项 | 结果与证据 |
|---|---|
| 嘉立创 EDA 网表 | [改线前](evidence/jlc/before.json) J3.1/2 为 SCL/SDA，[交换后](evidence/jlc/swapped.json) 为 SDA/SCL，[恢复后](evidence/jlc/restored.json) 回到 SCL/SDA |
| 实物采样 | [串口报告](evidence/serial.json) 包含三次原始帧和时间戳 |
| 在线模型 | [Google Gemini 调用记录](evidence/gemini.json) 使用视频第 13 轮回放数据 16.684 °C、61.721 %RH，与前述三次采样分属不同批次 |
| 软件案例 | [网站自动验证](https://github.com/LeitingZ/board-debug-agent-web/actions/runs/48943334416) 通过，网站仓库运行 python verify_contest.py |
| 接口板 | 自动生成草稿，未经生产验证 |

## 从主仓库根目录复核网表

```powershell
python netlist.py evidence/jlc/before.tel --connector J3
python netlist.py evidence/jlc/swapped.tel --connector J3
python netlist.py evidence/jlc/restored.tel --connector J3
```

三次输出均为 review_required，退出码 2。信号位置变化已验证，J3.3 的 USB_GND 未被自动归类，J3 缺少独立 VTref，接线仍需人工核对。网表案例与开发板实物测试分别进行。

模型回答中关于无干扰的推断过强。CRC 通过仅说明该帧未检出传输错误。
