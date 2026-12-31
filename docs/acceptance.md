# 分层配置要求与阶段验收（V0.3）

决策 D-019 / D-021 / D-022。2026-12-31 V0.3 接入 S3/M5 部分要求及 P02；沿用 V0.2 的 schema、11 类横向类别及逐对象适用性审查，旧 ACC ID、目标和阶段语义保留。**不是先完成所有系统的详细需求设计。** 顶层已讨论的任务与合规约束保留，具体配置要求随着当前研发对象逐级建立、继承、验证。配置有要求和证据记录，不等于设备已达到要求。

## 1. 单一要求基线、逐级建立 profile

[config/acceptance-baseline.json](../config/acceptance-baseline.json) 是当前机读验收统一入口；[requirements.md](requirements.md) 与此前专题/决策文档是原始设计依据。根文件保存项目级规则和待开展对象登记，`includes` 指向 [M7 局部配置](../systems/s4-photography/m7-camera/acceptance.json) 、[P01 局部配置](../prototypes/p01-camera/acceptance.json)、[S3](../systems/s3-flight-control/acceptance.json)、[M5](../systems/s3-flight-control/m5-flight-control/acceptance.json) 及 [P02](../prototypes/p02-flight-sim/acceptance.json) 等独立片段。检查器合并后统一判定，禁止重复定义同一 profile/ACC 条目。详见 [配置索引](../config/README.md)。合并后的 JSON 中：

- `profiles`：配置/验收对象的树，包含项目、S1–S5、M1–M10、原型及各具体组件/可复用试验条件。
- `categories`：统一横向验收维度目录；`requirements`：具有唯一 ACC 编号、所属对象 `owner`、主要类别 `category`、可选交叉类别 `related_categories`、级别、最迟验收阶段 `due_gate`、要求、验证方法及来源的条目。共同过程约束 `cascade: true` 自动适用于各级。其余条目在自己的所属层验收，通过 `inherits` 显式流转给有关子级；不要求每个组件独自实现全机功能。例如，摄像板不独自达到整机续航，实际飞行的合规功能则必须由足够的系统/组件共同实现。
- `partial` 表示已有部分要求或下属对象开展，**不能宣布该整体配置验收通过**；`planned` 为占位，未建立局部要求；`active` 仅表示本级已建立可审查要求，不表示已采购或实测。
- 对后续新开展的 S/M 或组件，先从父级和项目基线确认关联（包括合规流转），写明继承/不在本阶段范围的条件，再按实际需求建立该对象的局部条目。系统整合可通过多个子对象验证共同目标。参数未知保留待定，不能写成零或猜测指标。

实际对象和进度以 [系统/模块索引](../systems/README.md)、[原型路线](../prototypes/README.md) 为入口。当前已定义的局部对象是 [P01 与各组件/工具](../prototypes/p01-camera/README.md) 及 [P02 与软件/辅助条件](../prototypes/p02-flight-sim/README.md)，其具体要求分别见 [P01 工作计划](../prototypes/p01-camera/work-plan.md)、[P02 工作计划](../prototypes/p02-flight-sim/work-plan.md)。S3/M5 与 M7 等父级仍为部分定义。在父级/项目层审查一并核对包含的子级，不把独立相机的通过作为完整摄影载荷或整机通过。

## 2. 横向验收类别与约束的性质

### 2.1 每个对象的横向类别

同一个系统、模块、原型或组件都应逐类检查，而不是只检查是否能运行。根基线 `categories` 目录的稳定 ID 与口径如下：

| 类别 ID | 中文名称 | 主要范围 |
|---|---|---|
| `functionality` | 功能性 | 本阶段明确功能和适用范围 |
| `performance` | 性能 | 精度、速度、吞吐、延迟、画质及时长等 |
| `compatibility` | 兼容性 | 机械、电气、信号、协议、软件/数据接口 |
| `economics` | 经济性 | 实际完整成本、配套、复用及替代方案 |
| `resources` | 资源消耗 | 质量、尺寸、重心、功耗、热、算力、内存、存储、带宽 |
| `reliability` | 可靠性 | 持续运行、重复性、错误/失效及恢复 |
| `environment` | 环境适应性 | 工作与存储温度、海拔/气压、温差/冷凝、振动、湿度等 |
| `safety` | 安全性 | 电气、机械、数据与运行安全、停止/保护 |
| `compliance` | 合规性 | 适用法规、标准、第三方许可、隐私 |
| `maintainability` | 可维护性 | 诊断、拆装、版本、备份恢复、更换及回归 |
| `extensibility` | 可扩展性 | 接口边界、复用、可替换/升级及变更回归 |

每条 ACC 必有一个 `category`（主要维度），可有不重复的 `related_categories`（确实交叉覆盖的维度）。原 `group` 保留内容/来源分组，**类别、约束性质 `kind`、到期阶段 `due_gate` 和实际审查状态是独立维度**；交叉类别不增加同一 ACC 的验收次数。

