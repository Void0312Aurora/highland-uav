"""Pure E04 evidence predicates used by offline replay and regression tests."""
import math


def lag(start, end):
    if start is None or end is None:
        return None
    if end < start:
        raise ValueError('E04 independent boot-time event ordering is inconsistent')
    return round(end-start, 6)


def validate_clock(events):
    timed = [float(r['boot_ms'])/1000 for r in events if r['boot_ms'] != '']
    if any(not math.isfinite(v) or v < 0 for v in timed) or timed != sorted(timed):
        raise ValueError('E04 invalid or decreasing independent clock')
    for r in events:
        if r['event'].startswith('T_'):
            age = float(r['clock_age_ms'])
            if not (0 <= age <= 1000):
                raise ValueError(f'E04 stale event-time sample: {r["event"]}')


def classify(case, completed, confirmed, detector, auto_reason, manual, terminal, *, batt_land=False):
    if case in ('N00','R00','R01','R02','R03'):
        return 'nominal_pass' if completed and terminal else 'run_failed'
    if not confirmed:
        return 'input_unconfirmed'
    if not completed or not terminal:
        return 'run_failed'
    if not detector:
        return 'protection_unobserved'
    if case == 'F03':
        if batt_land:
            return ('automatic_protection' if auto_reason == 4 and not manual
                    else 'automatic_protection_unverified')
        # Alert-only baseline. In particular, stopped via manual LAND is not automatic protection.
        return 'alert_only' if manual and auto_reason is None else 'unexpected_action'
    if case == 'F01' and auto_reason == 3 and not manual:
        return 'automatic_protection'
    if case == 'F02' and auto_reason in (6,50) and not manual:
        return 'automatic_protection'
    return 'automatic_protection_unverified'
