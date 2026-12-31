# P02-E00–E02 · 原生 Linux 复现

仅用于独立的纯软件台架。此脚本支持指定的 Copter-4.7.2 和 MAVProxy 版本；不要传入真实飞控、真实串口、外部仿真器或其他网络端点。以[工作计划](../work-plan.md#21-名义闭环数据质量与退出标准e01e02)为判据；如果检查失败，保留其运行目录，不能强制解锁、修改保护参数或用新记录覆盖失败。

## E00

优先复用 Git、原生 C/C++ 编译器、`uv`、Python。HEI 实测使用 GCC/G++ 13.4.0、CPython 3.12.3，不更改其他应用的系统 Python。先建一个不属于项目 Git 树的 `$LAB`，并选择目录所在磁盘（不要把运行数据放到系统空间不足的分区）。需自行保证上游 HTTPS 可用；本方案不要求调整全机网络、安装 GUI 套件或安装硬件交叉工具链。

```bash
# 在项目根目录执行，LAB 须为新的专用目录。
LAB="$HOME/p02-lab"
mkdir -m 700 "$LAB"
cp prototypes/p02-flight-sim/experiments/{run_in_netns.sh,run_quad_smoke.py,mavproxy_drain.py,analyze_quad_smoke.py,audit_nominal.py} "$LAB/"
cp data/prototypes/p02-flight-sim/e00-e02/requirements-linux-py312.txt "$LAB/"
cd "$LAB"
git clone --depth 1 --single-branch --branch Copter-4.7.2 https://github.com/ArduPilot/ardupilot.git ardupilot
git -C ardupilot describe --tags --exact-match --match Copter-4.7.2 HEAD
test "$(git -C ardupilot rev-parse HEAD)" = fb773567896014da007bca58358704d4a0d8516f
git -C ardupilot submodule update --init --recursive --depth 1 --jobs 4
git -C ardupilot submodule status --recursive
uv venv --python /usr/bin/python3.12 venv-headless
uv pip install --python venv-headless/bin/python -r requirements-linux-py312.txt
uv pip check --python venv-headless/bin/python
(
  . venv-headless/bin/activate
  cd ardupilot
  export CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13
  /usr/bin/time -v ./waf configure --board sitl
  /usr/bin/time -v ./waf copter -j12
)
```

## E01 与 E02

以下升权只用于创建本次实验的临时 network namespace 并在其中启用 loopback，随后降回运行者账号。若没有该权限则停止，不能退回宿主机监听；不修改宿主防火墙或网络配置。脚本使用 `sim_vehicle.py -f quad` 同款 `+` 内置模型和默认参数文件，但直接启动编译产物与 MAVProxy，避免启动器按进程名清理其它任务。无额外 UDP 输出；第二个本机端口仅在本次 namespace 内做采集及经 MAVProxy 的测试命令。

```bash
cd "$LAB"
bash run_in_netns.sh e01 P02-E01-new01
# 先检查 E01 的预臂、参数、心跳和退出，再执行第一轮 E02 并核对结果。
bash run_in_netns.sh e02 P02-E02-new01
venv-headless/bin/python analyze_quad_smoke.py analysis-first --target-m 10 runs/P02-E02-new01
# 首次数据无异常后才继续；以下 run ID 必须为不存在的新目录。
bash run_in_netns.sh e02 P02-E02-new02
bash run_in_netns.sh e02 P02-E02-new03
venv-headless/bin/python analyze_quad_smoke.py analysis --target-m 10 \
    runs/P02-E02-new01 runs/P02-E02-new02 runs/P02-E02-new03
venv-headless/bin/python audit_nominal.py "$LAB" --e01 P02-E01-new01 \
    P02-E02-new01 P02-E02-new02 P02-E02-new03
```

- 任务全程保持默认保护；只发标准 MAVLink 指令，GUIDED 下须观察到位置估计和预臂状态就绪才发常规解锁。仅分别请求增加 `EXTENDED_SYS_STATE` 和 `EKF_STATUS_REPORT` 的遥测频率，不写飞控参数。
- 不把 `MAVProxy 1.8.74` 的正常模块卸载退出值 `1` 当运行失败；退出适配器仅排空它的日志线程，另行把线程异常、进程崩溃、日志缺失识别为失败。SITL 在实验结束后使用 SIGINT 停止，不需 sudo 运行飞控代码。
- `runs/` 存原始日志、完整 `mav.parm`、事件 CSV、监听/路由快照和资源数据，`analysis/` 存派生图、CSV 和摘要。若脚本报错，仍保留 `runs/` 和 `evidence/` 再排查。测试只采集仿真状态，不发外部报文或授权实际飞行。

## E03 · 匹配水平风对照（仅在原生 Linux）

见[运行前计划](../../../data/prototypes/p02-flight-sim/e03/plan.md)。直接复用 HEI 上 E02 的构建、环境与原始零风记录，不下载或重构固件。原 E02 路径及严格高度判据不变。E03 另设固定窗口记录越界，不把越界后重新入带当作新的观测起点。

在已有 `$LAB` 与项目根目录分别准备；`$LAB/runs/P02-E02-r03/mav.parm` 是经原始清单校验的完整快照。以下工具留在独立实验根，不把大文件复制回公开 Git。预先登记计划、选定全新 ID，再顺序运行。发现异常不要自动跨过检查或重用旧目录。

```bash
EXP=prototypes/p02-flight-sim/experiments
cp "$EXP"/{run_in_netns.sh,run_quad_smoke.py,e03_wind.py,e03_gate.py,analyze_e03.py,audit_e03.py} "$LAB/"
cp data/prototypes/p02-flight-sim/e03/plan.md "$LAB/evidence/e03-plan.md"
cd "$LAB"
venv-headless/bin/python e03_wind.py ardupilot evidence/e03-fdm-layout.json
bash run_in_netns.sh e03 P02-E03-W00-r01 0
venv-headless/bin/python e03_gate.py runs/P02-E03-W00-r01
bash run_in_netns.sh e03 P02-E03-W02-r01 2
venv-headless/bin/python e03_gate.py runs/P02-E03-W02-r01
bash run_in_netns.sh e03 P02-E03-W04-r01 4
venv-headless/bin/python e03_gate.py runs/P02-E03-W04-r01
# 检查前三组没有未解释的安全关键异常后再逐次运行/检查后续重复。
# 每个新目录都须先运行 e03_gate.py 通过，然后开展下一次。
```

- `SIM_WIND_T=1` 与本组 `SIM_WIND_SPD` 通过启动 defaults 文件预设，正常 MAVLink 读回；除它们外，完整 1370 项初始快照必须和 E02 相同。用旧剖面测试非零风会引入随高度变化的风，不能认为是设定值大小的稳定风。
- `e03_wind.py` 只用现有构建的头文件/编译标志编译一个布局辅助程序，不改源、不重编 ArduCopter。观测器确认二进制 SHA 和已启动子进程的 `/proc/<pid>/exe`，只允许父进程打开该 SITL 子进程的 `/proc/<pid>/mem` 为只读，采集 `SITL::SIM::state` 的 FDM 时间、`wind_ef` 向量和 `height_agl`。读取前后时间戳一致才接受样本；若权限或布局不符直接停止，**不关闭 ptrace/Yama 保护、不用 root 读取进程**。采样是近似快照，不做全步积分。
- 每次验证运行中 FDM 风、MAVLink/机载日志、DataFlash 风参数、着地和退出，`audit_e03.py` 在原始目录外复算；历史 E02 使用原分析与新统一窗口各算一遍，不并入匹配组。完整执行目录对应 `$LAB/project` 为同一项目的副本，用其中已发布的 E02 SHA-256 清单和摘要作审计对照。

```bash
export MPLCONFIGDIR="$LAB/analysis-mplconfig"
runs=(runs/P02-E02-r0{3,4,5} runs/P02-E03-W00-r01 runs/P02-E03-W02-r0{1,2,3} runs/P02-E03-W04-r0{1,2,3})
venv-headless/bin/python analyze_e03.py analysis-e03 "${runs[@]}"
venv-headless/bin/python audit_e03.py "$LAB" analysis-e03 audit-e03
```


## E04：虚拟故障与洁净恢复（HEI）

见 [运行前方案](../../../data/prototypes/p02-flight-sim/e04/plan.md) 和 [报告](../../../data/prototypes/p02-flight-sim/e04/README.md)。在同一 `$LAB` 内复用 E02 二进制、默认参数、Python 环境和 `runs/P02-E02-r03/mav.parm`；用项目已提交的原始文件索引核对旧输入。先确认无外部路线且 `sudo -n unshare --net` 的既有权限可用；不变更系统安全配置。只使用标准 SITL 内置模拟参数，RC 后端时钟为仅读本次实验自身创建的 SITL 子进程。以下为新实验目录示例，原 run ID 和输出不可覆盖。

```bash
cd "$LAB"
CODE="$LAB/project/prototypes/p02-flight-sim/experiments"
cp "$CODE"/{run_in_netns.sh,run_quad_smoke.py,run_e04_matrix.sh,e04_fault.py,e04_rc.py,e04_checks.py,analyze_e04.py,audit_e04.py} .
# 对新实验先核查实际参数与边界，再登记方案；不要覆盖旧 evidence 或 run 目录。
cp -n "$LAB/project/data/prototypes/p02-flight-sim/e04/plan.md" evidence/e04-plan.md
[ -e evidence/e04-rc-layout.json ] || venv-headless/bin/python e04_rc.py ardupilot evidence/e04-rc-layout.json
bash run_in_netns.sh e04 P02-E04-N00-r02 N00
bash run_e04_matrix.sh 02
export MPLCONFIGDIR="$LAB/analysis-mplconfig"
venv-headless/bin/python audit_e04.py "$LAB" "$LAB/analysis-e04-r02" \
  P02-E04-N00-r02 P02-E04-F01-r02 P02-E04-R01-r02 P02-E04-F02-r02 \
  P02-E04-R02-r02 P02-E04-F03-r02 P02-E04-R03-r02
```

矩阵脚本先核实 N00 正常停止；每个故障后用新实例验证恢复，非零退出也保留。`SYSTEM_TIME.time_boot_ms` 是独立观测时钟；事件以接收时最近的独立时标标记，机载精确事件单列。`SIM_STATE` 不随 GNSS 测量失效而消失；轨迹估计只在近期 EKF 旗标有效时参与对照。检测限时未观察到保护、仅见参数应答或由脚本人工发 LAND 都不计为自动保护。数据和分析目录分开。


## E04 独立低电量候选与默认恢复

只在本项目软件台架使用。见 [候选审批与预登记](../../../data/prototypes/p02-flight-sim/e04-batt-land/plan.md)。在 `$LAB` 复用上一节已有脚本，对新实验把 `run_quad_smoke.py`、`run_in_netns.sh`、`e04_fault.py`、`e04_checks.py`、`analyze_e04.py`、`analyze_e04_batt.py` 和 `run_batt_land_matrix.sh` 放在 `$LAB` 根，从同一项目复制；不覆盖历史运行目录。以下示例使用新修订 02：

```bash
cd "$LAB"
test -s evidence/e04-batt-land-plan.md
n=P02-E04-BATT-LAND-N00-r02
if bash run_in_netns.sh e04-batt-land "$n" N00; then rc=0; else rc=$?; fi
(set -C; printf '%s\n' "$rc" > "evidence/$n.exit")
bash run_batt_land_matrix.sh 02
export MPLCONFIGDIR="$LAB/analysis-mplconfig"
venv-headless/bin/python analyze_e04_batt.py "$LAB" "$LAB/analysis-e04-batt-land-r02" 02
```

先审计 N00 真实日志，再启动候选 F03；随后 R00 用 E02 默认且完整核对参数。候选启动覆盖由脚本写到本次运行目录，恢复/历史运行不会加载。旧 F03 继续允许告警后明确人工 LAND；独立候选需连贯低压、机载 `ERR`、`MODE.Rsn=4`、触地/自动解除解锁才计自动保护。

## E05 离线标准大气与海拔对照

[预登记](../../../data/prototypes/p02-flight-sim/e05/plan.md)与[校准输出补登记](../../../data/prototypes/p02-flight-sim/e05/plan-amendment.md)。同一 `$LAB` 内同步 `run_quad_smoke.py`、`run_in_netns.sh`、`e04_fault.py`、`analyze_e04.py`、`e05_probe.py`、`standard_atmosphere.py`、`analyze_e05.py` 等依赖。使用 E02 原始 `mav.parm` 作参照；不继承 E03 剖面和 E04 电池候选。先执行离线计算，再仅运行三个无解锁环境实例。以新编号 `03` 为例；应先按计划归档已有 `evidence/e05-ground-gate.json`，不覆盖历史门证据。地面门成功且计划允许后才启动闭环。

```bash
cd "$LAB"
export MPLCONFIGDIR="$LAB/analysis-mplconfig"
venv-headless/bin/python standard_atmosphere.py "$LAB/atmosphere-e05-r03"
[ -s evidence/e05-layout.json ] || venv-headless/bin/python e05_probe.py ardupilot evidence/e05-layout.json
for c in H00 H25 H50; do
  n="P02-E05-$c-GROUND-r03"
  if bash run_in_netns.sh e05-ground "$n" "$c"; then rc=0; else rc=$?; fi
  (set -C; printf '%s\n' "$rc" > "evidence/$n.exit")
done
venv-headless/bin/python analyze_e05.py "$LAB" evidence/e05-ground-gate.json 03 --ground-gate-only
# Only continue when the previous command exits successfully and the evidence has been inspected.
for c in H00 H25 H50; do
  n="P02-E05-$c-FLIGHT-r03"
  if bash run_in_netns.sh e05-flight "$n" "$c"; then rc=0; else rc=$?; fi
  (set -C; printf '%s\n' "$rc" > "evidence/$n.exit")
done
venv-headless/bin/python analyze_e05.py "$LAB" "$LAB/analysis-e05-r03" 03 --with-flights
```

布局辅助程序只根据固定编译头和符号计算成员偏移，不重建固件；每次只读取同一控制进程自己创建的 SITL 子进程。E05 使用实际各自 `ground_level`，不套用 E04 的 15 m；两个气压地面校准字段是传感器派生输出，不是配置变更。离线标准大气程序不导入 pymavlink、也不连接控制端口。

## E06 固定轴离线实验

在仓库根目录运行。计算只用标准库，图表复用 E00 锁定环境中的 Matplotlib 3.11.2。使用全新私有目录，不写历史 `runs/`、不启动 SITL 或 MAVProxy：

```bash
lab="$HOME/Workshop/highland-uav-p02-local"
py="$lab/venv-headless/bin/python"
exp="$PWD/prototypes/p02-flight-sim/experiments"
run=$(mktemp -d "$lab/evidence/e06-replay-XXXXXX")
code=$(mktemp -d "$lab/evidence/e06-code-XXXXXX")
cp "$exp"/{run_e06,e06_model,e06_integrators,plot_e06,audit_e06}.py "$code/"
cp "$PWD/data/prototypes/p02-flight-sim/e06/plan.md" "$code/"
cp "$PWD/tests/test_p02_e06.py" "$code/"
(cd "$code" && sha256sum plan.md e06_model.py e06_integrators.py run_e06.py) > "$run/inputs.sha256"
mkdir "$run/mpl-config"
# 仅在已授权的 HEI 软件台架内用独立网络命名空间；保持回环关闭。
sudo -n unshare --net --fork --kill-child -- runuser -u "$(id -un)" -- env LC_ALL=C \
  MPLCONFIGDIR="$run/mpl-config" OPENBLAS_NUM_THREADS=1 bash -eu -c '
  ip -j link > "$1/network-links.json"
  ip -j route > "$1/network-routes.json"
  ip -j -6 route > "$1/network-routes-v6.json"
  /usr/bin/time -v -o "$1/compute.time" "$2" "$3/run_e06.py" "$1/compute" > "$1/compute.log" 2>&1
  "$2" "$3/audit_e06.py" "$4" "$1" "$3"
' _ "$run" "$py" "$code" "$lab"
```

完整审计依赖 HEI 私有历史清单对应的日志；仅复算数值时可用 `python3 "$exp/run_e06.py" <新目录>`，另用 `python3 "$exp/plot_e06.py" <数值目录> <新图表目录>`。隔离证据不可由非隔离运行替代。公开图表与汇总位于[实验记录](../../../data/prototypes/p02-flight-sim/e06/README.md)，保留原生轨迹、日志和计时结果在上述私有目录，不发布。GNU time 输出以 C locale 记录；阶段计时不决定数值结论。
