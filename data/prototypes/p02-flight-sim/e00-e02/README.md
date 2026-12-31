# P02-E00–E02 · HEI 原生 Linux 实验记录

2026-12-31；项目 V0.3 起点 `e96dc2440b1e51897876c98d250f9b96f01d1ec0`，配置 `P02-CANDIDATE-2026-12-31-v01`。本记录只评价单实例纯软件台架的 E00–E02；项目、S3、M5 以及 P02 完整 bench 不因此通过。E03–E06 未执行，不修改 P01、不形成机载 BOM 或真实飞行许可。

## E00 · 环境与构建（inspection）

| 项目 | 实际记录 |
|---|---|
| 主机 | Ubuntu 26.04.1 LTS 原生 Linux，x86_64，内核 `7.0.0-38-generic`；双 Xeon E5-2696 v4 @ 2.20 GHz，44 核 / 88 逻辑 CPU |
| 内存、存储 | 121 GiB RAM（首次盘点约 114 GiB 可用），8 GiB swap；ext4 初始 52 GiB 可用，构建后盘点 49 GiB 可用（根分区 95% 已用） |
| 已有 / 实用工具 | Git 2.53.0、Make 4.4.1、CMake 4.2.3、Ninja 1.13.2；复用 GCC/G++ 13.4.0 + CPython 3.12.3 + `uv` 0.12.13，新建独立 venv，不替换系统 GCC 15.2 / Python 3.14.4 |
| 实装 Python 包 | MAVProxy 1.8.74、pymavlink 2.4.50、EmPy 3.3.4、NumPy 2.6.0、Matplotlib 3.11.2；全部 22 项见[版本锁定](requirements-linux-py312.txt)和[许可元数据](python-license-metadata.tsv)，依赖检查通过 |
| 参考源码 | ArduPilot 官方 `Copter-4.7.2`（ArduCopter 固件显示 `4.7.2`），Git `fb773567896014da007bca58358704d4a0d8516f`；[21 项递归子模块](ardupilot-submodules.txt)均检出对应 gitlink。ArduPilot / MAVProxy 保持各自 GPL 许可，项目未复制第三方代码或二进制 |
| 构建 | `./waf configure --board sitl`，GCC 13，约 2.13 s；`./waf copter -j12` 约 101.77 s，`time -v` 最大 RSS 314900 KiB（非 12 个子进程峰值之和）；输出 5,636,904 bytes，SHA-256 `9d606d8a3a1f70edee357304a22afb1449ccd4a26229f4b0f53abb0ccac3da02` |
| 资源 / 支出 | 参考树含构建约 1.5 GiB、venv 约 336 MiB、下载缓存约 187 MiB；源码首次下载 379.81 s、隔离依赖安装 117.12 s。未记录独立网络流量总量，与落盘大小不同；无采购或新增软件许可费，不把工作时间当零 |

参考默认参数文件 `Tools/autotest/default_params/copter.parm` SHA-256 `5e01345b45d1c6190b28bece5638bbdd4cf1cce35e05bbbf480ab24d2b51aa0e`。未安装 WSL、Gazebo、ROS 2、STM32 工具链；不运行会修改系统配置的全量安装脚本，未安装、移除或升级系统包。更完整的步骤见[实际复现命令](../../../../prototypes/p02-flight-sim/experiments/README.md)。

HEI 原有 Clash/Mihomo 链路访问 GitHub、PyPI 超时，未找到“智联云”可核实的 Linux 启动入口，且管理 SSH 依赖中转。下载阶段改用临时、仅回环的 SSH 中转，通过原站 HTTPS 获取公开源码/软件包，完成后关闭并核对监听消失；没有停用现有 Clash、重写系统代理或变更管理链路。递归下载曾因中转连接中断后在原 checkout 续传，校验全部 gitlink 后才构建。首次未锁定的 MAVProxy 包解析出 VTK/OpenCV，因此取消该安装，明确锁定无图形重依赖的 1.8.74；未把缺依赖的失败写成已安装。

## E01/E02 · 配置、信号与边界（simulation）

