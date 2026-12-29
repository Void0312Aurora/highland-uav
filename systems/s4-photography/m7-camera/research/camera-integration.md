# M7.2 · D7 摄像模组、采集链路与主机/驱动适配

讨论及资料查询日期：2026-12-29。状态：**用户接受阶段性研究方向，保留 SC3336 + RV1103 基线，重点研究 GC4653 自主适配，补充 SC4336 候选；任何具体摄像模组、处理板、镜头、接口、采购型号/价格及实测指标均未冻结。**

本页归并原 M7.2 的 D9（模组及接口）与 D10（系统兼容性）。沿用 [M7.1 需求](../requirements.md)、[D1–D4 传感器](sensor-tradeoffs.md)、[D5 镜头/裁切](lens-tradeoffs.md)、[D6 光圈/对焦/ND](aperture-exposure.md) 及 [模块化原则](../../../../docs/modular-design.md)。1080p30 是成片比较基准，而非要求传感器仅采集 1080p；实际预览要求、EIS、照片、接口及最终性能仍待验证。

**后续初选（D-018）：** 用户暂定 P01 为 Mini A + SC3336 Camera (B)，以具体商品选项、官方配套、价格和可扩展性完成 [淘汰性审查](../../../../prototypes/p01-camera/selection.md)；其他传感器适配研究保留，首批不重复采购。待实测和用户确认，不改变正式 BOM。

## 1. 阶段性决策

| 子议题 | 推荐研究方向 | 限制与待确认 |
|---|---|---|
| 采集链路与替换颗粒度 | 首选带原配镜头的独立 RAW MIPI 模组 + 低价带 ISP/硬件编码的处理板；软件自行适配 | 不冻结接口标准、排线、镜头座或主机；必要时将传感器和匹配主机作为整体替换单元 |
| 基线 | SC3336 3MP Camera (B) + RV1103 Pico/Mini A，使用官方配套资源 | 有官方兼容资料；实际成片、低温、双流、EIS、功耗及质量未测试 |
| 重点 4 MP 比较 | GC4653 + RV1103；复用现有 Rockchip 驱动及 RKAIQ IQ 文件 | 平台标称资源匹配且有参考源码，不是即插即用或已实测的组合；需确认具体模组、时序、供电、光学及内存 |
| 新增 4 MP 候选 | SC4336 + RV1103；优先寻找 SDK 中已有设备树/IQ 对应的模组 | 厂商 1440p30 规格与当前驱动声明 1440p25 不同；需核实驱动/时序，精确单件报价未找到 |
| 其他 | SC2336 极低价对照；MIS5001 + RV1106 或满足模式的其他平台；SG2002、USB UVC、集成 IPC 方案作条件性比较 | 不牺牲真实成片质量/稳定性换取表面成本优势；裸芯片自制模组暂不优先 |

具体规格见 [sensor-candidates.csv](../hardware/sensor-candidates.csv)，独立报价见 [sensor-quotes.csv](../hardware/sensor-quotes.csv)，原配镜头及其他光学配置见 [optics-candidates.csv](../hardware/optics-candidates.csv)。当前不修改 [候选 BOM](../../../../hardware/bom.csv) 中的参考基线。

## 2. 采集形态与成本边界

```mermaid
flowchart LR
    Opt[镜头与 CMOS 模组] -->|RAW CSI 数据：候选| Host[适配排线/供电与 SoC CSI 接收]
    Host --> ISP[硬件 ISP 与 IQ 调校]
    ISP --> Geom[校正、裁切、缩放/稳像：待定]
    Geom --> Enc[硬件编码：待定]
    Enc --> Record[M7 本地录像]
    Enc --> Prev[M7 预览 / M10 图传]
    Ctrl[Linux 驱动及控制层] <-->|I2C 与时钟/GPIO：候选| Opt
    Ctrl --> ISP
```

上图只是功能关系，不代表原理图、固定顺序或最终 API。实际预览和录像可在合适阶段分支；RAW 传输与低速配置控制是不同职责，不需要让 CPU 以软件逐位接收 MIPI 高速像素数据。

