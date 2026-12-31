# P02 软件工具、版本与首次运行

核查日期：2026-12-31。目标为 Windows PC 上以最低额外成本运行可修改源码的 SITL；已有原生 Ubuntu/Linux 时可以复用。先运行命令行，不需要独立显卡/三维场景、真实遥控器或飞控板。

## 1. 工具选型与费用

| 工具 | 首轮选择及职责 | 成本/边界 |
|---|---|---|
| Windows + WSL2 + Ubuntu | 已有 Windows；建议 Ubuntu 24.04 LTS x86_64 专用开发环境（已有受支持的 Ubuntu 22.04 或原生 Linux 可在 E00 复核后复用） | 无新增软件许可费；先核实实际虚拟化能力、WSL 版本、可用内存/磁盘。WSL 安装可能需要管理员权限、重启及网络。 |
| Git + GNU C/C++ 编译工具、Waf | 上游官方安装脚本提供构建依赖；记录 Git、编译器、Python、子模块及构建日志 | 免费工具，真实下载、构建时间和空间待测；仅为主机 SITL 构建，不需首轮装 STM32 交叉工具链。 |
| **ArduPilot Copter SITL** | 上游参考 `Copter-4.7.2`（发布标签，Git 指向 `fb773567896014da007bca58358704d4a0d8516f`），内置 `quad` 物理模型、单实例；源码可研究 | GPLv3 系列许可，单独检出；技术基线候选，不宣称最新版或已可在本机运行，不选定实际飞控/构型。 |
| MAVProxy + pymavlink | 官方参考软件依赖；前者在本地控制虚拟对象并记录遥测，后者读取 MAVLink/日志等；使用同一环境 | MAVProxy GPLv3+；pymavlink 包含 LGPLv3+/GPLv3+ 等不同文件/生成代码许可。记录实装版本和适用许可，不将依赖源码重新标 MIT。 |
| Python 3 + NumPy + Matplotlib | Python 标准库即可做 E05/E06 最小计算；NumPy 做离线向量/指标，Matplotlib 离线出图（可 Agg 后端）。分析代码随实际日志模式再写；SciPy 按数值求解需要可选 | 免费、开放许可；准确包版本随 E00 记录，SciPy 并非首轮必需。原始日志只读，不联网控制真实硬件。 |
| Mission Planner（可选） | Windows 图形界面及其官方 Simulation/日志查看功能，可作体验或 WSL 安装困难时的独立备用参考 | 不需要首轮装；若使用，另记实际二进制版本/下载来源与实验配置，不把其默认下载版本当成本基线。MAVExplorer 是另一可选日志浏览工具，需要 GUI 时再安装对应依赖。 |
| PX4、Gazebo、ROS 2 等 | 后续需要比较飞控栈、外部物理模型、三维传感器/协同开发时再引入 | 初始任务只需 SITL 内置模型；不增加构建/兼容/学习成本。MATLAB/Simulink、商业仿真器均不要求。 |

**拟新增硬件及软件许可支出 ¥0**（复用 PC、免费工具；无订单或成交记录）。实际下载费用、耗电、磁盘、安装/开发时间未知，不视为零；建议 E00 先检查至少约 20 GB 可用存储、主机 8 GB RAM 或以上、有可用的 64 位 CPU/虚拟化（均为初始资源规划建议而非厂家最低保证，按实测调节编译并发、是否使用图形界面）。不因建议数字未达到就直接购置设备；先验证轻量命令行方案。若确需新增费用或硬件，另行审查，不在本轮决定购买。

SITL（Software In The Loop，软件在环）在 PC 中直接运行参考飞控软件并连接数字物理对象；无需真实 MCU。与只在 Python 中写力学方程相比，可以先取得成熟软件真实的状态/控制/保护记录；与先装完整三维仿真平台相比，配置更少。后续独立 Python 模型负责检验物理假设和算法；SITL 与自研离线试验互为参考，但不能直接视为相同模型、同等性能。

## 2. E00：安装前检查及版本记录

