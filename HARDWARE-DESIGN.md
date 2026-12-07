# USB-C AI 硬件读写器 · Rev A 设计提案

状态：候选器件和 GPIO 分配，未绘制或导出读写器原理图、PCB、制造 BOM，也未上板验证。接口定义保留 v0.4；GPIO 编号均为 RP2040 的 GP 编号，不是封装焊盘或 Pico 排针编号。本版仅用于共地、低压、已知的台架设备，不是隔离探头，不热插拔、不连接车辆、工业现场或安全关键设备。

## 1. 候选电路与接口

| 模块 | 推荐方案 | 复核重点 |
|---|---|---|
| USB-C / 主控 | RP2040 + 外置 QSPI Flash、12 MHz 参考晶振，按 Raspberry Pi 官方最小设计。USB 2.0 UFP 设备，母座 CC1/CC2 各自下拉 5.1 kΩ 至地；两面 D+、D− 分别合并，USB 差分对加低电容 ESD，预留参考串联阻值。VBUS 仅给本机，3.3 V 稳压；BOOTSEL、RUN 和 SWD 保留。 | 母座双方向数据、CC 阻值、USB 走线/回流路径；依实际堆叠计算 90 Ω 差分线，不沿用别处线宽。记录整机峰值电流、稳压余量、USB 枚举前后的供电限制。 |
| J1 I²C | TCA9517A：A 侧接目标 VTref，B 侧接本机 3.3 V；SDA/SCL 开漏，EN 缺省低。B 侧本机上拉；A 侧默认依赖目标自行上拉，另留受控的可选上拉焊位。先以 100 kHz 短线验证。 | B 侧有静态低电平偏移，不串接相同缓冲器的 B 侧；对双方 VOL、上拉等效值、上升时间及反灌电流做台架验证，不把 400 kHz 数据手册能力当成实测。 |
| J2 UART | SN74AXC4T245 作为两组固定方向转换器，A 侧 3.3 V、B 侧 J2_VTref；两组各用一路，TX 为 A→B，RX 为 B→A，共用安全控制信号，未用输入固定到对应侧合法电平。 | /OE 上拉默认关；转换器禁用时 MCU 侧 RX 须有确定电平。TX/RX 是读写器视角。只接 1.8/3.3 V TTL，不接 RS-232 或 5 V。 |
| J3 SPI | SN74AXC4T774，A 侧 3.3 V，B 侧 J3_VTref；SCK/MOSI/CS 为 A→B，MISO 为 B→A，单件可逐通道设方向；/OE 默认禁用。 | 先让本机 SCK 达到目标 CPOL，CS 拉到非选中再开启；目标须有 CS 默认非选中上拉。首次台架用短线、100 kHz、单一目标及已知模式。 |
| J4 RS-485 | THVD1450 在 3.3 V 下做半双工；DE 硬件下拉禁发，/RE 默认低允许接收，串口真正空闲后再释放 DE；按对端说明核对 A/B 极性。 | 120 Ω 跨线终端独立物理开关，默认 OFF；只在端点启用。外部总线偏置需统一规划，首版不默认安装。 |
| J5 经典 CAN | MCP2515（3.3 V、独立 SPI/IRQ、先按 16 MHz 晶振评审）+ TCAN334（3.3 V）。STB 默认上拉进入待机，SHDN 固定低（本版不使用关断模式），TXD 默认隐性；固件正常启用先进入 Listen-Only，显式授权才发送。 | 核对 SPI 频率及振荡器在 3.3 V 下的时序表，实测位时间；120 Ω 独立物理终端默认 OFF。只支持经典 CAN，即使收发器支持更高速率也不代表支持 CAN FD。 |

