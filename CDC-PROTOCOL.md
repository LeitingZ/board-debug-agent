# USB CDC v1 试验协议（尚未部署到板卡）

主机代码：`host_cdc.py`。无实体板卡时运行 `python3 host_cdc.py --simulate`；
串口端点实验命令是 `python3 host_cdc.py --port /dev/ttyACM0`（需安装 pyserial，且固件必须先实现此协议；未验证）。
不通过 AI 或网表自动执行物理写入，不支持任意地址或扫描。

- 每条请求、回复都是一行 UTF-8 JSON；版本 `v:1`，回复回显请求整数 ID，串行传输。回复上限 512 字节，主机读写超时 2 秒。
- 请求 `op`：`info`、`vref`、`read_tmp117`。只读示例在 0x48 请求 ID 寄存器 0x0F 和温度寄存器 0x00。成功回复 `{"v":1,"id":1,"ok":true,"result":{...}}`；失败回复 `{"v":1,"id":1,"ok":false,"error":"..."}`。
- `info` 返回设备身份和 protocol；`vref` 返回 mv、valid、target_powered_by_bridge；read 返回 16 位 value。有效电压窗口是原型阈值，不是电气定稿。固件仍须独立检查 VTref，并在参考无效/失电时关闭目标侧驱动；主机检查不能代替硬件保护。
- 待实现固件状态：USB 枚举、自检、默认高阻、I²C 重复起始与超时、参考电压掉线、可重复错误码；连接真实目标先读器件 ID 再读温度。现有模拟器不证明这些实物行为。
