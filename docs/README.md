# 项目级文档入口

此目录只保存**整个项目共同适用的目标、设计原则、规则及重要决策**。具体模块技术研究归模块，具体原型实施归原型；避免把所有新讨论都堆在本目录。

| 文档 | 何时阅读或修改 |
|---|---|
| [requirements.md](requirements.md) | 核对用户已明确的任务、环境、成本意图和仍待确认的研究指标 |
| [architecture.md](architecture.md) | 查 S1–S5 / M1–M10 总体职责、耦合及候选计算节点 |
| [modular-design.md](modular-design.md) | 设计可替换、可扩展模块及接口契约，验证变更影响 |
| [compliance.md](compliance.md) | 核对中国大陆适用法规、强标、阶段前置条件和官方依据 |
| [acceptance.md](acceptance.md) | 建立配置 profile、继承约束、填写并检查阶段审查 |
| [development.md](development.md) | 软件与建模的共同原则、第三方依赖及未来联调规范 |
| [decisions.md](decisions.md) | 全项目 D-xxx 决策及其状态；确认或更改方案时更新 |

## 资料放置规则

| 内容 | 唯一主要归属 |
|---|---|
| 任务和顶层共同约束 | 本目录；[项目机读基线](../config/acceptance-baseline.json) |
| 具体模块需求、技术讨论、候选型号/报价和计算脚本 | [对应系统/模块](../systems/README.md)；局部验收配置随模块维护 |
| 当前原型的物料选择、采购状态、操作/实验计划 | [原型目录](../prototypes/README.md) |
| 整机候选物料、跨系统汇总预算 | [hardware/bom.csv](../hardware/bom.csv)；尚未冻结 |
| 实际配置审查记录、实测和复现实验记录 | [data/](../data/README.md)，按 profile/原型和实验 ID 查找 |
| 日常进度 | 当前原型入口和 [原型路线](../prototypes/README.md)，不在所有研究文档重复更新状态 |

历史讨论中的价格和状态是当时的证据快照，保留日期和来源，不代替当前采购、测量或最终决策。同一类数据尽量引用其原表或记录；不要复制相同的可变数字到多个索引。

## D-020 目录迁移

2026-12-29 执行资料归档与导航调整，未改变原有 D-001–D-019 技术决策、候选指标、实验状态或已知报价：

| 原位置 | 新入口 |
|---|---|
| `docs/camera-requirements.md` | [M7 摄影需求](../systems/s4-photography/m7-camera/requirements.md) |
| `docs/` 中 5 份摄像 D1–D7/ISP 专题 | [M7 技术研究索引](../systems/s4-photography/m7-camera/README.md) |
| `hardware/` 中 sensor、optics、nd-filter 候选/报价 CSV | [M7 hardware/](../systems/s4-photography/m7-camera/hardware/README.md) |
| `simulation/` 中摄像模型 | [M7 simulation/](../systems/s4-photography/m7-camera/simulation/README.md) |
| `software/README.md` 及仿真的通用规划 | [软件与建模工作约定](development.md) |
| `docs/p01-camera-selection.md` | [P01 选型报告](../prototypes/p01-camera/selection.md) |
| 原 P01 长篇 README | [P01 工作计划](../prototypes/p01-camera/work-plan.md)，原 README 路径改为简洁入口 |
| 原验收配置全部写在同一 JSON | [项目基线索引](../config/README.md) + M7 和 P01 各自的局部文件；审查 ID、版本和使用命令保持 |

旧版本内容仍可从 Git 历史查询。迁移前的外部文件链接可使用此表找到新位置。
