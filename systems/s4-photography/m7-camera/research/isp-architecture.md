# M7.3 · D1 ISP 实现方式与软硬件职责

讨论、证据及报价查询日期：2026-12-29。状态：**用户接受硬件 ISP + 自主软件控制/标定的阶段性研究方向；保留 RV1103 基线及其他主机比较。具体型号、硬件/软件接口、采集/输出格式和资源预算均未冻结，不变更正式选型或候选 BOM。** 本页基于物理模型、理论资源估算、厂商资料及固定版本 SDK 实查，尚无本项目板级运行、成片、功耗或环境实测。

沿用 [M7.1 需求与软件等价性](../requirements.md)、[M7.2 传感器](sensor-tradeoffs.md)、[镜头/裁切](lens-tradeoffs.md)、[光圈/ND](aperture-exposure.md)、[D7 模组与驱动适配](camera-integration.md) 和 [模块化原则](../../../../docs/modular-design.md)。1080p30 为成片比较基准；SC3336 的 2304×1296、GC4653/SC4336 的 2560×1440 为源模式比较，允许为稳像/校正保留采样余量；不预设最终录像或预览接口。

**后续实施（D-018）：** P01 用户暂定 RV1103 Mini A + SC3336 B，推荐 A M 预焊排针选项；板载 NAND 不等于 RAM，不为 ISP 性能而选 B。见[具体选项、报价、参考配置及复用条件](../../../../prototypes/p01-camera/selection.md)。实际板级 ISP、双流与落盘仍由 P01 试验决定，不变更本页理论/候选比较口径。

## 1. 物理与计算原理

感光像素的光电子数期望值可写为 $\mu_e=A_{\mathrm{pix}}t_e\int E_\lambda(\lambda)\lambda\eta(\lambda)/(hc)\,\mathrm d\lambda$，其中 $E_\lambda$ 是像面光谱辐照度（已包含光学系统），$\eta$ 包含颜色滤镜与量子效率。理想散粒噪声方差等于 $\mu_e$，故散粒噪声限制下 SNR 为 $\sqrt{\mu_e}$。增益不能创造入射光子。

考虑电荷饱和、读出噪声、黑电平及 ADC 量化，可作示意模型 $r_i=\operatorname{clip}_{[0,2^b-1]}\bigl[\operatorname{round}(B_i+g\min(Q_{e,i},Q_{\mathrm{sat}})+n_{r,i})\bigr]$，此处增益与噪声换算到数字码值单位。RAW10 是每个 Bayer 感光点的一次颜色滤镜采样、至多 1024 个数字编码，并非每个点已有三个颜色通道，也不意味着实际传感器动态范围或有效位数为 10 bit。偏差、坏点和镜头阴影可标定；噪声及缺失颜色可估计；已完全饱和的光学信息、遮挡和严重运动模糊不能通过 ISP 保证恢复。

以下为逻辑功能链，不代表芯片内部实际固定顺序或最终 API：

```mermaid
flowchart TD
    RAW[CMOS RAW / CSI] --> Pre[原始域校正：黑电平、坏点、线性化、镜头阴影]
    Pre --> Merge[RAW 降噪与可选真实多曝光 HDR 合成]
    Merge --> Color[白平衡、去马赛克、颜色矩阵]
    Color --> Tone[色调、伽马、LUT、YUV 转换]
    Tone --> Post[降噪、锐化、几何校正/裁切/缩放：待验证]
    Post --> V[送编码/本地录像及预览的图像]
    Pre --> Stats[ISP 测光、白平衡等统计]
    Stats --> Ctrl[CPU：曝光、白平衡和 IQ 策略]
    Ctrl -->|传感器快门/增益| RAW
    Ctrl -->|ISP 参数| Pre
    Ctrl --> Color
    Ctrl --> Tone
```