以下是面向用户现有 Windows PC 的待执行步骤，版本基线、脚本选项已查上游资料/源码；未在用户 PC 安装或运行。使用已有 Linux 时从 Ubuntu shell 步骤开始；先阅读脚本再执行。不要把终端的身份、绝对私人路径或凭据发到公开仓库。

### Windows PowerShell

先运行：
```powershell
wsl --status
wsl -l -v
wsl --list --online
```
已有合适 WSL2 Linux 可复用、无需重复装（若有重要既有开发环境，宜选专用 Linux 环境以避免依赖脚本改变原环境）。若尚未安装且在线列表提供 Ubuntu-24.04，可在管理员 PowerShell 执行下列命令并按 Windows 提示重启/首次初始化 Linux 用户：
```powershell
wsl --install -d Ubuntu-24.04
```
不主动改变系统代理、全局网络策略或防火墙开放端口。Windows 10/11 的 WSL 前置条件和手动安装见 T01；使用命令行无需 WSLg 或 X Server，图形界面按需另配。若未开启虚拟化或公司/学校策略限制，先记录受阻，不购买其他设备。

### Ubuntu（WSL2 或原生 Linux）shell

在 Linux 文件系统中独立检出上游，不放入 Highland UAV Git 仓库，也不放在 Windows 挂载盘的项目目录中。
```bash
uname -m
cat /etc/os-release
free -h
df -h "$HOME"
sudo apt update
sudo apt install git
mkdir -p "$HOME/src"
cd "$HOME/src"
git clone --branch Copter-4.7.2 --single-branch --recurse-submodules https://github.com/ArduPilot/ardupilot.git ardupilot-p02
cd ardupilot-p02
git rev-parse HEAD
git submodule status --recursive
```
预期 HEAD 为上表的完整 SHA；如果不匹配、子模块未初始化或下载失败，先核对来源/错误，不跳过证书验证或改用不明镜像。这个 tag/commit 已由公开 Git tag 核验，但完整项目尚未在用户 PC 下载或构建。

依 T02/T03 官方脚本安装主机依赖（不要以 root 运行整个脚本；脚本自行使用 apt/sudo）。本轮可显式跳过交叉编译工具链、图形、扩展和覆盖率依赖；确有缺失依赖再按官方说明补装。官方脚本会安装/调整系统包，可能移除 modemmanager/brltty 或修改 shell 配置，使用专用 Linux 环境并阅读提示；不要无审查地在重要已有环境中执行。以下选项已在指定上游 commit 的脚本中核对。
```bash
cd "$HOME/src/ardupilot-p02"
DO_AP_STM_ENV=0 SKIP_AP_GRAPHIC_ENV=1 SKIP_AP_EXT_ENV=1 SKIP_AP_COV_ENV=1 \
  Tools/environment_install/install-prereqs-ubuntu.sh
. "$HOME/.profile"
# Ubuntu 24.04 默认创建的环境（路径若不同，以安装脚本提示为准）：
source "$HOME/venv-ardupilot/bin/activate"
python3 -m pip install numpy matplotlib
python3 -m pip check
python3 -c 'import MAVProxy, pymavlink, numpy, matplotlib'
git --version
g++ --version
python3 --version
python3 -m pip freeze
command -v mavproxy.py
./Tools/autotest/sim_vehicle.py --help
```
已有不同 venv 时用实际 ArduPilot 环境；Ubuntu 22.04 官方脚本可能采用不同安装方式，要按对应环境记录位置与 Python 依赖，不盲目创建第二套或以 sudo pip 强装。安装图形/外部模块不是通过 E00 的必要条件；如果命令行方案缺依赖，查实际错误及上游指引。E00 记录系统/CPU/RAM/磁盘、已安装版本、构建/运行耗时、软件来源与许可证（含 apt/pip 项实际使用范围），不要提交机器私有路径或带凭据的 pip 输出。

## 3. E01：首次参考运行（仅模拟器）

