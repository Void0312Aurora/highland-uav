# Highland UAV · 高原旅拍无人机

面向自驾旅行、青藏高原、川西高原及青海等环境的低成本 DIY 航拍无人机研发项目。

> **当前阶段：原型驱动的研发（P01 摄像台架待采购）。** 先实现可独立运行的小系统，根据实验发现的问题开展研究，逐渐组装与扩展。具体旋翼构型、最终硬件型号、任务性能、接口和整机成本均未冻结。

## 项目目标

- 以低成本实现实用航拍及相关摄影功能，优先复用成熟的通用器件、开源软件和已有设备。
- 考虑高海拔、低温、山地风场、沙尘、温差等环境因素，并通过逐步验证建立安全工作边界。
- 采用模块化、可定制、可替换、可扩展的系统架构，以低启动成本渐进升级；通过需求、物理计算、选型和测试确定配置，而非预先锁定四旋翼或任何其他构型。具体接口和配额待确认。

## 从这里开始

- **[分层验收配置与工作约定](docs/acceptance.md)**：[机读基线](config/acceptance-baseline.json)，按项目 → 系统 → 模块 → 原型/组件逐步建立要求。当前仅 P01 及其具体设备/工具配置可审查；其他系统尚待开展。[P01 当前审查](data/acceptance/p01-proposal.json) 为候选方案条件性接受（未采购、未实测）。[中国大陆合规设计输入](docs/compliance.md) 保留全机适用性和实际验收前置条件。

- **[原型研发路线](prototypes/README.md)**：实际任务、相互依赖、最小采购与验收。
- **当前任务：[P01 摄像台架](prototypes/p01-camera/README.md)**：用户暂定 Mini A + SC3336 B（推荐无 Flash 预焊排针 Mini A M），[选型与 DIY 证据](docs/p01-camera-selection.md)、[采购清单 CSV](prototypes/p01-camera/purchase-list.csv)。推荐组合新购核心 + 卡参考 ¥122.80，若读卡器及数据线均缺为 ¥145.80；不含运税，未下单、未实测。
- 可并行：P02 飞控 PC 软件仿真（无新增硬件支出，尚未实施）。其余模块从原型结果及接口条件逐步展开。

此前的系统分解与理论讨论完整保留为设计依据/技术参考，M7.3 D2–D7 等未完成的议题按实际试验需要再推进，而不作为开始搭建的前置门槛。

## 目录

