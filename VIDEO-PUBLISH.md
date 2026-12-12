# 板卡调试助手｜从网表改线到 AHT20 实测与 Gemini 分析

#嘉立创EDA AI生态热身赛

面向设备研发与样机调试，板卡调试助手根据测试需求和网表生成接线表、测试程序和配套接口板设计草稿。用嘉立创 EDA 导出的三份网表验证了 J3 的 SDA、SCL 交换与恢复。RP2040-Zero 通过 I²C 读取 AHT20，连续三次温湿度采样均通过 CRC 校验。网页实录展示 USB 串口实时同步。Google Gemini 3.1 Flash-Lite 实际调用 read_environment 工具，分析第 13 轮历史实测数据。网站仓库另提供正常采样模拟、CRC 故障拦截、网表改线三个可复现案例。

视频前段展示软件示例，中段展示真实硬件，末段根据 Gemini 调用日志制作。补充说明：单帧 CRC 通过仅表示未检出差错，无法证明通信长期稳定。

源码 https://github.com/LeitingZ/board-debug-agent

体验 https://board-debug-agent-web.onrender.com/
