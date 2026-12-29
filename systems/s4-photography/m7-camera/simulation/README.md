# M7 摄像物理模型

[返回 M7 模块](../README.md)

## 复算脚本

- [camera_tradeoffs.py](camera_tradeoffs.py)：传感器视频有效感光面积、理论裁切、像素负荷、曝光及卷帘运动误差。
- [lens_tradeoffs.py](lens_tradeoffs.py)：理想直线投影的焦距与水平视场角、反推焦距、示意地面覆盖与 GSD、等效几何校正/EIS 的像素裁切预算。
- [exposure_tradeoffs.py](exposure_tradeoffs.py)：联合像素/感光面积与光圈的理想集光比、示意超焦距、标准 EV 模型的快门/ND 倍率及纯转动曝光模糊。支持调整光圈、参考 ISO、EV 范围及输出视场；全部为理论估算，非实测最低曝光或滤镜购买建议。

在仓库根目录运行 `python systems/s4-photography/m7-camera/simulation/lens_tradeoffs.py`（可用 `--help` 调整假设）。使用已记录传感器规格；计算不是实测，不代表实际镜头标称视场、像质或可安全飞行的高度。

D6 复算：`python systems/s4-photography/m7-camera/simulation/exposure_tradeoffs.py`；例如 `python systems/s4-photography/m7-camera/simulation/exposure_tradeoffs.py --aperture 2.4 --iso 100 --ev-min 13 --ev-max 16`。使用已记录传感器和原配镜头规格；GC4653 光圈为显式假设，输出 ND 档位只为标准曝光模型的最近近似。具体曝光控制须由实际模组测量。
