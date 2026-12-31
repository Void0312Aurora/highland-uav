# P02-E04 运行前方案

HEI；HUA-ACCEPTANCE V0.3；`P02-CANDIDATE-2026-12-31-v01`。Copter-4.7.2 `fb773567896014da007bca58358704d4a0d8516f`、QUAD/PLUS、1×、合成 HOME；沿用 E02 固件及默认文件指纹、MAVProxy 1.8.74 / pymavlink 2.4.50。每次新目录、独立 HOME、洁净 EEPROM、只开隔离回环且无外部路由。解锁前核对 E02 全部 1370 项参数；`SIM_WIND_T=0`、`SIM_WIND_SPD=0`。仅 E02 r03–r05 作历史名义对照；不导入 E03 风设置。

| 工况 | 固定版保护与模拟输入 | 验证证据及预期分支 |
|---|---|---|
| N00、R01–R03 | 零风，无故障，验证 RC、GNSS、EKF、监测电压、预臂。 | 严格 E02：GUIDED，60 s 内到 9–11 m；连续观测 ≥31 仿真秒（样本间隔 ≤1 s）；证实在空中后正常 LAND，60 s 内着地和自动解除解锁。 |
| F01 | `SIM_RC_FAIL=1` 停止 RC 伪接收机出帧，保持 GCS；`FS_THR_ENABLE=1, RC_FS_TIMEOUT=1 s, FS_THR_VALUE=975 μs`（低油门是另一触发路径），`FS_OPTIONS=16` 不允许继续 GUIDED，`FS_GCS_ENABLE=0`。 | ACK 与帧停止分开；仅读自身 SITL 子进程接收帧时标，间隔 ≥200 ms；观察 Radio Failsafe、RC health、自动 RTL（`MODE.Rsn=3`），源代码规定 RTL 进入失败才备用 LAND。RTL 标称 15 m、最小爬升 0、圆锥斜率 3、停留 5 s、最终高度 0；在起点悬停，和 20 m/25 m 限制兼容。 |
| F02 | `SIM_GPS1_ENABLE=0`，只令模拟首个 UBX 接收机失去有效定位，仍可有 GPS 报文。EK3 源 1 的水平位置和 XYZ 速度来自 GPS、高度气压/航向罗盘；源 2/3 无水平位置和速度。`FS_EKF_THRESH=0.8, FS_EKF_FILT=5, FS_EKF_ACTION=1`；需满足源码方差判据和连续计数。`FS_DR_ENABLE=2, FS_DR_TIMEOUT=30 s` 仅在 EKF 宣告 dead reckoning 时适用，位置型模式下尝试 RTL。 | GPS_RAW_INT fix <3；单列 EKF 有效性、方差、航位推算和超时；保护事件及模式原因 `6`（EKF）或 `50`（DR）；自动 LAND、DR RTL 或 RTL 不可进入而降落分别记录。未达到保护条件时不得计通过。 |
| F03 | `BATT_MONITOR=4`、`BATT_FS_VOLTSRC=0`，`BATT_LOW_VOLT=10.5 V, BATT_LOW_TIMER=10 s`，低容量/临界电压/临界容量阈值 0；`BATT_FS_LOW_ACT=0, BATT_FS_CRT_ACT=0`。仅写 `SIM_BATT_VOLTAGE=10.0 V`，`SIM_BATT_CAP_AH=0`；同时可能影响仿真驱动，并非电芯放电。 | 从监测包电压低于 10.5 V 起计，结合 BAT 监测电压、电流和耗量；预期 `Battery 1 is low`，只有告警。之后单独标注人工 LAND，不能计为自动低电量保护。若需要自动动作，待批准后另立隔离候选仅设 `BATT_FS_LOW_ACT=1`（LAND）；阈值、计时不改。 |

顺序 N00 → F01 → R01 → F02 → R02 → F03 → R03，失败不覆盖。F01–F03 在严格 E02 悬停结束、空中、GUIDED、原始监测量正常后才注入。`SYSTEM_TIME.time_boot_ms` 取自 `AP_HAL::millis()`，与 DataFlash `TimeUS` 对照；不使用 GNSS/UTC。记录最后时钟及观测龄；以 `SIM_STATE` 动力学绝对位置减去合成 HOME 独立监控 20 m 高度和 25 m 水平距离。实际输入起算检测期限 15/90/45 s；正常终止 60 s，单次故障全过程 180 s，另有独立墙钟期限。重要流丢失、越界、异常保护或超期即停止；仅真值和安全遥测可信时人工 LAND。触地并自动解除解锁后恢复输入，不强行复位保护标志。下一试验全新实例，恢复与前一故障分开判断。

源码以固定提交的 `ArduCopter/{radio,events,ekf_check,mode_rtl}.cpp`、`libraries/AP_RCProtocol/AP_RCProtocol_UDP.cpp`、`libraries/SITL/{SIM_GPS,SIM_Frame}.cpp` 及 `libraries/AP_BattMonitor/` 为准。官方机制参考：[RC](https://ardupilot.org/copter/docs/radio-failsafe.html)、[EKF](https://ardupilot.org/copter/docs/common-ekf-inav-failsafe.html)、[DR](https://ardupilot.org/copter/docs/deadreckoning-failsafe.html)、[电池](https://ardupilot.org/copter/docs/failsafe-battery.html)。
