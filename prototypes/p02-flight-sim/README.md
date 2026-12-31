# P02 · 飞控软件仿真

**状态：HEI 取得 E00–E05 证据，完整软件台架仍 BLOCKED。** [名义闭环](../../data/prototypes/p02-flight-sim/e00-e02/README.md) · [持续风对照](../../data/prototypes/p02-flight-sim/e03/README.md) · [虚拟故障与恢复](../../data/prototypes/p02-flight-sim/e04/README.md) · [独立低电量候选](../../data/prototypes/p02-flight-sim/e04-batt-land/README.md) · [标准大气与模型适用性](../../data/prototypes/p02-flight-sim/e05/README.md)。与 P01 并行，使用现有 PC，不增购硬件；P02 的完成范围仅为软件台架。

先用 ArduPilot Copter 的 SITL 内置参考物理模型 + MAVProxy 跑出第一份闭环仿真日志；再做性能/扰动及失效对照、离线环境/简化动力学计算，决定下一步自研方向。初始参考机型 quad 只是一种数字模型，不改变 D-003 的构型待研究状态，不冻结 D-004 实物飞控方案。

## 当前下一步

1. 按 [tools.md](tools.md) E00 盘点 Windows/WSL2（或原生 Linux）、可用资源与依赖，检出指定参考代码，记录实际版本、许可证及安装状态。
2. 先完成 E01（启动、接收状态、保存配置/日志）和 E02 第一次名义虚拟悬停/降落；观察真实输出，之后完成重复实验。**无需先开发整套飞控、动力学或 EKF。**
3. 默认低电量配置仍仅告警；候选自动 LAND 结果不混入默认或 E05。按 [work-plan.md](work-plan.md) 可独立准备 E06 单自由度离线模型；E06 未开始。完成对应软件台架验收再考虑 P05，不能据此采购、装机或实飞。

## 工作文件

| 内容 | 文件 |
|---|---|
| 分阶段目标、实验、量测、停止与退出条件 | [work-plan.md](work-plan.md) |
| 工具选型、版本、费用、官方来源、Windows 安装和 E01 运行说明 | [tools.md](tools.md) |
| P02 与主机、参考仿真器、地面端、分析和离线模型局部验收 | [acceptance.json](acceptance.json) |
| 软件方案及当前验收缺项 | [P02 启动审查](../../data/acceptance/p02-start-review.md) · [方案 JSON](../../data/acceptance/p02-proposal.json) · [软件台架 JSON](../../data/acceptance/p02-bench.json) |
| 真实实验数据/复现记录 | [实验记录](../../data/prototypes/p02-flight-sim/README.md)（E00–E05 真实执行与复算） |

[返回原型路线](../README.md) · [S3](../../systems/s3-flight-control/README.md) · [M5](../../systems/s3-flight-control/m5-flight-control/README.md)
