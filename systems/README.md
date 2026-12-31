# 系统与模块

以 [总体架构](../docs/architecture.md) 的 S/M 编号组织**该系统或模块自己的**需求、研究、物料候选、局部验收和实际开发代码。只为开始开展的对象建立目录。

| 系统 | 模块 | 当前工作入口 |
|---|---|---|
| S1 飞行平台 | M1 机械结构、M2 动力 | 尚未建立局部研发目录 |
| S2 电源 | M3 储能与充电、M4 电源管理 | 尚未建立局部研发目录 |
| S3 飞行控制 | M5 飞控、M6 导航 | [S3](s3-flight-control/README.md) / [M5](s3-flight-control/m5-flight-control/README.md) 部分开展，P02 软件仿真准备；M6 尚未开展实物研发 |
| S4 摄影载荷 | M7 摄像、M8 云台 | [S4 摄影载荷](s4-photography/README.md)，M7 已部分定义，M8 尚未开展 |
| S5 通信与地面控制 | M9 遥控与遥测、M10 视频传输 | 尚未建立局部研发目录 |

## 约定

- 目录使用固定 S/M 编号及简短功能名，如 `s4-photography/m7-camera/`。模块有实际内容时才添加 `requirements.md`、`acceptance.json`、`research/`、`hardware/`、`simulation/` 或实现代码，不要求一次创建全部。
- 项目级共同要求与系统集成关系见 [docs/](../docs/README.md)；局部配置要求接入 [验收基线](../config/README.md)。
- 一个原型可以跨多个系统，因此实施任务及采购表保留于 [prototypes/](../prototypes/README.md)，实际审查及实验记录在 [data/](../data/README.md)，从模块入口直接关联，不复制同一套记录。
