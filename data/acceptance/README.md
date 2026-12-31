# 配置审查记录

依据 [验收基线](../../config/acceptance-baseline.json) 和 [阶段工作约定](../../docs/acceptance.md)。

- [p01-category-review.md](p01-category-review.md)：2026-12-29 D-021 / V0.2 的 11 类逐对象复核、补漏、不适用与暂未开展理由；已据此更新下列阶段 review（原 V0.1 在 Git 历史）。没有新增实物或成交证据。
- [p01-proposal.json](p01-proposal.json)：2026-12-29 P01 与拟购组件、辅助设备的**资料/候选**审查，不是实验记录、订单、正式 BOM 或飞行许可。
- [p01-purchase.md](p01-purchase.md) · [p01-purchase.json](p01-purchase.json)：2026-12-29 **采购关复核**（同一候选配置），实际选项、卖家/配送/包装、复用与 PC 条件及环境边界初筛待确认；当前 BLOCKED。区分已核资料与实际确认，后续实测不阻塞此关。
- [p02-start-review.md](p02-start-review.md) · [p02-proposal.json](p02-proposal.json) · [p02-bench.json](p02-bench.json)：2026-12-31 V0.3 / D-022。P02 已启动软件环境准备，完成方案/11 类适用性审查；无采购动作。方案 CONDITIONAL；bench 已更新 [E00–E02 名义实验证据](../prototypes/p02-flight-sim/e00-e02/README.md) 与 [E03 风扰动](../prototypes/p02-flight-sim/e03/README.md)，仍因 E04–E06 等缺项为 BLOCKED，不宣称完整 P02 或实机通过。
- V0.3 复核 P01 的有效条目、类别以及两个当前 review 的逐项内容与结果均不变；JSON revision/复核日期和限制说明已更新。原有证据仍是 2026-12-29 快照，不是新的询价、采购或测试结果。
- 后续按 profile、实际配置版本和 gate 生成独立审查记录，关联真实材料、测试 ID、接口/参数及历史决策，保留失败和变更。UOM、身份/证件、产品码/登记二维码、敏感坐标及凭据不进入公开 Git。需要私有证据时只记去标识化引用。

证据类型示例：`document`（项目文档），`vendor`（厂商声明），`quote`（报价），`calculation`，`simulation`，`inspection`（实物核查），`bench`，`flight`，`official`（规范/平台通知），`private_reference`（去标识的真实私有证据索引），`decision`（用户/项目决策）。类型不是证据真实性认证。
