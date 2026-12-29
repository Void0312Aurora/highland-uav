#!/usr/bin/env python3
"""M7.2 D1-D4 illustrative geometry/throughput, not measured sensor performance.

Uses documented source-mode pixel arrays; full-array fps and downsampling support
must be verified independently for an actual module/host combination.
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path


def projected_area(width: int, height: int, pitch_um: float,
                   target_width: int, target_height: int) -> float:
    aspect = target_width / target_height
    crop_w = min(width, height * aspect)
    crop_h = min(height, width / aspect)
    return crop_w * crop_h * pitch_um**2 / 1e6


def crop_limit(width: int, height: int, target_width: int,
               target_height: int) -> float:
    return min(width / target_width, height / target_height)


def motion_pixels(width: int, hfov_deg: float, angular_deg_s: float,
                  scan_ms: float, exposure_ms: float) -> tuple[float, float]:
    focal_px = width / (2 * math.tan(math.radians(hfov_deg) / 2))
    angular_rate = math.radians(angular_deg_s)
    return (focal_px * angular_rate * scan_ms / 1000,
            focal_px * angular_rate * exposure_ms / 1000)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--fps", type=float, default=30)
    parser.add_argument("--bits", type=int, default=10)
    parser.add_argument("--hfov", type=float, default=80)
    parser.add_argument("--angular-rate", type=float, default=30)
    parser.add_argument("--scan-ms", type=float, default=20)
    parser.add_argument("--exposure-ms", type=float, default=4)
    args = parser.parse_args()
    if min(args.width, args.height, args.fps, args.bits) <= 0:
        parser.error("Dimensions, frame rate and bit depth must be positive.")
    if not 0 < args.hfov < 180 or min(args.scan_ms, args.exposure_ms) < 0:
        parser.error("Field of view must lie in (0,180); time must be non-negative.")
    path = Path(__file__).resolve().parents[1] / "hardware/sensor-candidates.csv"
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    print(f"Illustrative {args.width}x{args.height} output, RAW{args.bits} at {args.fps:g} fps")
    print(f"{'Sensor':<12} {'area mm²':>10} {'crop x':>9} {'RAW Mbps*':>12} {'DR EV**':>10}")
    for row in rows:
        width, height = int(row["width_px"]), int(row["height_px"])
        pitch = float(row["pitch_um"])
        area = projected_area(width, height, pitch, args.width, args.height)
        zoom = crop_limit(width, height, args.width, args.height)
        rate = width * height * args.fps * args.bits / 1e6
        dr_ev = f"{float(row['dr_db']) / (20*math.log10(2)):.2f}" if row["dr_db"] else "-"
        print(f"{row['sensor']:<12} {area:10.2f} {zoom:9.2f} {rate:12.2f} {dr_ev:>10}")
    print("* Hypothetical active-pixel payload; no overhead, no claim of hardware mode support.")
    print("** Datasheet DR conversion only; measurement conditions may differ.")
    shift, blur = motion_pixels(args.width, args.hfov, args.angular_rate,
                                args.scan_ms, args.exposure_ms)
    print(f"Approx. rolling skew: {shift:.2f} px; exposure smear: {blur:.2f} px")
    print("Small-angle, near image center, pure rotational motion; not a measured value.")


if __name__ == "__main__":
    main()
