# P02 · 启动审查（D-022 / V0.3）

2026-12-31；[方案记录](p02-proposal.json) · [软件 bench 初始记录](p02-bench.json)；配置 ID P02-CANDIDATE-2026-12-31-v01。

用户同意启动独立 P02 软件仿真。本次建立配置与实验流程并核对资料/参考版本；尚未在用户 PC 安装或启动 SITL、执行任何 E 实验。当前无运行、计算或实物通过证据。

## 1. 当前配置与依据

- [工作计划](../../prototypes/p02-flight-sim/work-plan.md)、[工具说明](../../prototypes/p02-flight-sim/tools.md) 和 [实验记录](../../data/prototypes/p02-flight-sim/README.md)。主要采用内置参考 SITL、MAVProxy 及后续 Python 离线分析；无新增硬件或付费软件计划，实际主机资源和工时等未知。未锁定实物构型、控制器/传感器、接口或目标性能。
- 已向上游公开 Git 查询 Copter-4.7.2 的 tag：指向 fb773567896014da007bca58358704d4a0d8516f；核查了官方安装和运行说明、该 commit 启动器、安装脚本、许可及部分日志/物理模型源码。当前协作执行环境可用 Python 3、Git、C++ 编译器，尚未安装 MAVProxy/pymavlink 或下载/构建 SITL，不代表用户 PC 条件；用户端 E00 待做。资料支持候选，不是已通过运行。
- [S3 局部配置](../../systems/s3-flight-control/acceptance.json)、[M5 局部配置](../../systems/s3-flight-control/m5-flight-control/acceptance.json) 为 partial，两级实际飞行/环境/安全/合规和资源职责随真实方案分解；P02 只继承 ACC-S3-01、ACC-M5-01/02，以及项目共同约束、ACC-PLT-01 和条件项 ACC-REG-09。顶层实际航空器合规/环境/任务条目继续在其适用层验证，不能因子级仿真而消除。REG-09 本方案无真实无线发射设备/链路按条件不适用，实物阶段重审。

## 2. 横向类别适用性

P02 含 6 个 active 对象，共 66 个对象×类别项，63 已建立、3 不适用、0 暂未开展；实际软件试验全部待执行。S3/M5 partial 各完成 11 类的定义/继承登记，不表示实物要求完整；M6 及其他未开展模块仍按研发进度建立。下表是**定义状态而非试验通过状态**。

| 类别 | P02 | HOST | SITL | GCS | ANALYSIS | MODEL |
|---|---|---|---|---|---|---|
| 功能性 | 已建 | 已建 | 已建 | 已建 | 已建 | 已建 |
| 性能 | 已建 | 已建 | 已建 | 已建 | 已建 | 已建 |
| 兼容性 | 已建 | 已建 | 已建 | 已建 | 已建 | 已建 |
| 经济性 | 已建 | 已建 | 已建 | 已建 | 已建 | 已建 |
| 资源消耗 | 已建 | 已建 | 已建 | 已建 | 已建 | 已建 |
| 可靠性 | 已建 | 已建 | 已建 | 已建 | 已建 | 已建 |
| 环境适应性 | 已建 | 不适用 | 已建 | 不适用 | 不适用 | 已建 |
| 安全性 | 已建 | 已建 | 已建 | 已建 | 已建 | 已建 |
| 合规性 | 已建 | 已建 | 已建 | 已建 | 已建 | 已建 |
| 可维护性 | 已建 | 已建 | 已建 | 已建 | 已建 | 已建 |
| 可扩展性 | 已建 | 已建 | 已建 | 已建 | 已建 | 已建 |

HOST/GCS/ANALYSIS 的物理环境适应性仅对本机室内开发/本机程序/离线数据工具的限定用途不适用；实际机载/现场环境或新增环境模拟职责后重审。P02/SITL/MODEL 的环境类别有效，需区分虚拟扰动、计算、大气模型与实际高原。未开展的实物工作不被“不适用”掩盖。

全部本级 ACC、继承依据、验证方法和重审条件见 [P02 局部配置](../../prototypes/p02-flight-sim/acceptance.json)；执行 `python3 tools/check_acceptance.py --categories P02` 可逐类列出匹配规则。

## 3. P02 关键实验与验收

