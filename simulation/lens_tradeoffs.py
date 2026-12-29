#!/usr/bin/env python3
"""M7.2 D5 ideal rectilinear lens geometry and crop budget.

The camera is centered, scenes are distant, and only an equivalent centered
linear crop is modeled. Physical lens distortion, sampling/MTF, vignetting,
parallax, frame readout and real EIS/ISP behavior require separate measurement.
The default height is an illustrative geometry variable, not flight advice.
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path


def hfov_deg(sensor_width_mm: float, focal_mm: float) -> float:
    """Ideal rectilinear horizontal FOV at the given physical active width."""
    if sensor_width_mm <= 0 or focal_mm <= 0:
        raise ValueError("Width and focal length must be positive.")
    return math.degrees(2 * math.atan(sensor_width_mm / (2 * focal_mm)))


def focal_mm(sensor_width_mm: float, angle_deg: float) -> float:
    if sensor_width_mm <= 0 or not 0 < angle_deg < 180:
        raise ValueError("Width must be positive and rectilinear FOV in (0, 180).")
    return sensor_width_mm / (2 * math.tan(math.radians(angle_deg) / 2))


def cropped_dimensions(sensor_w: int, sensor_h: int,
                       target_w: int, target_h: int) -> tuple[float, float]:
    aspect = target_w / target_h
    return min(sensor_w, sensor_h * aspect), min(sensor_h, sensor_w / aspect)


def delivered_fov_deg(pre_crop_fov: float, linear_crop: float) -> float:
    if not 0 < pre_crop_fov < 180 or linear_crop < 1:
        raise ValueError("FOV must be in (0, 180) and crop >= 1.")
    return math.degrees(2 * math.atan(
        math.tan(math.radians(pre_crop_fov) / 2) / linear_crop))


def required_precrop_fov_deg(final_fov: float, linear_crop: float) -> float:
    if not 0 < final_fov < 180 or linear_crop < 1:
        raise ValueError("FOV must be in (0, 180) and crop >= 1.")
    return math.degrees(2 * math.atan(
        math.tan(math.radians(final_fov) / 2) * linear_crop))


def ground_width_m(ground_height_m: float, horizontal_fov_deg: float) -> float:
    if ground_height_m <= 0 or not 0 < horizontal_fov_deg < 180:
        raise ValueError("Height must be positive and FOV in (0, 180).")
    return 2 * ground_height_m * math.tan(math.radians(horizontal_fov_deg) / 2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--ground-height-m", type=float, default=100)
    parser.add_argument("--final-fov-min", type=float, default=75)
    parser.add_argument("--final-fov-max", type=float, default=80)
    parser.add_argument("--crop-min", type=float, default=1.10)
    parser.add_argument("--crop-max", type=float, default=1.20)
    parser.add_argument("--cal-crop", type=float, default=1.05)
    parser.add_argument("--eis-crop", type=float, default=1.10)
    args = parser.parse_args()
    if min(args.width, args.height, args.ground_height_m) <= 0:
        parser.error("Output dimensions and illustrative ground height must be positive.")
    if not 0 < args.final_fov_min <= args.final_fov_max < 180:
        parser.error("Final FOV range must be within (0, 180).")
    if not 1 <= args.crop_min <= args.crop_max or min(args.cal_crop, args.eis_crop) < 1:
        parser.error("Equivalent linear crop factors must be >= 1.")

    path = Path(__file__).resolve().parents[1] / "hardware/sensor-candidates.csv"
    with path.open(encoding="utf-8", newline="") as f:
        sensors = {row["sensor"]: row for row in csv.DictReader(f)}

    def source_dims(sensor: str) -> tuple[float, float, float]:
        row = sensors[sensor]
        w, h = cropped_dimensions(int(row["width_px"]), int(row["height_px"]),
                                  args.width, args.height)
        return w, h, w * float(row["pitch_um"]) / 1000

    print(f"Output baseline {args.width}x{args.height}; ideal rectilinear model.")
    print(f"{'Focal mm':>10} {'SC3336 H-FOV':>15} {'GC4653 H-FOV':>15}")
    for lens in (2.5, 2.8, 3.0, 3.6, 4.0, 6.0):
        sc = hfov_deg(source_dims("SC3336")[2], lens)
        gc = hfov_deg(source_dims("GC4653")[2], lens)
        print(f"{lens:10.2f} {sc:15.2f} {gc:15.2f}")

    fov_low = required_precrop_fov_deg(args.final_fov_min, args.crop_min)
    fov_high = required_precrop_fov_deg(args.final_fov_max, args.crop_max)
    print(f"Model precrop H-FOV: {fov_low:.2f}–{fov_high:.2f}°")
    for sensor in ("SC3336", "GC4653"):
        physical_w = source_dims(sensor)[2]
        print(f"{sensor}: theoretical focal {focal_mm(physical_w, fov_high):.3f}"
              f"–{focal_mm(physical_w, fov_low):.3f} mm")

    print(f"Illustrative nadir flat ground, H={args.ground_height_m:g} m (not flight advice):")
    print(f"{'H-FOV(deg)':>12} {'Width(m)':>12} {'GSD(cm/px)':>12}")
    for fov in (60, 70, 75, 80, 85, 90, 100):
        width = ground_width_m(args.ground_height_m, fov)
        print(f"{fov:12d} {width:12.2f} {100*width/args.width:12.2f}")

    used = args.cal_crop * args.eis_crop
    print(f"Equivalent calibration/EIS crop: {used:.3f}×.")
    print(f"{'Sensor':<12} {'z_max':>7} {'zoom left':>11}")
    for sensor in ("SC3336", "GC4653", "IMX415"):
        w, h, _ = source_dims(sensor)
        zmax = min(w / args.width, h / args.height)
        left = zmax / used
        note = " (insufficient pixel margin)" if left < 1 else ""
        print(f"{sensor:<12} {zmax:7.2f} {left:11.3f}{note}")
    print("Pixel counts and centered crop only; non-linear warp/local detail are not modeled.")
    print("All values are geometric predictions, not measured optical or ISP performance.")


if __name__ == "__main__":
    main()
