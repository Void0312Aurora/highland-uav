# 配置审查记录

依据 [验收基线](../../config/acceptance-baseline.json) 和 [阶段工作约定](../../docs/acceptance.md)。

- [p01-proposal.json](p01-proposal.json)：2026-12-29 当前 P01 与实际拟购组件、辅助设备的**资料/候选**审查，不是实验记录、订单、正式 BOM 或飞行许可。
- 后续按 profile、实际配置版本和 gate 生成独立审查记录，关联真实材料、测试 ID、接口/参数及历史决策，保留失败和变更。UOM、身份/证件、产品码/登记二维码、敏感坐标及凭据不进入公开 Git。需要私有证据时只记去标识化引用。

证据类型示例：`document`（项目文档），`vendor`（厂商声明），`quote`（报价），`calculation`，`simulation`，`inspection`（实物核查），`bench`，`flight`，`official`（规范/平台通知），`private_reference`（去标识的真实私有证据索引），`decision`（用户/项目决策）。类型不是证据真实性认证。