| 路径 | 用途 |
|---|---|
| [prototypes/](prototypes/) | 实际研发主线：原型计划、采购与验证；每个原型独立推进 |
| [docs/requirements.md](docs/requirements.md) | 已明确的任务需求与待确认指标 |
| [docs/architecture.md](docs/architecture.md) | 五大系统、十个功能模块及接口 |
| [docs/modular-design.md](docs/modular-design.md) | 模块化、渐进扩展、故障边界及 ICD 接口管理原则（具体接口未定） |
| [docs/camera-requirements.md](docs/camera-requirements.md) | M7.1 摄影需求、变焦和软件替代等价性（讨论记录） |
| [docs/sensor-tradeoffs.md](docs/sensor-tradeoffs.md) | M7.2 D1–D4 传感器规格、成像物理、具体报价与候选基线 |
| [docs/lens-tradeoffs.md](docs/lens-tradeoffs.md) | M7.2 D5 焦距、视场角、畸变、裁切/变焦与光学候选型号 |
| [docs/aperture-exposure.md](docs/aperture-exposure.md) | M7.2 D6 光圈、景深、对焦、强光曝光、ND 与成本比较 |
| [docs/camera-integration.md](docs/camera-integration.md) | M7.2 D7 摄像模组与采集链路、候选报价、GC4653/SC4336 驱动与 ISP 适配证据、兼容性和测试路线 |
| [docs/p01-camera-selection.md](docs/p01-camera-selection.md) | P01 淘汰性审查、Mini A/B/排针取舍、实际商品报价、SC3336 B 原配光学与 DIY 社区案例、后续复用条件 |
| [docs/isp-architecture.md](docs/isp-architecture.md) | M7.3 D1 ISP 物理与计算原理、软硬件职责、SDK/开源项目及带报价的处理板比较 |
| [hardware/sensor-candidates.csv](hardware/sensor-candidates.csv) | 传感器原生模式、像素尺寸与动态范围的可追溯资料 |
| [hardware/sensor-quotes.csv](hardware/sensor-quotes.csv) | 摄像模组与配套处理板的独立公开报价，含 SKU、来源、币种、日期与限制 |
| [hardware/optics-candidates.csv](hardware/optics-candidates.csv) | 原配镜头的整模组、独立定焦、可变焦的候选型号及规格/适配限制 |
| [hardware/optics-quotes.csv](hardware/optics-quotes.csv) | 独立镜头独立报价及询价线索；与完整模组报价区分 |
| [hardware/nd-filter-candidates.csv](hardware/nd-filter-candidates.csv) | 可拆卸 ND 滤镜的参考产品与待询价目标（非基础 BOM） |
| [hardware/nd-filter-quotes.csv](hardware/nd-filter-quotes.csv) | ND 的公开单片、套装报价及适配限制 |
| [docs/decisions.md](docs/decisions.md) | 设计讨论、候选方案与决策状态 |
| [LICENSE](LICENSE) | MIT 开源许可证 |
| [hardware/bom.csv](hardware/bom.csv) | 正式整机候选物料及成本、质量、功耗预算（不是原型采购清单） |
| [hardware/](hardware/) | 选型、机械结构、电路与测量资料 |
| [software/](software/) | 飞控、摄像、云台、通信与地面端代码 |
| [simulation/](simulation/) | 数学模型、仿真和参数分析 |
| [data/](data/) | 实验记录、数据说明及可共享的小型数据 |

## 工作约定

每次给出或修改整机、系统、模块或组件配置时，先按 [D-019 分层验收](docs/acceptance.md) 建立/读取本级 profile、继承相关父级要求，给出逐项证据及待办，运行检查器。本级未完成的硬性条件不得用其他级别的成果代替。只按研发进度细化局部要求，不提前冻结全部系统。

遵循 [原型工作循环](prototypes/README.md#一个原型的最小工作循环)：功能目标和依赖 → 最小采购 → 搭建/运行 → 实验记录 → 针对性研究 → 可复现验证/迭代。优先处理弱耦合、低启动成本及可复用任务；重要的问题提前分析，但不要求全部理论讨论结束才能采购。按一组相互关联的实际成果集中整理文档和 Git 提交，或按用户要求同步，不必为每轮短讨论单独提交。

区分原型任务状态、采购状态和正式方案决策状态；原型商品的拟购或成交不自动冻结整机 BOM。原型采购预算、实付及可复用工具与正式候选 BOM 分开记录。所有报价、规格及测量值均需带来源或实验记录；不把论坛参数、设计目标或仿真结果当作实测性能。对于已经验证的设计变更，记录依据、适用范围和对其他模块的影响，再经用户确认更新正式 BOM 和接口。

## 开源许可与协作

本项目采用 [MIT 许可证](LICENSE)，允许在保留版权及许可声明的前提下使用、复制、修改、分发及再利用本项目的原创代码、文档和自有设计资料。第三方依赖、外部数据手册、图片、参考资料及其他第三方权利仍受各自原始许可证或使用条件约束；本项目不重新授权不属于本项目的内容。

欢迎通过 Issues 讨论设计问题，通过 Fork 和 Pull Request 参与协作。直接推送到主仓库仍需仓库所有者授予相应权限。请勿提交 API 密钥、访问令牌、私密个人资料或未获授权的第三方文件。项目尚处于研究与原型探索阶段，不能将未验证的设计参数或实验代码视为已经验证的飞行性能。