启动前断开真实飞控、串口/无线设备，保存并关闭其他正在运行的 SITL 会话（实例 0 启动器有清理已有仿真任务的行为），关闭指向其他载具的地面软件；只使用专用本机虚拟链路，不建立外部 MAVLink 转发，也不开放公网/局域网端口。以下启动单一参考实例，禁用默认额外 UDP 输出及 WSL2 自动转发，不代表已自动限制底层监听套接字；仍须检查隔离（例如在另一 Ubuntu 终端运行 `ss -ltnp`、`ss -lunp`），不在可远程接入的网络环境中暴露仿真端口。首次运行可能编译数分钟或更久，实际时间待测。

```bash
cd "$HOME/src/ardupilot-p02"
# 根据 E00 使用实际 venv；24.04 默认：
source "$HOME/venv-ardupilot/bin/activate"
mkdir -p "$HOME/p02-runs"
RUN="$HOME/p02-runs/P02-E01-r01"
# 每次新的 run ID；若目录已存在，改用新 ID，不覆盖旧证据
mkdir "$RUN" && ./Tools/autotest/sim_vehicle.py \
  -v ArduCopter -f quad -S 1 -w --use-dir "$RUN" \
  --no-extra-ports --no-wsl2-network
```
`sim_vehicle.py` 构建 SITL 并运行内置模型/MAVProxy；首次不加 `--map`/`--console` 以免依赖地图、GUI 或 WSLg。当前版本 `--use-dir` 为状态/输出目录，`-w` 清除该次模拟参数持久状态并恢复参考默认值，**只用于独立新运行目录**。MAVProxy 由启动器连接实例 0 的本机 TCP 端点（默认 5760）；不连接真实串口或其他主机。用同一基线运行时，若无需要，不改变版本/构型/默认保护参数。