每个 `active` profile 在 `category_coverage` 中对全部 11 类显式登记。定义覆盖范围为本级条目 + 明确继承 + 全局 cascade；本级不得仅凭某个子件的条目声称自身已建立类别。当前 scope 下：

| `state` | 含义 | 必须记录及关卡处理 |
|---|---|---|
| `defined`（已建立） | 本级或适用的继承条目已定义本类别要求 | `rationale`，检查器按类别标签自动计算匹配 ACC；**仅代表有要求，不代表已实测通过或覆盖全部后续任务条件**。真实硬项/目标/偏好仍逐项复核。 |
| `not_started`（暂未开展） | 当前尚未建立本级该类要求，可能/确有适用性 | `rationale`、最迟补足定义的 `due_gate`、`next_action`；到期仍未建立则阻塞关卡，未到期保留条件；补足类别后仍须按实际阶段验证新条目。 |
| `not_applicable`（不适用） | 本对象当前限定用途不承担该类独立要求 | `rationale`、`sources`、`revisit_when`；用途/环境/边界改变须重审。不得用此状态掩盖已有适用条目或降级合规/安全。 |

若某类别已有适用的本级、继承或共同 ACC，不可用 `not_started` 或 `not_applicable` 移除这些要求；覆盖定义后仍可能有尚待研究的细化指标、后续约束和台架/任务验证。后续新增的适用要求继续使用原类别并按版本/阶段审查。对 planned / 尚未逐类审查的 partial 对象，未登记的类别显示“暂未开展 / 未逐类审查”，**不自动判不适用**，已有条目仍执行；完整 profile 未建立也不能通过父级整体验收。分类字段本身不能证明法规适用性或覆盖充分性，须人工审查内容与证据。

[P01 类别复核](../data/acceptance/p01-category-review.md) 完整审查原型及其七个子对象；[P02 启动审查](../data/acceptance/p02-start-review.md) 同样审查软件台架及五个子对象，S3/M5 已逐类登记但仅部分定义（适用真实义务继续保留）。其它未开展对象不提前填充指标或完整类别适用性。

### 2.2 约束的性质

| `kind` | 含义、处理 |
|---|---|
| hard（硬性条件） | 已明确的要求/项目工作规则、适用法规和必要安全门槛；含阶段性工程验收条件。相关阶段必须有证据且通过，确认不满足不能用额外成本收益抵消 |
| target（候选指标） | 待用户确定的数值或用途；可以用实际证据比较，但不能自动当强制下限或宣称最终通过。正式任务前需确定为具体 hard，或经用户同意改为非必需 preference/其他明确取舍并更新版本 |
| preference（取舍原则） | 性价比、复用、技术/构型取舍等；审查时说明替代方案、实际收益和损失，不把偏好固定成特定型号 |

诸如 0–5000 m 起飞海拔、6000 m 极限研究、−10～40°C、稳态风 10–12 m/s、25–40 min 航拍、¥3000、1080p30、3–5 MP、480p/720p 预览、HFOV 75°–80°等沿用原有参考而非重新冻结。6000 m 属可选极限研究，不是基础承诺。既有固定光圈/手动对焦、条件性 ND、单/双摄像、混合 ISP、开源飞控等为阶段性方向；实际参数/接口、构型、作业环境分类均开着。

合规与安全不能降级为偏好。“轻型”只是建议的研究方向，不是已确定类别；[合规事项与官方依据](compliance.md) 明确待核路径。

## 3. 阶段和状态

| Gate | 本关允许的成果 | 必须完成 |
|---|---|---|
| proposal 方案审查 | 可比较/推荐候选 | 覆盖适用要求、来源、型号/报价、依赖、取舍和已知风险；当期硬性/取舍审查必须完成 |
| purchase 采购前 | 当前已确认选项可提交用户采购决策 | 当期兼容、实际商品/报价、配套/复用、必要合规条件与安全条件；无采购的范围同样按适用要求审查 |
| bench 台架 | 本级独立软件、地面模块或集成阶段验证 | 当期硬项具有真实的计算、仿真、台架或实物证据（按各条目要求）；当前 P01 的 E01–E04 仅证明基本工作链，P02 的 E00–E06 仅验收独立 PC 软件/模型范围 |
| outdoor 首次/逐次室外飞行前 | 只供 PROJECT 完整实际配置的试飞前内部审查 | 所有相关系统/模块/组件已建立验收并具备当期证据，实际安全边界、合法手续/空域和试验计划齐全；每次真实飞行单独核查，项目脚本不是许可 |
| mission 任务验收 | 只供 PROJECT 完整配置在已确认目标下验收 | 所有适用硬性条件/目标决策、真实任务工况与整体实测证据；已生效的合规要求持续满足 |