- BLC/LSC 可用 $r'_{x,y}=k_{x,y}(r_{x,y}-B)$ 表示校正的概念；系数应由匹配的传感器/镜头、增益、温度和标定结果确定，不随意从其他模组继承。
- Bayer 去马赛克可用同色邻域进行插值，如红色像素上的绿色分量估计为上下左右四个绿色样点平均值；更高级的边缘自适应算法需权衡伪色、细节、噪声和计算量。
- 白平衡及色彩校正可抽象为 $\boldsymbol c'=M\operatorname{diag}(g_R,g_G,g_B)\boldsymbol c$；后续可由查找表实现传递函数、色调映射等。计算和求取系数属于不同任务；具体阶段顺序与参数精度按芯片和模式验证。
- HDR 合成必须有相应的真实采集信息；单曝光色调映射只是重新分配已记录动态范围。D7 中核查的 GC4653、SC4336 参考模式为线性模式，不能因 ISP 宣传支持 HDR 就宣称可用多曝光合成。

## 2. RV1103 硬件与软件实查

### 2.1 硬件能力

[Rockchip 官方 RV1103 产品资料](https://www.rock-chips.com/a/cn/product/RV11xilie/2022/0926/1662.html)、[RV1103 Datasheet Rev 1.4（2023-07-25，公开镜像）](https://www.rockchips.net/wp-content/uploads/2025/03/Rockchip-RV1103-Datasheet-V1.4-20230725.pdf) §1.2.7–1.2.9 和 [Luckfox Pico Mini 商品参数](https://www.luckfox.cn/linux-development-board/Luckfox-Pico-Mini) 给出：单核 Cortex-A7（Mini 页面标称 1.2 GHz，实际运行时钟/DVFS 待查）、64 MB DDR2、板级 2-lane MIPI CSI、4 MP@30 fps ISP、H.264/H.265 硬件编码（4 MP@30 fps 标称总能力）、0.5 TOPS NPU。MCU/NPU 不是可直接相加的通用 CPU 算力；整数神经网络推理需匹配模型、算子、精度和内存。

| 功能 | RV1103 数据手册能力及边界 |
| --- | --- |
| 原始域校正 | BLC、静态/动态坏点/簇校正 DPCC、LSC、sensor expander；存在能力不等于每种 sensor 模式都已正确调校 |
| RAW 域降噪与色差 | Bayer 空间/时间降噪、CAC、绿色通道不均衡校正 |
| 色彩重建 | 自适应去马赛克、CCM、RGB/YUV 颜色空间转换、Gamma、3D LUT |
| 宽动态范围 | 两路/帧真实曝光合成、DRC 色调映射；具体 sensor 输出模式、同步、重影及有效范围待验证 |
| 统计/反馈 | AE/直方图、AWB、AF 等统计；固定手动对焦方案不需要机载自动对焦执行器 |
| 输出后处理 | 去雾/增强、锐化、YUV 空间降噪、局部增益、多个输出路径与缩放 |
| 畸变及几何 | LDCH 数据手册明确仅水平方向；RGA 可转换格式、缩放、镜像及直角旋转，不能据此断言可完成任意二维坐标重映射/陀螺仪 EIS。M7.3 D6 验证实际路径。 |

4 MP@30 fps 是标称上限；启用具体 RAW/HDR/降噪/EIS 功能并同时预览、录像、编码及落盘的能力、ISP 内部位宽、实际 DDR 吞吐与峰值占用均未实测。硬件 ISP 采用专用流水线及受支持的配置参数，并非任意可编程通用计算器。

### 2.2 固定 SDK 版本和开放边界

沿用 D7 核查的 [LuckfoxTECH/luckfox-pico commit 9765a709db7dc0732a53f1665e0c0f0074764ec7](https://github.com/LuckfoxTECH/luckfox-pico/tree/9765a709db7dc0732a53f1665e0c0f0074764ec7)。Mini 使用 SDK 的 rv1106 构建目标；RV1103 设备树继承 rv1106，ISP 驱动的 rv1106 匹配项为 `ISP_V32`。具体生效固件和配置以实物为准。

| 资料（固定版本） | 实查及可自行开发部分 |
| --- | --- |
| [内核 Rockchip ISP 驱动](https://github.com/LuckfoxTECH/luckfox-pico/tree/9765a709db7dc0732a53f1665e0c0f0074764ec7/sysdrv/source/kernel/drivers/media/platform/rockchip/isp)、[hw.c](https://github.com/LuckfoxTECH/luckfox-pico/blob/9765a709db7dc0732a53f1665e0c0f0074764ec7/sysdrv/source/kernel/drivers/media/platform/rockchip/isp/hw.c)、[isp_params_v32.c](https://github.com/LuckfoxTECH/luckfox-pico/blob/9765a709db7dc0732a53f1665e0c0f0074764ec7/sysdrv/source/kernel/drivers/media/platform/rockchip/isp/isp_params_v32.c)、[rk-isp32-config.h](https://github.com/LuckfoxTECH/luckfox-pico/blob/9765a709db7dc0732a53f1665e0c0f0074764ec7/sysdrv/source/kernel/include/uapi/linux/rk-isp32-config.h) | 驱动、ISP 参数与统计数据结构可研究；允许进一步研究自主控制层，但需要正确的参数/统计同步、传感器控制和验证，不是可完全重写芯片逻辑 |
| [SDK media/isp](https://github.com/LuckfoxTECH/luckfox-pico/tree/9765a709db7dc0732a53f1665e0c0f0074764ec7/media/isp)、[Makefile](https://github.com/LuckfoxTECH/luckfox-pico/blob/9765a709db7dc0732a53f1665e0c0f0074764ec7/media/isp/Makefile) | 所查树有各平台预编译 release 目录；构建文件支持另行提供 camera_engine_rkaiq 源码的路径，但此树未包含对应完整 AIQ 算法源码。公开 SDK、开源内核驱动、可配置硬件、完整算法开源是不同概念 |
| [RV1106 RKAIQ release](https://github.com/LuckfoxTECH/luckfox-pico/tree/9765a709db7dc0732a53f1665e0c0f0074764ec7/media/isp/release_camera_engine_rkaiq_rv1106_arm-rockchip830-linux-uclibcgnueabihf) | 含 lib（librkaiq.so/.a 等）、include、isp_iqfiles、demo；release_version.txt 指向 cd321b8121fda6ed1bedb60d20fef84a1659815a（2024-04-30）。该版本库和头文件应匹配使用 |
| [UAPI2 头文件目录](https://github.com/LuckfoxTECH/luckfox-pico/tree/9765a709db7dc0732a53f1665e0c0f0074764ec7/media/isp/release_camera_engine_rkaiq_rv1106_arm-rockchip830-linux-uclibcgnueabihf/include/rkaiq/uAPI2) | 有曝光、AWB、CCM、BLC、降噪、锐化等控制头文件和自定义 AE/AWB 回调。不是每个声明都保证在 RV1103 的具体构建/模式可用 |
| [IQ 目录](https://github.com/LuckfoxTECH/luckfox-pico/tree/9765a709db7dc0732a53f1665e0c0f0074764ec7/media/isp/release_camera_engine_rkaiq_rv1106_arm-rockchip830-linux-uclibcgnueabihf/isp_iqfiles) | 包含与具体传感器/镜头相匹配的 JSON/.bin 等；GC4653、SC4336 匹配线索见 D7。可研究、生成和调整经验证的本项目参数，但不能任意替换其它模组 IQ |

进一步实际读取该 release 的 `librkaiq.so` ELF 动态符号（未运行或修改该库），确认导出：

```text
rk_aiq_uapi2_customAE_register / _enable / _unRegister
rk_aiq_uapi2_customAWB_register / _enable / _unRegister
rk_aiq_uapi2_sysctl_get3AStats / get3AStatsBlk / release3AStatsRef
rk_aiq_uapi2_setExpMode / setExpGainRange / setExpTimeRange
rk_aiq_uapi2_setWBMode / setMWBGain / setMWBCT
```

其中简写共享各自前缀；实际函数名、类型和 ABI 以对应头文件为准。`rk_aiq_user_api2_custom_ae.h`、`rk_aiq_user_api2_custom_awb.h` 描述注册回调（初始化、运行、退出等）及启用自定义算法时替代对应原厂算法的机制。故可优先研究用统计数据和回调自行实现曝光/白平衡控制，保留专用像素运算。只确认头文件和库导出，不代表回调注册成功、对所有模式可用或性能已验证；应避免原厂、自定义控制同时竞争传感器曝光/增益。当前不确定最终 API。

参考 [Luckfox RKMPI 指南](https://wiki.luckfox.com/Luckfox-Pico-RV1106/RKMPI/)，原厂示例通过 ISP/AIQ 初始化、准备运行及 VI 通道等获得 ISP 输出；不会为了自行控制算法而必须重写 MIPI 数据接收。使用实际 media graph、正确节点和 buffer 格式，避免预设裸 RAW 或处理后 YUV 的设备号。后端接口可在使用时逐步封装。

## 3. 理论计算量、内存与成本约束

源像素速率 $P=WHf$。若 1.2 GHz CPU 的全部时钟周期都能用于处理像素，理论周期上限为 $1.2\times10^9/P$；不是算法耗时测试，未扣除 Linux、控制/编码、I/O、实际时钟与其他任务。

| 源模式 | MPix/s | 理论 cycles/pixel |
| --- | ---: | ---: |
| 1920×1080@30 | 62.208 | 19.29 |
| SC3336 2304×1296@30 | 89.57952 | 13.40 |
| GC4653 / SC4336 2560×1440@30 目标 | 110.592 | 10.85 |
| SC4336 2560×1440@25 所查参考模式 | 92.160 | 13.02 |

例如一个 3×3 CCM 需要 9 次标量乘法和 6 次加法/输出 RGB 像素；1440p30 仅此项约 1.659×10^9 标量算术操作/秒。NEON SIMD、乘加、分块及流水优化可降低实际周期/访问开销，不能将算术操作数直接与 CPU 周期一一对应，更不证明全软件实时 ISP 在任何实现上数学上不可能。它说明完整软件 ISP 在 64MB 单核平台上具有很大资源风险；硬件流水线的专用计算及有限行缓存更适合局部像素运算（时间降噪等仍需跨帧资源）。

1440p30 理想有效像素负载（不含 stride/对齐、元数据、接口协议、内部工作精度等）：

| 格式 | MiB/帧 | MB/s（十进制） |
| --- | ---: | ---: |
| RAW10 紧凑打包 | 4.3945 | 138.240 |
| RAW10 展开到 16 bit | 7.0313 | 221.184 |
| RGB888 | 10.5469 | 331.776 |
| NV12（8 bit YUV420） | 5.2734 | 165.888 |

三帧 RGB888 约 31.64 MiB，尚不含内核、RKAIQ、统计/ISP/编码缓冲、预览、存储、EIS 等；D7 所查 Mini SD 板级配置 CMA 为 24M，并非全部内存均可作帧缓存。一遍全帧 RGB888 从 DDR 读出再写回的理想数据访问负载约 663.552 MB/s（若确实物化到 DDR，不是实际 DDR 带宽测试）；尽量避免不必要的全帧复制。缩小最终录像尺寸不一定减少源 RAW 的输入负载。

[官方 RKMPI 示例 §6.2](https://wiki.luckfox.com/Luckfox-Pico-Pi/MPI/) 在 Pico Pro（RV1106）用 2304×1296 VI 出图，经 opencv-mobile 标记帧率、H.264 RTSP 推流得到约 23 fps，并提示 Mini/Plus 可能受内存限制；这是特定官方示例，不是本项目 RV1103 测速或硬件 ISP 本身的上限。需测直接 ISP→编码路径与额外软件阶段的差异。

1440p30 紧凑 RAW10 全帧连续存储约 497.7 GB/h（十进制且未计开销），所以初期正常录像采用实时硬件处理/编码，PC 软件 ISP 用选择性 RAW 测试帧和静态样本，而非假设能低成本完整保存所有原始视频。处理后的有损视频不能当作原始 Bayer 数据重新标定全部处理链。

## 4. 软件架构及软硬件职责（逻辑层，接口未定）

```mermaid
flowchart LR
    Sensor[CMOS / 驱动] --> ISP[硬件 ISP 数据平面]
    ISP --> V[合适的录像/预览分支]
    ISP --> Stat[统计/元数据]
    Stat --> Policy[CPU 自主策略与标定参数]
    Policy -->|经匹配的 SDK/后端| ISP
    Policy --> Sensor
    Sample[少量可验证 RAW 样本] --> Ref[PC 软件参考 ISP 与对照实验]
    Ref --> Policy
```

| 职责 | 初期策略 | 渐进自主开发 |
| --- | --- | --- |
| RAW 接收与底层驱动 | 现有 MIPI/CIF 与 Linux 传感器/ISP 驱动 | 按 D7 适配具体 sensor/板卡；仅在有缺项时改驱动 |
| BLC、DPC、LSC、线性化、去马赛克、CCM、Gamma/LUT | 使用硬件 ISP 和匹配 IQ；分项核对有效性 | 自研标定、系数/曲线生成、PC 参考算法；D2 细化必需性、顺序和位宽 |
| AE/AWB | 先跑原厂算法作对照，硬件提供统计及应用参数 | 自研反馈策略和回调，D3 讨论曝光/增益、高原高光、运动、白平衡稳定性 |
| HDR | 按真实 sensor 多曝光模式能力；不强制 | D4 对照单曝光和多曝光、重影/动态范围/资源 |
| 降噪、细节与锐化 | 先使用 ISP、比较合理调校 | 根据噪声、纹理和运动调整强度，D5 验证 |
| 几何与 EIS | 缩放/格式转换优先用硬件；仅使用已验证能力 | D6 比较完整二维校正、时间同步、稳像及 CPU/加速器负荷、与云台边界 |
| 可选 AI / NPU | 初期不引入神经网络增强 | 真正有可测收益且算子、内存、功耗合适时实验 |
| 高层应用与接口 | 自研采集、录像/预览控制、配置和日志；编码等用硬件/SDK | 软件后端可换，报告实际能力与缺项；M7.4 再决定编码、存储、图传与分支 |

抽象分为相机应用、处理策略、平台适配、硬件层；后端可以是 Rockchip RKAIQ、其他经过验证的 SoC，或 PC 参考 ISP。控制平面主要处理逐帧/分区统计及策略，而不是让 CPU 搬运全部图像；例如 AE 可用 $u_{k+1}=u_k (L_{\mathrm{target}}/L_k)^\alpha$ 作线性、未饱和工况下的反馈模型，实际快门/增益分配、约束和延迟由 D3 设计。上述是职责划分，不冻结 API 名称、协议、内存分配或硬件接口，不将 ISP/录像负荷或软件故障传播到飞控实时保护。

## 5. 公开源码/参考项目与复用边界

| 项目 | 研究用途 | 适配、许可证/访问注意事项 |
| --- | --- | --- |
| [Luckfox Pico SDK](https://github.com/LuckfoxTECH/luckfox-pico) / [RKMPI 示例](https://github.com/LuckfoxTECH/luckfox_pico_rkmpi_example) | 现有传感器/ISP 驱动、采集、AIQ 及加速路径 | 固定 SDK、头文件、库和 IQ 版本；内核/各第三方组件许可证不同，AIQ 预编译 release 不等于全部开放源代码 |
| [Infinite-ISP ReferenceModel](https://github.com/10x-Engineers/Infinite-ISP_ReferenceModel) | Python 定点 ISP 参考链，可用于 PC 算法研究、误差/标定比较 | 了解不同算法和内部位宽；不当作可直接替换本 SoC 的实时 ISP |
| [Infinite-ISP AlgorithmDesign](https://github.com/10x-Engineers/Infinite-ISP_AlgorithmDesign)、[TuningTool](https://github.com/10x-Engineers/Infinite-ISP_TuningTool) | PC 参考算法、校准和参数分析 | 按实际版本和本项目 sensor/IQ 校准条件适配 |
| [OpenCV](https://github.com/opencv/opencv) | 去马赛克、色彩、相机标定、二维 remap、离线评估；必要时选择轻量部署 | 全帧处理/复制在 RV1103 上有资源风险；获取处理后 RGB/YUV 不等于控制完整 RAW ISP |
| [libcamera](https://libcamera.org/) | 开放相机栈、pipeline/算法模块架构参考 | Rockchip 已有 rkisp1 后端（如 RK3399）；未核实可直接运行于本 SDK/ISP3.2，不把移植作为初始前提 |
| [Infinite-ISP Hardware](https://github.com/10x-Engineers/Infinite-ISP_Hardware) | 长期自研 ISP/FPGA/ASIC 模型和硬件思路 | 参考 FPGA 平台为 KV260；部分 RTL/验证仓库需申请访问，不能直接移植到 RV1103 固定硬件；初期不为此额外采购 FPGA |

复用前逐项核对实际版本、许可证和发布条件。本项目原创软件/文档遵循 MIT，不重新授权第三方驱动、库、数据手册或 IQ；本次只记录链接、符号和研究结论，不复制第三方 SDK/二进制/IQ 入仓。

## 6. 方案及具体候选价格（人民币）

在同样的 SC3336 B + Pico Mini A 基线（49.49 + 44.44 = ¥93.93）上，以下方案的摄像头和处理板标价相同，软硬件等价性及总成本却不同：

| 实现路线 | 两件参考价 | 优点与代价 |
| --- | ---: | --- |
| 整体使用厂商 ISP/AIQ | ¥93.93 | 初期低开发风险，用来建立质量/性能对照；自主控制有限 |
| 硬件 ISP + 自研控制与标定（推荐） | ¥93.93 | 增量 ISP 板卡成本为零，复用硬件吞吐；仍需编程、标定、资源与实物测试 |
| 自研统计→参数控制层、保留专用硬件 | ¥93.93 | 更高自主性，不需从零做 ASIC；接口、调度/模式和兼容测试工程量很大，作为后期方向 |
| CPU 纯软件 ISP | ¥93.93 | 可低分辨率/低帧率/单帧实验，但完整源模式实时性、内存、电耗与画质等价未证实，不作为飞行录像基线 |
| 硬件实时 ISP + PC 对照参考 ISP | ¥93.93 | 利用已有 PC 做离线实验，选择性保存 RAW；额外存储、采样及开发投入待计 |

主板与模组具体公开参考价来自 [sensor-quotes.csv](../hardware/sensor-quotes.csv)；沿用 D7 商品选项、原始查询日期与限制，D1 核对 Mini、SC3336 B、Pico Pro 及 GC4653/LicheeRV Nano 商品选项。均非采购承诺、成交或保证库存。

| 具体候选 | 处理板 ¥ | 摄像头 ¥ | 两件合计 ¥ | 性价比及状态 |
| --- | ---: | ---: | ---: | --- |
| Luckfox Pico Mini A（RV1103，64MB，无 Flash/无排针）+ SC3336 B（SKU 25553） | 44.44 | 49.49 | 93.93 | 官方配套基线；microSD 另购，ISP/成像/双流需验证 |
| Luckfox Pico（RV1103，无排针）+ SC3336 B | 54.54 | 49.49 | 104.03 | 原有替代板候选 |
| Mini A + Just-GC4653-Camera（斑梨/Sipeed 0903001 对应选项） | 44.44 | 67.00 | 111.44 | 比基线增 ¥17.51（未计适配）；GC4653 输入采样/裁切余量更大，FPC/供电/匹配 IQ/实际模式未确认 |
| Mini A + SC4336（非 SC4336P/H） | 44.44 | 待询价 | 待定 | 现有驱动/IQ，参考 1440p25 与芯片标称 30fps 不同；未找到可靠具体模组单件报价 |
| LicheeRV-Nano-Basic（SG2002，256MB，0903001 对应选项）+ Just-GC4653-Camera | 182.00 | 67.00 | 249.00 | 同系列商品选项、RAM 更充裕，需另行验证原生 SDK/ISP、驱动、录像和额外配件，不认为同芯片所有软件栈通用 |
| Luckfox Pico Pro（RV1106，128MB，无排针参考）+ MIS5001 A（SKU 30590） | 199.98 | 66.66 | 266.64 | 5 MP@30 fps ISP 与较大内存；仍为 1.2 GHz Cortex-A7 标称（不代表通用 CPU ISP 显著加速）；厂家配套参考，非最低市场价 |
| 同 Pico Pro + MIS5001 B（SKU 30591） | 199.98 | 79.79 | 279.77 | 另一原配镜头配置，沿用 D7 比较 |

主板规格/价格：[Pico Mini](https://www.luckfox.cn/linux-development-board/Luckfox-Pico-Mini)、[Pico](https://www.luckfox.cn/Luckfox-Pico?ci=100)、[Pico Pro/Max](https://www.luckfox.cn/linux-development-board/Luckfox-Pico-Pro-Max)、[LicheeRV Nano 规格](https://wiki.sipeed.com/hardware/zh/lichee/RV_Nano/1_intro.html)。GC4653 ¥67 与 Basic ¥182 为 [具体摄像头选项](https://spotpear.cn/shop/Sipeed-LicheeRV-Nano-SG2002-256MB-WiFi6-ETH/Just-GC4653-Camera.html)、[具体主板选项](https://spotpear.cn/index.php/shop/Sipeed-LicheeRV-Nano-SG2002-256MB-WiFi6-ETH/LicheeRV-Nano-Basic.html)，非同商品的最小价混用。

额外低价线索（D1 新查，**所查商家均标为停产，不作为当前可购价或可用组合**）：

| 处理板候选线索 | RAM | 页面单板价 | 查询记录 |
| --- | ---: | ---: | --- |
| Milk-V Duo 256M（SG2002，SKU 0808010，选项 Milk-V-Duo-256M） | 256MB | ¥84.90 | [斑梨商品页](https://spotpear.cn/shop/Milk-V-Duo-256MB/Milk-V-Duo-256M.html)，停产；[厂商 Duo256M](https://milkv.io/zh/docs/duo/getting-started/duo256m) |
| Milk-V Duo S 512M Basic（SG2000，SKU 0808011，选项 Milk-V-Duo-S-512M-Basic） | 512MB | ¥84.90 | [斑梨商品页](https://spotpear.cn/shop/Milk-V-Duo-S-512MB-SG2000/Milk-V-Duo-S-512M-Basic.html)，停产；[厂商 Duo S](https://milkv.io/duo-s) |

若有可购同类板且精确匹配的传感器/接口、软件、成本及资源通过验证，再比较替代 RV1103 的价值。此处不凭相同 SG2002 芯片确定可接 Sipeed GC4653，不把停产标价与摄像头相加冒充可采购组合。上述两条仅追加至独立参考报价表，未列入 BOM。

所有组合仅含两件标价；额外 microSD、适配板/排线、镜头/滤镜、供电、网络、运税、装配及开发测试、质量、功耗不计于该数。先实测直接路径是否满足目标再升级；缺 RAM 不必增加不必要的 CPU 全帧负荷，反之若发现硬件不支持必需功能，应比较其他低成本主机的完整经验证配置，不仅比较宣传算力。

## 7. 验证门槛与接续议题

1. 固定实物/SDK/firmware/IQ 版本和实际 sensor 模式，记录 media graph、RAW/Bayer/帧间隔、ISP 输出格式/路径、CPU 运行频率、启用模块/参数、错误及丢帧。先建立 SC3336 + RV1103 厂商默认处理对照，后比较 4 MP 参考模式和适配成本。
2. 比较直接 ISP 输出→硬件编码的基线与额外格式转换、全帧拷贝、软件处理/分支的增量；记录实际帧率、延迟/时间戳、CPU、MemAvailable、CMA、缓冲分配失败、温度、功耗与长时间稳定性。30 fps 帧间隔约 33.3 ms，流水线吞吐和总延迟分开判断。M7.4 再细化编码/存储/双流。
3. 使用匹配 IQ 和可复验的暗场、均匀场、灰阶/色卡/细节场景及高原高反差、低温等代表工况，保存少量有完整元数据的 RAW 对照与处理后输出，先研究单项控制和标定。通过回调注册、启用/禁用、异常与回退测试后逐步替换原厂 AE/AWB；资源和画质在目标工况的收益/退化均记录。不要把 SDK 默认存在或注册返回成功视为等价画质。
4. 几何、EIS、HDR、10-bit 输出/编码等能力与质量取舍仍需后续独立研究和验证。飞行前先台架与故障隔离评估，摄像资源故障不得影响基本飞控保护。

**已确认的是 D1 的阶段性混合架构及渐进开发原则，不是具体型号、接口、算法实现或性能。** 2026-12-29 改按 [P01 摄像台架](../../../../prototypes/p01-camera/README.md) 先搭建并运行厂商基线，M7.3 D2 原始数据与基本处理链（黑电平、坏点、线性化、Bayer 去马赛克、镜头阴影、色彩矩阵、色调/传递函数、输出位深及格式）与 D3–D7 保留于 [摄影技术议题](../requirements.md#讨论编号与后续路线)，待实验问题触发，允许反向修改 D1、M7.2 候选。不在无实测的情况下冻结算法或接口；目前没有下单、编译/运行实际板、飞行或最终选型。