| 类别 | 本轮验证焦点 | 代表 ACC |
|---|---|---|
| 功能性 | E01 状态/日志；E02 名义虚拟工作链；E04 保护 | ACC-P02-03 / ACC-M5-02 |
| 性能 | 指令与估计高度误差、时序、扰动对照；指标不外推实机 | ACC-P02-03 / ACC-P02-05 / ACC-P02-ANALYSIS-01 |
| 兼容性 | 真实软件版本、数据字段/时间、仿真/实物边界 | ACC-S3-01 / ACC-P02-HOST-01 / ACC-P02-SITL-01 |
| 经济性 | 复用 PC/开源参考，实际下载、开发和资源费用 | ACC-P02-02 / ACC-P02-07 |
| 资源消耗 | 主机 CPU、RAM、存储及各工具实际资源 | ACC-P02-HOST-02 / ACC-P02-ANALYSIS-03 |
| 可靠性 | 三次名义独立运行、日志完整性、异常/洁净恢复与可重复分析 | ACC-P02-03 / ACC-P02-SITL-04 / ACC-P02-ANALYSIS-02 |
| 环境适应性 | E03 虚拟风；E05 标准大气独立计算与模型限制 | ACC-P02-05 / ACC-P02-06 / ACC-P02-MODEL-02 |
| 安全性 | 本机隔离、保护不绕过、各类虚拟故障、停止条件 | ACC-P02-01 / ACC-P02-04 / ACC-P02-GCS-03 |
| 合规性 | 第三方独立许可、证据真实性、隐私范围与实际无线适用性 | ACC-PRJ-05 / ACC-P02-02 / ACC-REG-09 |
| 可维护性 | 版本、配置、日志/哈希、复现、失败与修订 | ACC-P02-07 / ACC-P02-HOST-03 |
| 可扩展性 | 参考与自研解耦、离线数值检验、工具/模型可替换并回归 | ACC-M5-01 / ACC-P02-MODEL-01 / ACC-PRJ-04 |

所有数字工况和通过条件只用于本轮软件试验；正式性能/成本/环境任务阈值仍未冻结。第一条可操作链为 E00–E02，E03–E06 在有对照后逐次推进，并非先讨论全部实际飞控细节。

## 4. 当前关卡结果

P02 本轮 33 项有效要求（含继承及共同项）：

| Gate | 结果 | pass / reviewed / 条件性不适用 | 待验 / 门槛 |
|---|---|---|---|
| proposal | CONDITIONAL | 5 / 3 / 1 | 24 项 pending（均后续阶段），当前无到期硬项阻塞 |
| purchase | 无采购动作 | 无拟购硬件或付费软件 | 若改变计划重新审查；不把许可费 ¥0 视为总开发成本 ¥0 |
| bench | BLOCKED | 沿用方案资料状态，不是实际测试通过 | 24 项到期 pending，均留待 E00–E06 的真实软件证据 |

所有已通过/已审查条目仅限方案范围（例如工具选型、成本/范围、许可证与证据管理）；没有实际软件性能、安全或可靠性通过结论。ACC-REG-09 属明确条件性不适用而非合规全部通过。

## 5. P01 与旧阶段审查的回归

V0.3 沿用 schema_version=2；仅新增独立 P02 与 S3/M5 的局部要求。程序逐项比较更新前后 P01 有效 profile、ACC 内容、类别定义矩阵及两个 review 的全部 items，均未改变；旧证据仍为 2026-12-29 快照。本轮只把当前两个 P01 review 的 baseline_revision、复核日期和限制说明迁移到 V0.3，保留原配置 ID。
- P01 方案：CONDITIONAL，45 项有效要求，0 项当前阻塞，三个未展开的机载环境类别仍保留后续定义义务。
- P01 采购：BLOCKED，45 项有效要求，9 项当前阻塞，三个未展开的机载环境类别仍保留后续定义义务。

## 6. 检查命令

```bash
python3 tools/check_acceptance.py
python3 tools/check_acceptance.py --categories P02
python3 tools/check_acceptance.py data/acceptance/p02-proposal.json
# 初始 bench 记录正常返回 BLOCKED / exit=1；不是检查器错误
python3 tools/check_acceptance.py data/acceptance/p02-bench.json
python3 -m unittest discover -s tests
```

下一步仅需先做 E00 主机环境检查、检出和安装参考软件，再启动 E01。E02 首次实际日志出现后开始针对性研究；不需要等待 P01 部件到货。