| 形态 | 主要收益 | 成本与限制 | 优先级 |
|---|---|---|---|
| RAW MIPI + SoC | 直接利用 ISP、硬件编码；采集/调校控制权与替换自由度较高 | 需匹配电气/驱动/IQ；必要时做转接、配置与测试 | 优先 |
| USB UVC（摄像头内置处理） | 标准化类驱动、换主机较方便 | 提前处理/压缩或降规格；ISP 控制、时间戳与延迟待查，可能需额外解码/重编码 | 备选；暂无同口径精确低价报价 |
| 集成 IPC/网络摄像头板 | 集成 ISP、编码及网络接口，可能减少分板 | 需确认可用固件/SDK、真实模式、同步、录像/预览、时延、功耗与重量，避免封闭实现限制升级 | 备选；暂无已核实满足基准的低价确切组合 |
| 裸 CMOS + 自制模组板 | 理论上最大硬件可定制性 | 多路稳压/时序、高速差分布线、柔性连接器、装配、镜头与调校、样品和良率成本 | 后期研究；初期优先成熟模组 |

USB 2.0 标称物理速率 480 Mbit/s，未扣实际协议开销；GC4653 的 1440p30 RAW10 有效像素负载约 1106 Mbit/s，即使 1080p30 RAW10 也约 622 Mbit/s，不能原样通过 USB 2.0 满帧率传输。可比较压缩 UVC、较低帧率或更高规格接口，但不可将先压缩和直接 RAW 采集视作天然等价。

## 3. 公开参考价格与性价比

报价以具体公开商品/选项为依据，详见独立报价表。SC2336 和野火为第三方促销镜像，非确定 SKU 成交价；其他行亦不代表已下单。既有 D1–D6 查询日期保留，D7 已重新核对主要厂家标价并新增斑梨商品报价。本次统一以人民币列出可直接相加的参考组合，外币询价不臆造汇率或混入合计。

