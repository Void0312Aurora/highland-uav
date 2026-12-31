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