依据：[RP2040 硬件设计指南](https://datasheets.raspberrypi.com/rp2040/hardware-design-with-rp2040.pdf)、[RP2040 数据手册及 GPIO 功能表](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf)、[TCA9517A](https://www.ti.com/product/TCA9517A)、[SN74AXC4T245](https://www.ti.com/product/SN74AXC4T245)、[SN74AXC4T774](https://www.ti.com/product/SN74AXC4T774)、[THVD1450](https://www.ti.com/product/THVD1450)、[MCP2515](https://www.microchip.com/en-us/product/MCP2515)、[TCAN334](https://www.ti.com/product/TCAN334)。

### 安全状态

- J1/J2/J3 使用三个独立的 VTref 输入，不互连、不供电。VTref 仅提供对应目标侧电平域和检测；I²C 目标侧拉电流由目标承担。为每路预留限流、欠压/过压切断和反向阻断，未满足 1.8 V 或 3.3 V 的限定窗口时不向转换器馈电。输入耐受范围、窗口电路与检测延时须在原理图评审锁定，不能只依赖 MCU 轮询 ADC。
- 逻辑使能为本机供电正常、对应 VTref 有效、固件主动武装的组合；窗口失效和复位应直接去使能。控制电压域、阻值容差、MCU 断电下的 ADC/ESD 漏电以及反向供电必须测量。设计中的“高阻”指没有主动驱动，终端或已装上拉另计，不能宣称绝对断路。
- 硬件禁止默认发送，固件默认只读。正式写入只允许已知设备的白名单字段；操作者本地确认、重复执行限制、写入回读和恢复均是验收项。断开 USB、串口超时或异常复位撤销武装。
- RS-485/CAN 未提供 galvanic isolation。两节点仅在台架上共地、限流供电；不得带电试插或把线缆阻抗、共模能力或 ESD 合规当成已验证。

## 2. GPIO 分配提案

| 功能 | RP2040 |
|---|---|
| J1 I²C0 | GP20 SDA，GP21 SCL；GP22 I2C_ARM；GP26 ADC0 测 J1_VTref |
| J2 UART0 | GP0 TX，GP1 RX；GP6 UART_ARM；GP27 ADC1 测 J2_VTref |
| J3 SPI0 | GP16 RX/MISO，GP17 CS（普通 GPIO），GP18 SCK，GP19 TX/MOSI；GP7 SPI_ARM；GP28 ADC2 测 J3_VTref |
| J4 UART1 | GP4 TX，GP5 RX；GP2 DE，GP3 /RE |
| J5 SPI1 | GP8 RX，GP9 CS（普通 GPIO），GP10 SCK，GP11 TX；GP12 IRQ，GP13 STB，GP14 CAN_RST；预留 GP15 状态指示 |

ARM 是正逻辑 MCU 请求，经硬件窗口联锁转换到 EN 或低有效 /OE；不是裸 GPIO 直接驱动所有启用端。USB、QSPI、SWD 用芯片专用信号；UART、SPI、I²C 的复用已与 RP2040 数据手册表 2 核对；固件板级定义固定前还要把 GP 编号与封装焊盘、实际器件方向及 ADC 模拟端交叉审查。

## 3. 端子与丝印

以下为供应商尺寸样本，不是已冻结的防误插生产 BOM。先用厂商尺寸图建立封装，然后选同系列有围挡、有实际编码能力的版本并做交叉插拔。不能以颜色代替机械防误插。

| 端子 | 位数/间距 | 丝印针序（板顶视角，从 1 脚） | 螺钉插头 / 板座样本，Phoenix Contact |
|---|---|---|---|
| J1 I2C | 4 / 3.50 mm | GND · VREF · SDA · SCL | [1840382 / 1844236](https://www.phoenixcontact.com/en-in/products/pcb-plug-mc-15-4-st-35-1840382) |
| J2 UART | 4 / 3.81 mm | GND · VREF · TX · RX | [1803594 / 1803293](https://www.phoenixcontact.com/en-ca/products/pcb-header-mc-15-4-g-381-1803293) |
| J3 SPI | 6 / 3.50 mm | GND · VREF · SCK · MOSI · MISO · CS | [1840405 / 1844252](https://www.phoenixcontact.com/en-sg/products/pcb-plug-mc-15-6-st-35-1840405) |
| J4 RS-485 | 3 / 3.81 mm | A · B · GND | [1803581 / 1803280](https://www.phoenixcontact.com/en-sg/products/pcb-plug-mc-15-3-st-381-1803581) |
| J5 CAN | 3 / 5.08 mm | CANH · CANL · GND | [1757022 / 1759020](https://www.phoenixcontact.com/en-gb/products/pcb-plug-mstb-25-3-st-508-1757022) |

J1/J3 和 J2/J4 分配不同机械编码（尤其检查短插头插进长板座）；若不能在同系列证明防误插，则更换系列并在打样前复核。标明 `USB-C HOST`、针 1 三角、终端开关的 `ON` 方向；逐针丝印不能被插头和导线遮蔽，按 1:1 装配纸样、Gerber 及实物三重核对。

## 4. 试制闸门和台架验收

| 闸门 | 真实证据（目前均待完成） |
|---|---|
| EDA 工程 | 创建嘉立创 EDA Pro 工程；电源/主控、逻辑端口、差分端口分图。同一版本导出原理图、PCB、BOM、封装或 JLC 料号及替代件、Gerber、DRC/电气审查记录、GPIO 表。确认 USB CC/ESD、参考电压联锁、所有默认禁能、端子键位和丝印后才可考虑打样。 |
| 空载及保护 | 不接目标，USB-C 正反向枚举，保留 VID/PID 和 CDC 日志。用电流受限的台架电源夹具分别测试两侧断电、目标 VTref 缺失、1.8 V、3.3 V、缓慢起落、窗口外输入（不超过经评审的额定范围）及 USB/MCU 复位。保存示波器图、空载电压和反灌电流读数；判据按审核后的电路限值填写。 |
| I²C 先验 | 已知、独立供电的 [TMP117](https://www.ti.com/product/TMP117) 测试板，ADD0 接地用地址 0x48。两种电压各验证 100 kHz、读取寄存器 0x0F（低 12 位应为 0x117，高 4 位单独记录为修订号）、记录带时间戳的温度、配置取消不变、只写已核准的易失字段、回读并恢复。不得把 EDA 网表结果或当前 Python 模拟当成实物结果。 |
| UART/SPI | UART 接独立对端并记录波特率/奇偶校验及双向字节；SPI 用已知外设及文档中的只读识别指令，记录模式、时钟、CS 和返回值。截取分析仪波形，不把本机回环当成外部节点。 |
| RS-485/CAN | RS-485 与另一独立半双工节点收发，保留最后停止位与 DE 释放波形。CAN 与已知对端同位速率，先监听，再安排两个启用节点检验 ACK；保留两端日志、终端开关状态、帧、超时和错误记录。 |

建议配套器材：USB-C 数据线、限流稳压电源、数字万用表和示波器、1.8/3.3 V 逻辑兼容的分析仪、已知 TMP117 测试板与独立 UART/SPI/RS-485/CAN 对端。不要对未识别的板卡实施探测或写入。
