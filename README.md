# 板卡调试助手（AI Agent）

嘉立创 EDA AI Agent 赛道项目的 M1 原型，涵盖网表解析、串口通信接口和三种总线模拟演示。

## Windows 快速开始

在仓库根目录打开 PowerShell，使用 Python 3 运行以下命令。

```powershell
python -m unittest discover -s tests -v
python netlist.py fixtures/tmp117-before.tel --connector J1
python netlist.py fixtures/tmp117-after.tel --connector J1
python host_cdc.py --simulate
'SEND' | python bus_demo.py rs485 '01 03 00 00'
'SEND' | python bus_demo.py can --id 0x123 '11 22'
```

## 验收状态

| 项目 | 当前结果 | 后续验收条件 |
|---|---|---|
| 网表解析 | 10 项自动化测试通过。另用嘉立创 EDA 导出网表识别了 J3 的 SDA/SCL 交换和恢复，地线和 VTref 仍需核对。 | 使用源工程核对连接器引脚及电压参考。 |
| I²C | 模拟读得 TMP117 芯片 ID `0x0117` 和 `24.0 °C`。 | 读取真实 TMP117 芯片 ID 并记录温度。 |
| RS-485 | 模拟字节回环通过。 | 真实 Modbus RTU 应答的地址、功能码、CRC 和寄存器值符合预期。 |
| CAN | 模拟标准帧和扩展帧回环通过。 | 真实节点在规定时间内返回预期 ID 和数据。 |
| AI Agent | 模型调用工作流待实现。 | 自然语言触发工具调用，生成测试报告，并根据反馈完成故障复测。 |

`eda/` 和 `fixtures/` 提供 KiCad 示例及其导出样本。[串口协议](CDC-PROTOCOL.md)说明主机与接口板的通信约定，[硬件设计](HARDWARE-DESIGN.md)记录设计方案。
