# Highland UAV · 高原旅拍无人机

面向自驾旅行、青藏高原、川西高原及青海等环境的低成本 DIY 航拍无人机研发项目。

> **当前阶段：需求与方案探索。** 任何具体旋翼构型、硬件型号、任务性能和整机成本均未冻结；本仓库用于记录讨论、工程计算、候选方案、代码和经过标注的实验数据。

## 项目目标

- 以低成本实现实用航拍及相关摄影功能，优先复用成熟的通用器件、开源软件和已有设备。
- 考虑高海拔、低温、山地风场、沙尘、温差等环境因素，并通过逐步验证建立安全工作边界。
- 采用可替换、可扩展的系统架构，通过需求、物理计算、选型和测试确定配置，而非预先锁定四旋翼或任何其他构型。

## 目录

| 路径 | 用途 |
|---|---|
| [docs/requirements.md](docs/requirements.md) | 已明确的任务需求与待确认指标 |
| [docs/architecture.md](docs/architecture.md) | 五大系统、十个功能模块及接口 |
| [docs/camera-requirements.md](docs/camera-requirements.md) | M7.1 摄影需求、变焦和软件替代等价性（讨论记录） |
| [docs/sensor-tradeoffs.md](docs/sensor-tradeoffs.md) | M7.2 D1–D4 传感器规格、成像物理、具体报价与候选基线 |
| [docs/lens-tradeoffs.md](docs/lens-tradeoffs.md) | M7.2 D5 焦距、视场角、畸变、裁切/变焦与光学候选型号 |
| [hardware/sensor-candidates.csv](hardware/sensor-candidates.csv) | 传感器原生模式、像素尺寸与动态范围的可追溯资料 |
| [hardware/sensor-quotes.csv](hardware/sensor-quotes.csv) | 摄像模组与配套处理板的独立公开报价，含 SKU、来源、币种、日期与限制 |
| [hardware/optics-candidates.csv](hardware/optics-candidates.csv) | 原配镜头的整模组、独立定焦、可变焦的候选型号及规格/适配限制 |
| [hardware/optics-quotes.csv](hardware/optics-quotes.csv) | 独立镜头独立报价及询价线索；与完整模组报价区分 |
| [docs/decisions.md](docs/decisions.md) | 设计讨论、候选方案与决策状态 |
| [hardware/bom.csv](hardware/bom.csv) | 候选物料及成本、质量、功耗预算 |
| [hardware/](hardware/) | 选型、机械结构、电路与测量资料 |
| [software/](software/) | 飞控、摄像、云台、通信与地面端代码 |
| [simulation/](simulation/) | 数学模型、仿真和参数分析 |
| [data/](data/) | 实验记录、数据说明及可共享的小型数据 |

## 工作约定

每次讨论先记录问题和约束，再比较方案；按一组相互关联的决策集中整理文档和 Git 提交，或按用户要求同步，不必为每轮短讨论单独提交。只有明确选定配置后才冻结 BOM 指标或成交价，阶段性共识与实际选定区分。待研究、候选、待验证、已确认四种状态应明确区分。所有报价、规格及测量值均需带来源或实验记录；不把论坛参数、设计目标或仿真结果当作实测性能。

项目暂未确定对外开源许可。依赖第三方开源项目时应遵循其各自许可证。
