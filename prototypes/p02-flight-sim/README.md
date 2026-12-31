# P02 · 飞控软件仿真

**状态：HEI E00–E06 已完成，P02 软件台架 PASS。** [逐项审查与实验索引](../../data/prototypes/p02-flight-sim/closeout.md)。与 P01 并行、无需增购硬件；不等于 S3/M5 真机或整机通过。

先用 ArduPilot Copter 的 SITL 内置参考物理模型 + MAVProxy 跑出第一份闭环仿真日志；再做性能/扰动及失效对照、离线环境/简化动力学计算，决定下一步自研方向。初始参考机型 quad 只是一种数字模型，不改变 D-003 的构型待研究状态，不冻结 D-004 实物飞控方案。

## 当前下一步

1. 用 [复现命令](experiments/README.md) 和 [软件接口契约](software-interfaces.md) 复核软件证据。改变候选版本、参数或仿真后端时，重新执行相应对照。
2. 默认低电量仍只告警；[自动 LAND](../../data/prototypes/p02-flight-sim/e04-batt-land/README.md)仅独立候选，E05 未继承。E06 是单轴数学检验，不移植参数。
3. 可根据 [P05 交接清单](p05-handoff.md) 评估合规与无旋翼台架前置条件；没有自动启动、采购、装机、无线或实飞授权。

## 工作文件

| 内容 | 文件 |
|---|---|
| 分阶段目标、实验、量测、停止与退出条件 | [work-plan.md](work-plan.md) |
| 工具选型、版本、费用、官方来源、Windows 安装和 E01 运行说明 | [tools.md](tools.md) |
| P02 与主机、参考仿真器、地面端、分析和离线模型局部验收 | [acceptance.json](acceptance.json) |
| 历史方案及软件台架验收口径 | [P02 启动审查](../../data/acceptance/p02-start-review.md) · [方案 JSON](../../data/acceptance/p02-proposal.json) · [软件台架 JSON](../../data/acceptance/p02-bench.json) |
| 真实实验数据/复现记录 | [实验记录](../../data/prototypes/p02-flight-sim/README.md)（E00–E06 真实执行与复算） |

[返回原型路线](../README.md) · [S3](../../systems/s3-flight-control/README.md) · [M5](../../systems/s3-flight-control/m5-flight-control/README.md)
