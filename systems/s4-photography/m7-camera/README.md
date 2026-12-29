# M7 · 摄像模块

状态：部分定义，当前仅推进独立有线 [P01 摄像台架](../../../prototypes/p01-camera/README.md)。用户暂定 Mini A + SC3336 B，未下单、未实测；M7 完整成像指标、机载接口与 BOM 尚未冻结。

## 要求、研究与配置

- [摄影需求及画质等价性](requirements.md)：M7.1、候选成片/预览、软件替代边界及原 M7.2/M7.3 后续议题。
- [M7 局部验收配置](acceptance.json)：已有摄影约束及研究指标。通过根 [验收基线](../../../config/README.md) 和实际原型一起审查，不视为整机或完整 M7 已通过。

| 议题 | 技术讨论与证据 |
|---|---|
| M7.2 D1–D4 | [传感器、分辨率、动态范围与读出](research/sensor-tradeoffs.md) |
| M7.2 D5 | [镜头、视场、变焦与裁切](research/lens-tradeoffs.md) |
| M7.2 D6 | [光圈、景深、曝光和 ND](research/aperture-exposure.md) |
| M7.2 D7 | [模组匹配、GC4653/SC4336 与驱动适配](research/camera-integration.md) |
| M7.3 D1 | [ISP 实现、硬件能力、自研与开源](research/isp-architecture.md) |
| M7.3 D2–D7 等 | [后续待研究议题](requirements.md#讨论编号与后续路线)，由真实实验问题触发 |

## 可复用资料

- [hardware/](hardware/README.md)：传感器/主板、光学件和 ND 候选及对应报价，来源、适配性、日期和不确定性。有新报价在相应原表追加，互斥方案不相加。
- [simulation/](simulation/README.md)：传感器、镜头、曝光三个物理模型及复算命令。理论预测不是实际成像性能。
- [P01 选型与 DIY 改装](../../../prototypes/p01-camera/selection.md)、[采购表](../../../prototypes/p01-camera/purchase-list.csv)、[实验](../../../data/prototypes/p01-camera/README.md)：本轮实际任务/证据由原型与记录目录维护，不重复保存。

## 软件实现状态

[M7.2 D7 摄像驱动适配路线](research/camera-integration.md) 已记录固定版本 Luckfox SDK 的 GC4653/SC4336 V4L2 驱动、内核/设备树和 IQ 配置证据，计划按模块兼容性、编译、采集、ISP 与双流测试逐步验证。当前未实现或编译适配驱动，也未引入第三方源码；项目原创实现采用 MIT，第三方驱动/SDK 遵循各自许可。

[M7.3 D1 ISP 架构](research/isp-architecture.md) 已记录硬件 ISP 数据平面与自主控制/标定策略的分工、RKAIQ 预编译库及自定义 AE/AWB 回调接口的实际源码/导出符号证据、开放参考项目及验证路线。初期保留默认硬件 ISP/AIQ 对照，并比较自主参数、回调及 PC 参考 ISP；尚未实施、编译或测试算法，也不确定最终 API。