在出现 MAVProxy 提示符、参数加载完成和虚拟状态正常后，运行：
```text
status
param save baseline.parm
```
核对虚拟设备类型、心跳、模式、解锁状态、启动消息、实际参数及运行目录；仅有这些输出仍不能称已完成闭环。若 E01 成功，退出本次模拟器，使用新 run ID（如 P02-E02-r01）按同样命令启动。E02 只在已确认的仿真提示符中依次使用官方虚拟 Copter 参考操作：
```text
mode guided
arm throttle
takeoff 10
```
待正常预备检查通过，虚拟指令及时输入（若自动解除解锁则查状态、重新开始；不要绕过检查）。观测 [E02 名义判据](work-plan.md#21-名义闭环数据质量与退出标准e01e02)；然后在同一虚拟提示符输入：
```text
mode land
```
确认虚拟着地并正常解除解锁，保存所用参数/日志后退出 MAVProxy（命令行退出或 Ctrl+C），核对本实验的 SITL 进程结束、没有留下外部连接；需要时关闭本次独立仿真进程，不终止其他工作进程。三个重复实验都用独立新目录和基线参数。若不能进入状态、无日志或出现异常，按计划停止与记录，不用实机试飞排查。

## 4. E02–E06 数据准备

- P02 原始 SITL 仿真日志（通常 RUN 内的 `logs/*.BIN`）、MAVProxy 遥测记录（通常 `mav.tlog`）及参数快照按实际生成路径确认，不把路径示例当已经存在。记录 SHA-256、大小、时间区间、日志/消息版本、来源；保留所有原始运行。原始文件仅留在 P02 运行目录或仓库忽略的 data/raw；公开仓库只留无个人/敏感位置的可分享小型数据摘要。
- 数据读取优先用 pymavlink 对已有文件离线解析，再逐步编写 Python 指标脚本；文件/字段名、频率、单位以日志结构为准，不能只根据别版的消息定义硬写或把缺失填零。P02 第一条曲线是 E02 的相对高度、指令、姿态/模式随仿真时间；具体图表和代码在 E01/E02 获得数据后实现。
- 扰动、导航/遥控/电量故障必须先核实该参考版本的 `SIM_*` 输入参数、保护配置/超时、日志字段和模型支持性。每类分别在新软件运行中实施，无真实设备、无线发射或关闭保护的操作。可用 `param show SIM_*` 等读出实际支持的参数；不照搬另一版本/机型的写入参数。
- Python 自研模型/脚本在本项目 Git 目录实现，分开记录实际解释器/依赖版本；上游飞控源代码、第三方日志库和工具独立检出或安装，保持其许可。本项目 MIT 仅覆盖自己的源码/设计；今后若修改或分发 GPL/copyleft 代码或组合程序须核对相应许可证义务（第三方代码不因项目 MIT 而改变许可）。

## 5. 官方资料与核对依据

T01–T10 为本轮资料/候选判断来源，核对日期 2026-12-31。文档描述能力并非已运行的证据。
- **T01** [Microsoft · Install WSL](https://learn.microsoft.com/en-us/windows/wsl/install)：Windows 前置条件、安装及发行版选择。
- **T02** [ArduPilot · WSL 构建环境](https://ardupilot.org/dev/docs/building-setup-windows10.html) · [WSL 上运行 SITL](https://ardupilot.org/dev/docs/sitl-on-windows-wsl.html)。
- **T03** [ArduPilot · Linux/Ubuntu 构建环境](https://ardupilot.org/dev/docs/building-setup-linux.html) · [指定 commit 安装脚本](https://github.com/ArduPilot/ardupilot/blob/fb773567896014da007bca58358704d4a0d8516f/Tools/environment_install/install-prereqs-ubuntu.sh)：检出、子模块、依赖安装及选项。
- **T04** [ArduPilot · Copter-4.7.2 发布说明](https://github.com/ArduPilot/ardupilot/releases/tag/Copter-4.7.2) · [指定 commit 启动器源码](https://github.com/ArduPilot/ardupilot/blob/fb773567896014da007bca58358704d4a0d8516f/Tools/autotest/sim_vehicle.py)。已查询公开 tag 指向完整 SHA；未下载完整上游/构建 SITL。
- **T05** [ArduPilot · Using SITL](https://ardupilot.org/dev/docs/using-sitl-for-ardupilot-testing.html) · [Copter SITL/MAVProxy 教程](https://ardupilot.org/dev/docs/copter-sitl-mavproxy-tutorial.html) · [MAVProxy 命令手册](https://ardupilot.org/mavproxy/docs/getting_started/cheatsheet.html)。
- **T06** [MAVProxy](https://github.com/ArduPilot/MAVProxy)、[pymavlink](https://github.com/ArduPilot/pymavlink)、[ArduPilot 许可证文本](https://github.com/ArduPilot/ardupilot/blob/fb773567896014da007bca58358704d4a0d8516f/COPYING.txt)、[MAVExplorer 文档](https://ardupilot.org/mavproxy/docs/analysis/mavexp.html)：工具、许可及日志能力。
- **T07** [Python](https://www.python.org/) · [NumPy](https://numpy.org/) · [Matplotlib](https://matplotlib.org/) · [SciPy](https://scipy.org/)：离线计算和可视化，确切实装版本在 E00 记录。
- **T08** [Mission Planner Simulation](https://ardupilot.org/planner/docs/mission-planner-simulation.html)：可选独立备用途径。
- **T09** [参考版本 CTUN 日志定义](https://github.com/ArduPilot/ardupilot/blob/fb773567896014da007bca58358704d4a0d8516f/ArduCopter/Log.cpp) · [SITL Aircraft 源码](https://github.com/ArduPilot/ardupilot/blob/fb773567896014da007bca58358704d4a0d8516f/libraries/SITL/SIM_Aircraft.cpp)：源码有目标/实现高度、空气密度计算等条目；这只是 E02/E05 实际字段/力学耦合核实的起点，不能凭源码片段宣布完整模型能力。
- **T10** [U.S. Standard Atmosphere, 1976（NASA/NOAA）](https://ntrs.nasa.gov/citations/19770009539) · [NASA 对流层模型说明](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/earth-atmosphere-equation-metric/)：E05 理想大气模型来源（不代表现场气象、器件性能或允许飞行工况）。
