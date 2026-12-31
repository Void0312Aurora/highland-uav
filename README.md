# Highland UAV · 高原旅拍无人机

面向自驾旅行（青藏高原、川西、青海等）的低成本、可模块化升级的 DIY 航拍无人机研发项目。优先复用成熟器件、开源软件和已有设备，以实测推动设计，安全与合法运行是必要条件。

## 当前工作

**[P01 · 摄像台架](prototypes/p01-camera/README.md) — 待采购，未开展实物实验。**

暂定 Luckfox Pico Mini A + SC3336 Camera (B)，有线、独立非飞行台架；推荐预焊排针的 A M 选项，具体订单待确认。

- [进入 P01](prototypes/p01-camera/README.md)：选型依据、采购清单、实验计划、当前审查与记录。
- [P01 采购清单](prototypes/p01-camera/purchase-list.csv)：先盘点已有 microSD/读卡方式、USB 数据线和电脑条件，核实具体商品、随附排线及实际到手价。
**[P02 · 飞控软件仿真](prototypes/p02-flight-sim/README.md) — 已启动，工具准备，尚未运行。**

复用 PC，首轮采用 ArduPilot Copter SITL 内置参考模型 + MAVProxy；E00–E02 先建立可复现的虚拟闭环日志，无新增硬件需求。

- [进入 P02](prototypes/p02-flight-sim/README.md)：[工具及上手步骤](prototypes/p02-flight-sim/tools.md)、[E00–E06 实验计划](prototypes/p02-flight-sim/work-plan.md)、[软件阶段审查](data/acceptance/p02-start-review.md)。
- [研发路线](prototypes/README.md)：P01 与 P02 并行；后续系统按原型结果开展。

## 项目地图

| 入口 | 内容 |
|---|---|
| [docs/](docs/README.md) | 项目需求、系统架构、模块化原则、合规、验收规则和决策历史 |
| [systems/](systems/README.md) | 已开展系统与模块的专属研发资料、候选物料/报价、计算模型及局部配置要求 |
| [prototypes/](prototypes/README.md) | 具体原型工作的任务、选型、采购、搭建和验证计划 |
| [config/](config/README.md) | 项目级验收基线及局部配置索引 |
| [hardware/](hardware/README.md) | 跨系统的整机候选 BOM 与预算口径，不是原型采购清单 |
| [data/](data/README.md) | 阶段性审查、实验记录及数据管理 |

已部分开展模块：[S4 摄影载荷 → M7 摄像](systems/s4-photography/m7-camera/README.md)、[S3 飞行控制 → M5 飞控](systems/s3-flight-control/m5-flight-control/README.md)。尚未开展的系统不提前建立空目录或锁定型号、接口、性能与成本。

## 研发约定

配置要求随研发层级逐步建立：项目 → 系统 → 模块 → 原型/组件。[验收规则](docs/acceptance.md)、[合规要求](docs/compliance.md) 和 [AGENTS.md](AGENTS.md) 记录阶段审查、证据、工作边界及协作约定。每次采购或设计变更应区分候选、真实成交、实测和正式决策；适用法律及必要安全要求不可为低价让步。

```bash
python3 tools/check_acceptance.py
python3 tools/check_acceptance.py data/acceptance/p01-proposal.json
python3 tools/check_acceptance.py data/acceptance/p02-proposal.json
python3 -m unittest discover -s tests
```

P01/P02 的方案审查仅为相应候选；P02 软件 bench 初始记录仍待实验证据。尚无整机定型、实际部件验收、注册/激活或合法可飞结论。

## 开源协作

本项目原创代码、文档及自有设计采用 [MIT 许可证](LICENSE)。第三方依赖、数据手册和附件仍遵循各自权利和许可。欢迎 Issues、Fork 与 Pull Request；不提交密钥、身份/监管凭据、敏感位置及未授权资料。
