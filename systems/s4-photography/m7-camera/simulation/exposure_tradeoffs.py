#!/usr/bin/env python3
"""M7.2 D6 ideal light collection, focus, exposure/ND and motion comparisons.

Source modes and original apertures come from the candidate CSVs; GC4653
apertures are explicitly hypothetical, not verified supplier choices. Lens
transmission, QE, optical quality, sensor integration limits and actual gain
calibration are not modeled. The example ND strengths are not purchase specs.
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

from camera_tradeoffs import motion_pixels, projected_area


def exposure_s(aperture: float, ev100: float, iso: float = 100.0) -> float:
    """Reference meter exposure at the stated equivalent ISO, without ND."""
    if min(aperture, iso) <= 0:
        raise ValueError("Aperture and ISO must be positive.")
    return aperture**2 * 2**(-ev100) * 100 / iso


def nearest_nd_factor(unfiltered_s: float, desired_s: float) -> int:
    """Nearest logarithmic power of two, not a guaranteed exposure setting."""
    if min(unfiltered_s, desired_s) <= 0:
        raise ValueError("Exposure times must be positive.")
    return 2 ** max(0, math.floor(math.log2(desired_s / unfiltered_s) + 0.5))


def hyperfocal_mm(focal_mm: float, aperture: float, circle_um: float) -> float:
    """Thin-lens illustrative hyperfocal distance, with c specified in um."""
    if min(focal_mm, aperture, circle_um) <= 0:
        raise ValueError("Focal length, aperture and circle must be positive.")
    return focal_mm**2 / (aperture * circle_um / 1000) + focal_mm


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--hfov", type=float, default=80)
    parser.add_argument("--aperture", type=float, default=2.0,
                        help="Illustrative aperture for the EV/ND and focus model.")
    parser.add_argument("--iso", type=float, default=100,
                        help="Illustrative equivalent ISO, not a measured camera setting.")
    parser.add_argument("--ev-min", type=int, default=12)
    parser.add_argument("--ev-max", type=int, default=16)
    parser.add_argument("--focal-mm", type=float, default=3.0)
    parser.add_argument("--circle-um", type=float, default=2.5)
    args = parser.parse_args()
    positive = (args.width, args.height, args.aperture, args.iso,
                args.focal_mm, args.circle_um)
    if not all(math.isfinite(v) and v > 0 for v in positive):
        parser.error("Dimensions, aperture, ISO, focal length and circle must be positive and finite.")
    if not 0 < args.hfov < 180 or not -20 <= args.ev_min <= args.ev_max <= 40:
        parser.error("HFOV must be within (0, 180); EV range must be within [-20, 40].")

    root = Path(__file__).resolve().parents[1]
    with (root / "hardware/sensor-candidates.csv").open(encoding="utf-8", newline="") as f:
        sensors = {row["sensor"]: row for row in csv.DictReader(f)}
    with (root / "hardware/optics-candidates.csv").open(encoding="utf-8", newline="") as f:
        optics = {row["candidate_id"]: row for row in csv.DictReader(f)}

    def aperture_for(candidate_id: str) -> float:
        return float(optics[candidate_id]["aperture_f"])

    def scales(sensor: str, aperture: float) -> tuple[float, float, float]:
        row = sensors[sensor]
        p = float(row["pitch_um"])
        a = projected_area(int(row["width_px"]), int(row["height_px"]), p,
                           args.width, args.height)
        return a, p**2 / aperture**2, a / aperture**2

    baseline_n = aperture_for("OP-001")
    base_area, base_pix, base_total = scales("SC3336", baseline_n)
    cases = [
        ("SC3336 B", "SC3336", baseline_n),
        ("MIS5001 A", "MIS5001", aperture_for("OP-004")),
        ("MIS5001 B", "MIS5001", aperture_for("OP-005")),
        ("GC4653 (assumed F1.8)", "GC4653", 1.8),
        ("GC4653 (assumed F2.0)", "GC4653", 2.0),
    ]
    print(f"Ideal photon ratios; output aspect {args.width}:{args.height}, full effective crop.")
    print(f"{'Candidate':<24} {'F/no':>6} {'area mm²':>10} {'pixel/base':>12} {'total/base':>12} {'SNR*':>8}")
    for name, sensor, aperture in cases:
        area, pix, total = scales(sensor, aperture)
        print(f"{name:<24} {aperture:6.2f} {area:10.3f} {pix/base_pix:12.3f} "
              f"{total/base_total:12.3f} {math.sqrt(total/base_total):8.3f}")
    gc_area = scales("GC4653", baseline_n)[0]
    print(f"GC4653 aperture matching ideal SC3336 total light: F{baseline_n*math.sqrt(gc_area/base_area):.3f}")
    print("* Ideal photon-shot-noise-limited aggregated ratio only, not measured image SNR.")

    H = hyperfocal_mm(args.focal_mm, args.aperture, args.circle_um)
    print(f"Illustrative hyperfocal f={args.focal_mm:g} mm, F{args.aperture:g}, "
          f"c={args.circle_um:g} um: H={H/1000:.3f} m, near limit ~{H/2000:.3f} m.")

    print(f"Reference meter model, F{args.aperture:g}, equivalent ISO {args.iso:g}.")
    print(f"{'EV100':>5} {'t0 (s)':>12} {'~1/250s':>10} {'~1/125s':>10} {'~1/60s':>10}")
    for ev in range(args.ev_min, args.ev_max + 1):
        t = exposure_s(args.aperture, ev, args.iso)
        factors = [nearest_nd_factor(t, 1 / denom) for denom in (250, 125, 60)]
        labels = ["none" if k == 1 else f"ND{k}" for k in factors]
        print(f"{ev:5d} {t:12.7f} " + " ".join(f"{name:>10}" for name in labels))
    print("Rounded logarithmically; actual camera sensitivity/AE, exposure limits, and motion quality need measurement.")

    print(f"Illustrative exposure smear (px), W={args.width}, HFOV={args.hfov:g} deg, pure rotation.")
    print(f"{'Rotation deg/s':>14} {'1/60s':>8} {'1/125s':>8} {'1/250s':>8} {'1/500s':>8}")
    for rate in (3, 10, 30):
        blurs = [motion_pixels(args.width, args.hfov, rate, 0, 1000 / denom)[1]
                 for denom in (60, 125, 250, 500)]
        print(f"{rate:14g} " + " ".join(f"{v:8.2f}" for v in blurs))
    print("Not an exposure specification, gimbal measurement, or flight-performance claim.")


if __name__ == "__main__":
    main()