每条 review 状态：硬项 `pass`、`fail`、`pending`、仅对明确条件项 `not_applicable`；候选指标 `reference_met`、`reference_not_met` 或 `pending`；偏好 `reviewed` 或 `pending`（有明确条件时也可 `not_applicable`）。所有结论有理由，待定/参考值有具体后续动作；通过、不满足、已比较和不适用有证据引用。不适用仅限条目 `conditional: true` 且列明原因/依据；不等价的损失不可直接标通过。

当期必需未完成（包括已到期的 `not_started` 类别定义）为 `BLOCKED`；已知不满足的硬项为 `FAILED`。只存在尚未到期的待验项/未冻结目标/后续类别缺项时可 `CONDITIONAL`，**仅限本关范围**，不是合规、下单、可装机或任务通过的结论。没有此类待办且相关 profile 已建立才可能 `PASS`，仍是该 review 的内部声明。任一强制项失败或变化影响其证据，须修订并重新审查。尚未建立的父级/完整子级配置不能通过。不能使用脚本结果绕过实际工程和法规验收。

## 4. 以后如何给出配置

1. 明确要审查的 profile + 阶段 + 实际配置版本，读取根文件及相关来源。已有 P01 可直接展开，不涉及的未开始系统不提前设计。
2. 如开启新系统/模块或新增/替换组件，先在对应系统或原型下建立/更新局部配置片段并接入根索引，登记 profile（父级、状态、适用范围、相关父级 ACC ID、局部要求、方法与来源）；逐类建立 `category_coverage`，给每条 ACC 指定类别，未开展指定最迟定义阶段，不适用记录依据与重审触发；确认适用法规/接口要求已合理流转，不得通过缩小范围逃避强制项。原来的 ACC ID 不重新编号；变更修订和决策留痕。
3. 报候选时附本级及其实际配置包含的所有子级、继承条目的状态、证据、限制、下一步；后续按照采购/台架/任务数据更新，不将未验证标为通过。共性条目在合集 review 中只列一次，证据必须覆盖合集中的相关组件。完整父级配置审查不能用其中一个子级通过替代。
4. 明确实际未达到的要求、额外成本或限制；可以继续不依赖该缺项的独立实验，不能批准依赖未满足强制项的下一阶段。正式性能和预算阈值由用户确认，不提前冻结，必要取舍先研究并更新基线版本，再重新验收。

## 5. 检查器与当前实例

只依赖 Python 3 标准库。命令在仓库根目录执行：

```bash
# 检查基线的结构及编号，列出已定义和未定义的验收对象
python3 tools/check_acceptance.py
# 按需导出合并后的完整 JSON（不重复提交生成文件）
python3 tools/check_acceptance.py --resolved
# 逐类显示覆盖状态、对应适用 ACC 和待办/重审条件（不等于通过）
python3 tools/check_acceptance.py --categories P01
python3 tools/check_acceptance.py --categories P01-BOARD
python3 tools/check_acceptance.py --categories P02
# 检查 P01（包括各下属物料和工具）的当前方案记录
python3 tools/check_acceptance.py data/acceptance/p01-proposal.json
python3 tools/check_acceptance.py data/acceptance/p02-proposal.json
# 为某级/具体组件生成待填写模板（不会自动判通过）
python3 tools/check_acceptance.py --template P01-BOARD proposal --configuration-id board-candidate-02
python3 tools/check_acceptance.py --template P01 purchase --configuration-id p01-rev01
# 回归测试
python3 -m unittest discover -s tests
```

输出 JSON 模板可另存于 [data/acceptance/](../data/acceptance/README.md)。真实流程使用有版本的实际配置/报价及实验路径；`outdoor` 和 `mission` 另需运行/任务记录 ID。检查器仅检查结构、对象/父子覆盖、类别定义/适用性与到期缺项、要求状态/证据引用是否齐全及阶段阻塞规则，**不验证文件中的工程数据、证据真实性、实际设备能力、许可证或法律适用性**。

当前 P01 已填 [P01 类别复核](../data/acceptance/p01-category-review.md)、[候选方案审查](../data/acceptance/p01-proposal.json) 与 [采购关复核](../data/acceptance/p01-purchase.md)（[JSON 记录](../data/acceptance/p01-purchase.json)）。采购关 BLOCKED 只因当前实际购前条件待核；尚未到期的台架、任务验证不阻塞采购。没有实物到货/连接/运行、实验或监管审批结果。当前步骤仍是确认 A/A M 及相机包装、现有卡槽/卡/线材/PC 条件和到手价，然后按用户决定采购和实际测试。

P02 已填 [V0.3 启动审查](../data/acceptance/p02-start-review.md)、[方案审查](../data/acceptance/p02-proposal.json) 与 [软件 bench 审查](../data/acceptance/p02-bench.json)。[软件台架收尾](../data/prototypes/p02-flight-sim/closeout.md)覆盖 E00–E06，当前 bench PASS；方案记录不回改，无硬件采购、实际性能或操作许可结论。