| 摄像头候选（型号/商品选项） | 主板候选 | 摄像头 ¥ | 主板 ¥ | 两件参考合计 ¥ | 兼容性 / 价格限制 |
|---|---|---:|---:|---:|---:|---|
| 通用 SC2336 MIPI | Pico Mini A | 25.66 | 44.44 | 70.10 | D1–D4 第三方促销线索，模组/驱动未验证，1080p 原生无裁切余量 |
| [Luckfox SC3336 B，25553](https://www.luckfox.cn/other-modules/cameras/SC3336-3MP-Camera-B) | Pico Mini A | 49.49 | 44.44 | 93.93 | 官方配套参考；无 Flash 版 microSD 另购 |
| 同 SC3336 B | Pico（无排针） | 49.49 | 54.54 | 104.03 | 既有官方参考基线之一 |
| [斑梨/Sipeed Just-GC4653-Camera，商品系列 0903001](https://spotpear.cn/shop/Sipeed-LicheeRV-Nano-SG2002-256MB-WiFi6-ETH/Just-GC4653-Camera.html) | Pico Mini A | 67.00 | 44.44 | 111.44 | 新增 D7 明确销售选项；与 Luckfox 的排线、供电、镜头、IQ、成像及转接费用均待证实 |
| [野火 GC4653 双通道 MIPI](https://tao.hooos.com/goods_Pq5xB9wT3t6ajr4ov5SvvGsPt6-DokRR8IPbyK4J2gs6.html) | Pico Mini A | 168.00 | 44.44 | 212.44 | 鲁班猫配套；第三方优惠页，非已验证 RV1103 配套；适配费另计 |
| 斑梨/Sipeed Just-GC4653-Camera | [LicheeRV-Nano-Basic，0903001](https://spotpear.cn/index.php/shop/Sipeed-LicheeRV-Nano-SG2002-256MB-WiFi6-ETH/LicheeRV-Nano-Basic.html) | 67.00 | 182.00 | 249.00 | 同商品系列配套选项参考；SG2002/256MB，具体固件、30 fps、录像/预览与额外配件需验证 |
| SC4336（非 SC4336P/H 等变体；SDK 模组/IQ 线索见 §5） | Pico Mini A | 待询价 | 44.44 | 待定 | 未找到能核实芯片、镜头和匹配接口的低价单件报价，不把 SC4336P 或批量价代入 |
| [Luckfox MIS5001 A，30590](https://www.luckfox.cn/other-modules/cameras/MIS5001-5MP-Camera-A) | Pico Pro（128MB） | 66.66 | 199.98 | 266.64 | 厂家明确的 RV1106 配套参考，并非 5 MP 所需最低市场价 |
| [Luckfox MIS5001 B，30591](https://www.luckfox.cn/MIS5001-5MP-Camera-B) | Pico Pro（128MB） | 79.79 | 199.98 | 279.77 | 同上，镜头配置不同 |

主板参考来源：[Pico Mini](https://www.luckfox.cn/linux-development-board/Luckfox-Pico-Mini)、[Pico](https://www.luckfox.cn/Luckfox-Pico?ci=100)、[Pico Pro/Max](https://www.luckfox.cn/linux-development-board/Luckfox-Pico-Pro-Max)、[LicheeRV Nano 规格](https://wiki.sipeed.com/hardware/zh/lichee/RV_Nano/1_intro.html)。Sipeed 的 MaixCAM 软件和 LicheeRV Nano 原生 SDK 不宜直接等同；参考 [官方说明](https://wiki.sipeed.com/hardware/en/maixcam/maixcam.html)。

另有 [TYS-46M53-V1](https://www.usb-cameramodule.com/sale-53556002-factory-oem-custom-mipi-dvp-camera-module-gc4653-gc4663-4mp-2k-1080p-wide-angle-lens.html) GC4653/GC4663 OEM 模组选项，供应商公开 US$7.99–12.99、MOQ 1，明确 GC4653（不是 GC4663）、镜头、MIPI 模式/排线及单件实际价格后才纳入组合成本。

以上合计仅为**摄像头＋处理板**，不含 microSD、FFC/转接 PCB、额外镜头/滤光片、稳压及配套、网络/图传、云台、重量/功耗代价、运税及开发测试。不保证任意两件能直接连接，不与 BOM 的互斥方案重复计价。GC4653 ¥67 组合相比 ¥93.93 的最低 SC3336 基线增 ¥17.51（约 18.64%），在未计适配前换来约 23.46% 的源像素数增加（线性约 11.11%），不等价于最终画质提升。其完整系统增量应按：

- C_new = C_host + C_camera + C_adapter + C_extra（另记开发、测试及复用成本）。
- 若复用相同 Pico Mini，零直接硬件成本增量的条件为 C_camera + C_adapter + 相对基线的额外配套价 ≤ ¥49.49；并非目前 ¥67 商品能直接满足的条件。

## 4. 数据率与实际硬件预算

有效像素数据率 R_active = W × H × fps × bits，不含 CSI 包头、空白期、总线开销或对齐；RAW10 30 fps 仅用于一致的物理比较，不能由公式证明某个模组支持该模式。

| 传感器 / 源阵列 | 像素（MP） | 30 fps 有效像素速率（MPix/s） | RAW10 有效负载（Mbit/s） | 1080p 理想无放大裁切上限 |
|---|---:|---:|---:|---:|
| SC2336 1920×1080 | 2.07 | 62.21 | 622.08 | 1.00× |
| SC3336 2304×1296 | 2.99 | 89.58 | 895.80 | 1.20× |
| GC4653 2560×1440 | 3.69 | 110.59 | 1105.92 | 1.33× |
| SC4336 2560×1440（厂家模式） | 3.69 | 110.59 | 1105.92 | 1.33× |
| MIS5001 2592×1944（全 4:3） | 5.04 | 151.17 | 1511.65 | 1.35×（16:9） |

根据 [RV1103 Datasheet Rev1.4，§1.2.8–1.2.9](https://www.rockchips.net/wp-content/uploads/2025/03/Rockchip-RV1103-Datasheet-V1.4-20230725.pdf)，CSI D-PHY 单 lane 标称最高 1.5 Gbit/s，ISP 标称输入上限 4 MP@30 fps；[Pico Mini 规格](https://www.luckfox.cn/linux-development-board/Luckfox-Pico-Mini)提供 2-lane CSI、64MB RAM、USB 2.0 Host/Device。在参考源模式下 GC4653/SC4336 的 3.6864 MP 落在 ISP 标称范围内。两个 lane 在芯片标称极限合计 3 Gbit/s 不保证任一模组/排线可达到该速率。实际驱动的链路时钟见 §5。

MIS5001 全幅 5.04 MP@30 超出 RV1103 标称 ISP 能力。若传感器**端**有真实可用的 16:9 窗口（例如 2592×1458 约 3.78 MP）或其他降采样模式，并能正确适配驱动/IQ/主板，才有机会比较低价 RV1103；在 ISP 接收全幅之后才做软件裁切并不能消除输入负荷。RV1106 的参考能力为 5 MP@30 fps，具体支持的模组模式仍需验证。

### 4.1 内存、编码和双流

GC4653/SC4336 1440p 的理想连续单帧缓存（1 MiB = 2^20 B）：

| 格式 | 字节/帧 | MiB/帧 |
|---|---:|---:|
| RAW10 紧密打包 | 4,608,000 | 4.39 |
| RAW10 解包到 16 bit | 7,372,800 | 7.03 |
| NV12/YUV420（8 bit） | 5,529,600 | 5.27 |
| 示例：三帧 NV12 | 16,588,800 | 15.82 |

实际 stride/对齐、帧缓冲数量、内核、RKAIQ、RAW、ISP、编码器、存储和稳像工作区另计。Pico Mini A/B 都是 64MB RAM；B 的 Flash 并非额外内存。所查 SD 启动 Mini 板级配置的启动 CMA 设为 24M（§5）。不能据以上示例直接断言三帧会全部从 CMA 分配，或内存一定充足；需测实际可用/峰值内存和分配失败情况。

RV1103 数据手册的多通道编码总性能标称 4 MP@30 fps，不等于每个流都达到此规格。仅作像素速率预算示例：1080p30 本地录像加 720p30 预览合计约 89.86 MPix/s；1440p30 加 720p30 则约 138.24 MPix/s。不能当作实际 VENC 并发能力验证。需在实际 pipeline 中测 ISP/RGA/EIS、编码器、DDR、CMA、预览时延及存储，M7.3/M7.4 继续研究。

### 4.2 画质收益与高原条件

GC4653/SC4336 相比 SC3336，理想最大线性裁切倍率从 1.20× 提高至 1.33×。沿用 D5 的示例 z_cal × z_EIS = 1.155（非实测），1440p 与 SC3336 的剩余额外变焦倍率约分别为 1.154× 与 1.039×；仍需证明相同最终视场的边缘清晰度。D1–D4、D5 公式可用 [camera_tradeoffs.py](../simulation/camera_tradeoffs.py) 和 [lens_tradeoffs.py](../simulation/lens_tradeoffs.py) 复算。

GC4653 和 SC4336 的标称有效像素间距均为 2.0 μm，1440p 模式理论面积均约 14.75 mm²，SC3336 对应约 17.92 mm²。同场景辐亮度、曝光、光学透过率及光电效率的理想假设下，GC4653 配 F2.0 整幅集光相对 SC3336 B 约 0.82，配 F1.8 约 1.02；SC4336 同几何条件具有相同的面积/光圈比，不代表 QE、噪声或 DR 相同。若 ¥67 模组恰为 [Sipeed MaixCAM 文档](https://wiki.sipeed.com/hardware/en/maixcam/cameras.html) 描述的 GC4653（f=3.05 mm、F2.5），则整幅理想集光约 0.53，且镜头视场/畸变须另测；**商品与该镜头一致性尚未证实，不能将 F2.5 或 F1.8 当作该商品确定配置**。

高原使用还需比较温度及曝光：GC4653 芯片标称运行 −20~80℃、稳定图像 0~60℃；SC3336 与 SC4336 标称运行 −30~85℃、最佳 IQ −20~60℃。三者标称 DR 分别 81、78、77 dB，非统一工况数据，不能直接推断成片或雪景高光/阴影表现。上述为芯片规格，不等于完整模组、镜头、排线、主板、存储的低温/高海拔可靠性。

## 5. SDK 源码实查与兼容性矩阵

### 5.1 证据及版本

实际通过 GitHub API 核查 [LuckfoxTECH/luckfox-pico 的 commit 9765a709db7dc0732a53f1665e0c0f0074764ec7](https://github.com/LuckfoxTECH/luckfox-pico/tree/9765a709db7dc0732a53f1665e0c0f0074764ec7)。以下结论限于该版本的源码/配置，不等于成品固件已编译、传感器已连接、接口已核实或实验验证成功。

| 源码/配置文件（固定版本） | 实查结果 |
|---|---|
| [gc4653.c](https://github.com/LuckfoxTECH/luckfox-pico/blob/9765a709db7dc0732a53f1665e0c0f0074764ec7/sysdrv/source/kernel/drivers/media/i2c/gc4653.c) | Rockchip 的 Linux V4L2 sensor 驱动（GPL-2.0）；包含 `galaxycore,gc4653`、芯片检测、供电/24MHz 时钟、寄存器初始化、曝光/增益、流开关、镜像翻转；声明线性 2560×1440@30 fps、2-lane RAW10 SGRBG；link_freq=324MHz |
| [sc4336.c](https://github.com/LuckfoxTECH/luckfox-pico/blob/9765a709db7dc0732a53f1665e0c0f0074764ec7/sysdrv/source/kernel/drivers/media/i2c/sc4336.c) | 现有 `smartsens,sc4336` V4L2 驱动；2-lane RAW10 SBGGR、link_freq=315MHz、24MHz XVCLK；线性 2560×1440 模式的 max_fps 帧间隔分子 10000、分母 250000，即 **25 fps**，与厂商 30 fps 输出规格不同 |
| [Kconfig](https://github.com/LuckfoxTECH/luckfox-pico/blob/9765a709db7dc0732a53f1665e0c0f0074764ec7/sysdrv/source/kernel/drivers/media/i2c/Kconfig) / [Makefile](https://github.com/LuckfoxTECH/luckfox-pico/blob/9765a709db7dc0732a53f1665e0c0f0074764ec7/sysdrv/source/kernel/drivers/media/i2c/Makefile) | 可选 `CONFIG_VIDEO_GC4653` → gc4653.o、`CONFIG_VIDEO_SC4336` → sc4336.o；SC4336P 为不同驱动选项，不可直接替代 |
| [Pico Mini 所用内核 defconfig](https://github.com/LuckfoxTECH/luckfox-pico/blob/9765a709db7dc0732a53f1665e0c0f0074764ec7/sysdrv/source/kernel/arch/arm/configs/luckfox_rv1106_linux_defconfig) | 查见 Rockchip CIF/ISP、SC3336、MIS5001 为模块；未见启用 `CONFIG_VIDEO_GC4653` 或 `CONFIG_VIDEO_SC4336`，仍须核对实际最终合并配置和镜像内容 |
| [Mini SD 板级 mk](https://github.com/LuckfoxTECH/luckfox-pico/blob/9765a709db7dc0732a53f1665e0c0f0074764ec7/project/cfg/BoardConfig_IPC/BoardConfig-SD_CARD-Buildroot-RV1103_Luckfox_Pico_Mini-IPC.mk) | RV1103 Mini 使用 SDK 的 rv1106 构建目标、上述 defconfig、rv1103g-luckfox-pico-mini.dts，CMA 24M；默认选择 SC3336、SC4336 的 IQ JSON 及 SC4336 CAC，不包含 GC4653 IQ |
| [Mini DTS](https://github.com/LuckfoxTECH/luckfox-pico/blob/9765a709db7dc0732a53f1665e0c0f0074764ec7/sysdrv/source/kernel/arch/arm/boot/dts/rv1103g-luckfox-pico-mini.dts) / [共用 camera DTSI](https://github.com/LuckfoxTECH/luckfox-pico/blob/9765a709db7dc0732a53f1665e0c0f0074764ec7/sysdrv/source/kernel/arch/arm/boot/dts/rv1103-luckfox-pico-ipc.dtsi) | 已有两条数据 lane 及 CSI/CIF/ISP 路径，SC3336、SC4336（模块/镜头识别字符串 OT01 / 40IRC_F16）等参考节点；所查 DTSI 无 GC4653 节点。共享接口的替代模组不代表同时连接/采集 |
| [SDK 的 RV1106 RKAIQ IQ 文件目录](https://github.com/LuckfoxTECH/luckfox-pico/tree/9765a709db7dc0732a53f1665e0c0f0074764ec7/media/isp/release_camera_engine_rkaiq_rv1106_arm-rockchip830-linux-uclibcgnueabihf/isp_iqfiles) | 查见 GC4653 两套 IQ JSON/.bin：`gc4653_CMK-OT2117-PC1_30IRC-F16`、`gc4653_YT10120_30IRC-4M-F20`；SC4336 亦有 `sc4336_OT01_40IRC_F16`、`sc4336_CMK-OT2117-PC1_30IRC-F16` 等及相关 CAC 资料。按实际模块/镜头标定及 SDK/ISP 版本使用，不从文件名推定已确认商品或光圈 |

CSI DDR 数据速率的名义换算为 R_lane = 2 × link_freq。GC4653 参考线性模式 648 Mbit/s/lane、合计 1296 Mbit/s；有效像素 1105.92 Mbit/s，约为该链路速率的 85.3%（不含开销）；名义 pixel_rate 129.6 MPix/s。SC4336 参考速率 630 Mbit/s/lane、合计 1260 Mbit/s，当前驱动声明 25 fps 时有效负载 921.6 Mbit/s；30 fps 的厂商模式需另确认时序/寄存器及完整 pipeline，不能简单修改帧率字段冒充适配。并不据 link_freq 或 fps 单独推断曝光行时间、HDR 与真实读出时间。

### 5.2 新增 SC4336 候选的依据

[SmartSens SC4336 Product Flyer V3.0](https://smartsens.oss-cn-beijing.aliyuncs.com/web/products/SC4336_V3.0.pdf) 给出：4 MP，像素阵列 2568×1448、标称输出模式 2560×1440@30 fps，2.0 μm、1/3″，1/2 lane MIPI 8/10 bit RAW RGB，DR 77 dB，运行 −30~85℃、最佳 IQ −20~60℃；卷帘快门见 [厂家产品列表](https://www.smartsenstech.com/en/products_list?products_label=sc)。以输出模式而非包含边缘的阵列计算面积/负载。

这是与 GC4653 相同 1440p 有效采样和理论裁切余量的候选。SDK 现有设备树、默认 IQ 选择及可复用驱动是适配上的正向证据，但上述 25/30 fps 差异、更换后实际连接与 IQ 调校须单独验证。优先询价 SC4336 对应 OT01 或其他已知 IQ 配套模组；IQ 文件中的名称是匹配线索，非已核实可购买的准确货号。未找到可靠的精确单件模组价，不用 SC4336P/H、裸芯片批量报价或其他平台相机价填补空值。

### 5.3 板级组合状态（非认证互换清单）

| 组合 | 芯片/主机标称能力及源码 | 模组匹配状态及主要缺项 |
|---|---|---|
| SC3336 B + RV1103 Pico/Mini | 2.99 MP；厂商配套，默认驱动/IQ | 基准候选；实际 RAW/YUV/录像预览、成片与环境/资源仍需验证 |
| GC4653 + RV1103 Mini | 3.69 MP@30；现有驱动及两套 IQ，未入默认 Mini 配置 | 自主适配候选；需确认低价模组、FPC/供电、设备树/启用驱动、准确 IQ、30 fps 及双流 |
| SC4336 + RV1103 Mini | 3.69 MP；设备树/默认 IQ 线索，驱动需启用；参考 25 fps 模式，芯片标称 30 fps | 新增候选；询价确认模组，适配接口，验证 30 fps 时序、成片及内存 |
| SC2336 + RV1103 Mini | 2.07 MP 数据率较小 | 不因参数合适认定通用模组兼容；无稳像裁切冗余 |
| MIS5001 + RV1103 Mini | 全幅约 5.04 MP@30 超标 | 除非证实传感器端窗口/降采样模式和驱动/IQ 适配，否则不作为全幅方案 |
| MIS5001 A/B + RV1106 Pro/Max | 厂家配套、ISP 公称 5 MP@30 | 仅参考兼容组合，实际视频源模式/裁切、资源、成本待确认 |
| GC4653 + SG2002 LicheeRV Nano | 商家配套摄像头选项、板载更多 RAM | 待确认板卡版本、准确镜头/排线/SDK 原生资源、固件及功能；成本明显更高 |

## 6. 自主适配实施路线（尚未实施）

驱动负责低速控制及传感器模式接入，CSI/CIF 接收和 ISP/VENC 使用 SoC 现有硬件及 SDK。优先复用已有内核驱动和媒体栈，不从零实现整套 CSI、ISP；确有缺项时再开发/修改相应组件。

| 阶段 | 工作内容与验证门槛 |
|---|---|
| A0 确认采购配置 | 获取准确模组/硬件版本、传感器原始规格、真实分辨率/帧率/Bayer、镜头/IR 滤光片、接口定义、供电/时钟/复位/待机时序、单件价与配件清单；优先找与现有 IQ 匹配的模组。 |
| A1 电气及物理适配 | 核对两端 FPC/FFC pin 数/间距/接触面/方向、MIPI D-PHY 时钟及各差分 lane 极性、地、I2C 电平、XVCLK、reset/pwdn、模拟/数字/IO 供电及模组是否已带稳压；若仅映射不同且电气满足，比较短的受控阻抗转接 PCB/排线。不可仅因 MIPI 命名相同直接接电，更不能软件补足不匹配的电压或电气连接。断电装配，核对后在安全地面限流台架上验证，避免热插拔或盲试引脚。 |
| A2 内核与设备树 | 固定 SDK/板卡及编译目标版本；在最终生效内核配置启用 `CONFIG_VIDEO_GC4653` 或 `CONFIG_VIDEO_SC4336`（m/y 据系统加载策略）；基于参考 DTS/DTSI 处理实际 compatible、I2C 7-bit 地址、正确的 clock、regulator、GPIO 极性、data-lanes/remote-endpoint，按真实模块/镜头命名匹配 IQ；避免冲突的传感器节点。编译 kernel/DTB/modules，按板级配置安装相应 IQ/CAC（若适用），保留构建日志、补丁及可回退固件。 |
| A3 传感器/RAW 采集 | 核对驱动 probe/chip ID、时钟、电源、MIPI 数据格式与帧率；例如用 `dmesg`、`media-ctl -p`、`v4l2-ctl --list-devices`、在正确节点枚举格式及实测帧间隔/丢帧/CSI 错误；必要时采集受支持的 RAW 测试帧。设备节点不能预设为 /dev/video0，测试路径以实际 media graph 为准。不把探测成功等同于图像正常。 |
| A4 ISP 基本出图与标定 | 使用同版本、实际模块/镜头匹配的 GC4653/SC4336 IQ；记录 RAW 黑电平、Bayer顺序、增益及曝光范围，验证 LSC、AE、AWB、色彩矩阵、色调曲线、噪声及锐化；只改有依据的配置，不把 SC3336 IQ 改名冒充 GC4653。用灰阶、色卡、均匀场、细节靶和实际景物比较。完整 ISP 决策与调校进入 M7.3。 |
| A5 录像/预览及稳像 | 在相同成片 1080p30 目标下记录实际输入/输出帧率、画面质量、帧时间戳和与姿态时序的对应、双流/编码/存储、CPU/RAM/CMA、丢帧、延迟、功耗与热；验证低资源时是否能降预览规格而保持重要录像功能。M7.4 再定编码/存储/图传策略。 |
| A6 统一台架比较与升级判定 | 与 SC3336 基准同输出视场、相同光照/曝光工况做清晰度、高光裁切、阴影噪声、AE/AWB 响应、EIS/卷帘残余、低温启动/温漂、热循环及安全地面振动测试。确认适配、质量、功耗和峰值电力、可靠性及全系统增量成本后再决定正式型号。 |

参考物理接口资料：[Pico Mini 原理图](https://files.luckfox.com/wiki/Luckfox-Pico/PDF/Luckfox%20Pico%20Mini_pub_sch.pdf) 中的 CAM 连接器为 20 Pin；[LicheeRV Nano 规格](https://wiki.sipeed.com/hardware/zh/lichee/RV_Nano/1_intro.html) 为 22 Pin 主板 CSI，且 [70418 版原理图](https://dl.sipeed.com/fileList/LICHEE/LicheeRV_Nano/02_Schematic/LicheeRV_Nano-70418_Schematic.pdf) 有不同板版对 GC4653 的信号映射变化。具体 ¥67 模组本体及附带排线 Pin 数、方向、供电/电平尚未确认，不能从主板 Pin 数推定模组端的详细定义。参照 [Luckfox CSI Camera 指南](https://wiki.luckfox.com/Luckfox-Pico-Plus-Mini/CSI-Camera/) 和 [连接/排错指南](https://wiki.luckfox.com/Luckfox-Pico-RV1106/FAQ/Camera/)。

## 7. 模块化与软件、配置许可

- M7 内部允许摄像头/镜头/主机/驱动/IQ 组成经验证的匹配替换单元；模块的外层供电、安装、控制和视频数据/时间戳、能力报告及错误/降级行为保持可定义、可测试和可版本化，不约定任何最终电压、引脚、连接器、协议、安装孔位或资源配额。
- 使用抽象相机能力及适配层，实现可复用的录制、曝光、预览等上层功能；实际 SDK/驱动/ISP 兼容条件与配置版本独立记录。对于不支持的功能明确报告，不靠伪成功掩盖缺项。镜头、滤镜、固件及模组变化可能要求重新标定，不保证任意替换或热插拔。
- 摄像故障及图传堵塞不应破坏基本飞控/保护。保持验证过的计算、供电、控制与视频的故障隔离；新的接口/硬件接入和飞行须经独立安全验证。
- 源码核查阶段只记录固定版本链接与工程结论，未复制第三方内核源程序或 IQ 文件入仓。项目原创代码和文档的 [MIT](../../../../LICENSE) 许可不重新授权第三方依赖；复用/修改 Rockchip/Linux GPL 驱动或使用 IQ 数据、SDK 组件时保留、核查各自许可证、版本和声明。

## 8. 接续 M7.3

D7 研究方向已获认可；采集模式、驱动适配与成片的上述验证仍是开放事项。可先进入 **M7.3 ISP 图像信号处理器** 的设计讨论，无需等所有候选硬件购买/测试完毕。把 RAW 进入 ISP 到可供编码和预览的图像之间的实际处理、质量及资源限制厘清，反向约束 M7.2 选型；随后进入 M7.4 编码/存储/实时预览。M7.3 D1 的 [ISP 实现方式及软件/硬件职责](isp-architecture.md) 现已有阶段性研究共识；接续 D2 的原始数据与基础处理链，再讨论其余算法、标定和高原画质，[摄影后续路线](../requirements.md#讨论编号与后续路线) 记录建议议题。

**本次状态：仅完成设计研究、价格记录及 SDK 源码核查，无驱动编译、硬件接线、采购、实测或最终接口确认；不改变 BOM。**
