# AHT20 一键程序写入与实物测试

适用 RP2040-Zero 与已焊排针的 AHT20＋BMP280 模块。先安装官方 MicroPython 固件，开发板以普通 USB 串口方式连接电脑，再运行 `AHT20-Board-Setup-v1.1.exe`。

1. 保持四根线连接正确，VDD→3V3、GND→GND、SDA→4、SCL→5。
2. 关闭占用串口的 Thonny、串口助手等程序。选择开发板对应的串口，本次检测到 COM3。
3. 点击“写入并测试”，保持 USB 连接，等待窗口结果。

工具首先验证设备报告为 MicroPython RP2040，再检查 I²C 地址 0x38。随后传输并逐字节核对 aht20.py、protocol.py、main.py，最后启用主程序并重启开发板。现有同名文件会先备份到本机 `%LOCALAPPDATA%/BoardDebugAgent/backups`。提交文件过程中如果出现可恢复错误，会尝试恢复原文件。

重启后通过 USB JSON 协议连续读取三次温湿度并检查 CRC。通过后显示真实温湿度，JSON 报告保存在 `%LOCALAPPDATA%/BoardDebugAgent/reports`。BMP280 的气压读取暂留待后续扩展。

如果未发现 0x38，先拔掉 USB，按实物丝印核对四根线，再连接重试。v1.1 修复了旧版同时检查保留位所致的误判，使用 Bit3（0x08）判断校准使能。需要时发送 BE 08 00 初始化，并输出实际状态。如果仍出现 calibration_required_status_0xNN，请保留该状态和日志，进一步确认模块版本。

本工具由用户在本机双击运行，使用当前 Windows 用户权限访问 USB 串口，无需管理员提权。当前 EXE 未签名。

已通过模拟传输、旧文件备份和提交失败恢复测试。真实开发板写入及三次采样由用户运行工具后验证，不能以模拟自检代替实物验收。

源码入口为 `board_setup.py`，依赖原项目的 `environment.py`、`host_cdc.py` 和 `firmware/`。开发环境中可使用以下命令自检。

```powershell
python -m pip install mpremote
python board_setup.py --self-test board-setup-test.json
```
