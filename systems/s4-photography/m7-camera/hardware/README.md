# M7 摄像与光学物料研究

[返回 M7 模块](../README.md) · [整机候选 BOM](../../../../hardware/README.md)

本目录只保存可追溯的 M7 候选器件和独立报价，不是整机定型 BOM，也不是 P01 订单。

2026-12-29 D-018 的具体 Mini A/A M/B/B M 与 SC3336 B 商品报价已追加于 [sensor-quotes.csv](sensor-quotes.csv)，原先厂家系列参考价仍保留。P01 实际采购及参考小计、互斥/配套件、工具复用和验证条件分别以 [采购清单](../../../../prototypes/p01-camera/purchase-list.csv)、[工作计划](../../../../prototypes/p01-camera/work-plan.md) 和 [选型报告](../../../../prototypes/p01-camera/selection.md) 为准；不将原型或配套工具重复计为机载成本。

## 摄像与光学候选清单

| 清单 | 记账与选型口径 |
|---|---|
| [sensor-candidates.csv](sensor-candidates.csv) | 原生采集分辨率、物理尺寸及动态范围等传感器规格 |
| [sensor-quotes.csv](sensor-quotes.csv) | 具体完整摄像头模组/处理板的公开报价及明确标为无报价的询价线索；不同模组是互斥候选 |
| [optics-candidates.csv](optics-candidates.csv) | 含原配镜头的完整模组、独立定焦镜头、手动或电动可变焦。原始规格与查询来源、适配状态、光学比较优先级；没有可靠资料的参数留空 |
| [optics-quotes.csv](optics-quotes.csv) | 独立镜头的公开报价及待询价记录；引用既有整模组报价时不在此重复建立价格行 |
| [nd-filter-candidates.csv](nd-filter-candidates.csv) | ND 滤镜参考产品、尺寸及透射规格、适配缺项，另列待询价的通用倍率目标 |
| [nd-filter-quotes.csv](nd-filter-quotes.csv) | 精确参考型号的单片或套装公开标价（区别币种、数量、用途，不默认可装） |

光学候选的 quote_table 与 quote_key 指向相应报价表：sensor-quotes.csv 用 sku_or_option 关联；optics-quotes.csv 用 quote_id 关联。候选记录的接口、焦距和 FOV 等商品声明不是实测规格；status 表明是否须询价、确认商品选项或测试。

BOM 仍采用 SC3336 B＋RV1103 基线作为参考，镜头已含在完整模组参考价中。仅选择某个独立替换镜头方案时才计相应增量成本（不作为所有候选共用成本）；其他模组与镜头不得相加形成虚假的合计。报价日期保留原始网页查询日期，未知、外币、促销镜像和未验证可购线索不作为已确认采购价。

ND 候选以 quote_id 对应独立 ND 报价表。未核实的通用 ND32/64 目标无报价键、不填零价格，且非已确认商品。按 [D6](../research/aperture-exposure.md) 固定光圈、无自动对焦执行器、无 ND 基础方案，ND 仅作为后续条件性扩展；不把 ND 参考价格增记到基础 BOM。完整模组及已有独立镜头的 D6 复核报价继续引用原表，不重复计价。

[D7](../research/camera-integration.md) 新增 Just-GC4653-Camera（¥67）、LicheeRV-Nano-Basic（¥182）两个独立公开商品选项及 SC4336 询价线索；SC4336 缺少确切单件模组报价，价格/币种为空，不能作为零成本或用 SC4336P 价格代替。摄像头或处理板配套标价不等于交叉平台兼容或实际成交价。对应 OP-012/OP-013 的镜头与接口未知参数保持空值；D7 参考数据不改变候选 BOM。

[M7.3 D1 ISP 架构](../research/isp-architecture.md) 沿用并核对 D7 正常候选的具体商品标价，另在 sensor-quotes.csv 增记 Milk-V Duo 256M（SG2002，SKU 0808010）与 Duo S Basic（SG2000，SKU 0808011）页面 ¥84.90 的低价参考线索。所查商家均标记停产，不作为可采购价、确定板卡或基础 BOM；未证实摄像头、ISP/SDK 或接口匹配。ISP 处理板已含片上 ISP，不为不同控制算法重复增加 ISP 板费用。

后续物料按 [模块化与渐进扩展原则](../../../../docs/modular-design.md) 记录实际替换单元、接口条件以及验证和复用情况。接口数字、连接器、孔位、电压、资源预算等未确定时留空。

技术选型文件、PCB、CAD、装配图或测试报告待讨论后添加。