- 上游 `sim_vehicle.py -f quad` 对应的内置 `QUAD/PLUS`（`--model +`），`FRAME_CLASS=1`、`FRAME_TYPE=0`、`SIM_SPEEDUP=1`、`SIM_WIND_SPD=0`、`ARMING_SKIPCHK=0`；未修改参考保护参数。位置为合成的虚拟起始点（起始模型 MSL 高度 15 m），不是实际地点；未设置可追溯的随机种子。
- 每次新运行目录、专用进程 HOME 和清空的仿真 EEPROM。SITL 与 MAVProxy 用 namespace 内 `127.0.0.1:5760`，测试程序仅用 namespace 内 `127.0.0.1:14550` 与 MAVProxy 交换数据。每次实际检查 namespace 只有 loopback 且无外部路由；SITL 自带的 namespace 内通配监听不对宿主可见，宿主亦核查无相应监听。没有配置真实串口、硬件或外部转发。
- E01 不解锁，读取实际固件版本、心跳/模式、完整 MAVProxy `mav.parm`，确认 ArduCopter `MAV_SYS_STATUS_PREARM_CHECK` 健康并保存 tlog。默认 `LOG_DISARMED=0`，E01 无飞行 BIN 是预期；E02 两种日志俱全。具体时点与日志量见[资源与复算记录](analysis-audit.json)及[原始文件索引](raw-manifest.json)。
- E02 软件目标为相对起始地面 10 m；`POS.RelHomeAlt`（m）与 `GLOBAL_POSITION_INT.relative_alt`（mm → m）是估计；`CTUN.DAlt` / `CTUN.Alt` 分别是控制器目标与估计，采用 EKF 原点参考，不替代相对起始地点的判据；`SIM.Alt` 是真值，减去解锁后、起飞前 1.5–0.2 仿真秒内的真值中位数后得到相对地面真值。`ANG.DesRoll/DesPitch/DesYaw`、`ANG.Roll/Pitch/Yaw` 分别为目标/控制侧估计，`SIM.Roll/Pitch/Yaw` 为仿真真值，角度为度；偏航误差作 ±180° 环绕。此版本使用 `ANG` 分离目标/估计字段，不套用旧版 `ATT` 字段名。
- DataFlash `TimeUS` 与 MAVLink `time_boot_ms` 使用同一启动时钟；命令阶段记最近一帧位置的启动时间而非 SSH/墙钟，约含一帧（约 0.1 s）的标记滞后。悬停平均/RMS 为有效近规则等权样本，表内报告实际最大时间缝；估计减真值误差用相邻真值点线性插值。95% 高度响应是补充指标，非替代计划的 9–11 m、60 s/≥30 s 和着地/自动解除解锁条件。

## 诊断与复跑

- `P02-E02-r01`：健康预臂位最初是在 STABILIZE 下取得，切至 GUIDED 后常规解锁被拒绝，日志为 `Arm: Need Position Estimate`。按失败保留，无起飞或飞行 BIN。后续等待 GUIDED 下 EKF 的绝对位置、预测位置、速度及预臂状态稳定后再下常规指令，不绕过任何检查。
- `P02-E01-r01/r02`、`P02-E02-r01/r02`：MAVProxy 1.8.74 退出存在 daemon 日志线程竞争。E02-r02 确有完整名义动作且可读，但停止时有线程异常，因此不计正式三次。之后先停 SITL，再通过独立适配器排空并 join 日志线程；只适配退出，不修改上游固件、协议、参数或控制逻辑。失败和中间运行同样保留原件。
- `P02-E01-r03` 复核首次运行；`P02-E02-r03/r04/r05` 为同一最终实验脚本与初始条件下依次启动的正式三次；详见[名义判据和数值](summary.json)。汇总审核会重算同一组日志、检查原始 SHA-256 不变、独立复算高度 RMSE 并验证缺失悬停标记的输入被拒绝。

## E02 · 三次正式运行

| Run | 进入 9–11 m (仿真 s) | 窗长 (仿真 s) | 估计高度范围 (m) | 估计 / 真值对 10 m 的 RMSE (m) | 最大缺口 (仿真 s) | LAND → 着地且自动解除解锁 (仿真 s) |
|---|---:|---:|---:|---:|---:|---:|
| P02-E02-r03 | 6.10 | 31.00 | 9.142–10.010 | 0.086 / 0.112 | 0.101 | 22.60 |
| P02-E02-r04 | 6.10 | 31.00 | 9.144–10.007 | 0.086 / 0.108 | 0.102 | 22.50 |
| P02-E02-r05 | 6.10 | 31.00 | 9.142–10.010 | 0.086 / 0.112 | 0.101 | 22.60 |

三次估计高度均值的极差为 0.000824 m，三次仿真真值均值的极差为 0.00448 m；两者是相同模型和条件下的重复性，不是实机精度。E01-r03 在 16.58 s 墙钟首次同时取得心跳与位置，24.78 s 确认预臂就绪，导出 1,370 项参数和 178,768 bytes tlog。全部原始运行目录约 29 MiB；派生分析约 1.9 MiB，三组读/绘 3.02 s、最大 RSS 138,940 KiB；复算/负例审核 4.07 s、最大 RSS 138,316 KiB。

## 证据、下一步

[图 r03](P02-E02-r03.png) · [图 r04](P02-E02-r04.png) · [图 r05](P02-E02-r05.png) · [汇总 JSON](summary.json) · [复算与运行资源](analysis-audit.json) · [SHA-256 原始索引](raw-manifest.json) · [复现与分析程序](../../../../prototypes/p02-flight-sim/experiments/README.md) · [V0.3 bench 逐项审查](../../../acceptance/p02-bench.json)。索引路径相对独立的实验根目录，原始 BIN、tlog、参数与失败记录不入公开 Git；派生完整 CSV 留在同一实验根的 `analysis/`。

仅在本轮名义对照满足门槛后才具备开始 E03 的基础。E03 仍须在注入前记录风输入语义/方向/起始条件和终止标准，用 r03–r05 的实测误差和模式作零风对照。故障保护、复杂环境/高原模型、离线自研与真实硬件全留待相应阶段验证，不从本轮外推。
