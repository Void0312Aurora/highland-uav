#!/usr/bin/env python3
"""Analyze DataFlash and MAVLink logs for the P02 V0.3 E02 nominal criteria."""
import argparse
from bisect import bisect_left
import csv
import json
import math
from pathlib import Path
from statistics import mean, median, pstdev

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pymavlink import mavutil
from pymavlink.DFReader import DFReader_binary


# Their timestamps have the same ArduPilot boot-time origin, not wall time.
CHANNELS = {
    'POS': ('RelHomeAlt',),
    'SIM': ('Alt', 'Roll', 'Pitch', 'Yaw'),
    'CTUN': ('DAlt', 'Alt'),
    'ANG': ('DesRoll', 'Roll', 'DesPitch', 'Pitch', 'DesYaw', 'Yaw'),
}


def load_data(run):
    logs = sorted((run / 'logs').glob('*.BIN'))
    if len(logs) != 1 or not logs[0].stat().st_size:
        raise ValueError(f'{run}: expected one nonempty BIN: {logs}')
    parser = DFReader_binary(str(logs[0]), zero_time_base=True)
    data = {stream: [] for stream in CHANNELS}
    while msg := parser.recv_match(type=list(CHANNELS)):
        k = msg.get_type()
        data[k].append((msg.TimeUS / 1e6, *[getattr(msg, field) for field in CHANNELS[k]]))
    if not all(data.values()):
        raise ValueError(f'{run}: missing expected streams: { {k:len(v) for k,v in data.items()} }')
    return data


def load_event_times(run):
    selected = {'takeoff', 'hover_start', 'hover_end', 'land', 'disarmed'}
    with (run / 'events.csv').open(newline='') as f:
        result = {r['event']: int(r['last_position_boot_ms']) / 1000
                  for r in csv.DictReader(f) if r['event'] in selected}
    if result.keys() != selected:
        raise ValueError(f'{run}: missing events {selected-result.keys()}')
    if sorted(result.values()) != [result[k] for k in ('takeoff','hover_start','hover_end','land','disarmed')]:
        raise ValueError(f'{run}: inconsistent event times')
    return result


def hover_stats(values, target):
    data = [v for v in values if math.isfinite(v)]
    if not data:
        raise ValueError('no finite hover data')
    return {'samples': len(data), 'mean': mean(data), 'sd': pstdev(data),
            'min': min(data), 'max': max(data), 'bias': mean(data)-target,
            'rmse': math.sqrt(mean((x-target)**2 for x in data)),
            'max_abs_error': max(abs(x-target) for x in data)}


def tlog_evidence(run):
    p = run / 'telemetry.tlog'
    link = mavutil.mavlink_connection(str(p), robust_parsing=True)
    version = None
    frames = errors = 0
    arm_to_disarm = []
    landing_states = []
    modes = []
    params = {}
    times = []
    try:
        last_link_message_types = {'GLOBAL_POSITION_INT', 'HEARTBEAT', 'COMMAND_ACK', 'PARAM_VALUE',
                                   'AUTOPILOT_VERSION', 'EXTENDED_SYS_STATE', 'SYS_STATUS', 'BAD_DATA'}
        while msg := link.recv_match(type=list(last_link_message_types)):
            kind = msg.get_type()
            if kind == 'BAD_DATA':
                errors += 1
                continue
            if (msg.get_srcSystem(), msg.get_srcComponent()) != (1, 1):
                continue
            frames += 1
            if kind == 'HEARTBEAT':
                armed = bool(msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
                if not arm_to_disarm or arm_to_disarm[-1] != armed:
                    arm_to_disarm.append(armed)
                if not modes or modes[-1] != msg.custom_mode:
                    modes.append(msg.custom_mode)
            elif kind == 'EXTENDED_SYS_STATE':
                if not landing_states or landing_states[-1] != msg.landed_state:
                    landing_states.append(msg.landed_state)
            elif kind == 'PARAM_VALUE':
                params[str(msg.param_id).rstrip('\0')] = msg.param_value
            elif kind == 'GLOBAL_POSITION_INT':
                times.append((msg.time_boot_ms/1000, msg.relative_alt/1000))
            elif kind == 'AUTOPILOT_VERSION':
                version = msg.flight_sw_version
    finally:
        link.close()
    return ({'bytes': p.stat().st_size, 'selected_frame_count': frames, 'bad_data_frames': errors,
             'arming_transitions': arm_to_disarm, 'landed_transitions': landing_states, 'heartbeat_mode_transitions':modes,
             'parameter_count':len(params), 'packed_flight_sw_version': version}, times)


def verify_nominal(e, series, tlog, telem):
    lo, hi = e['hover_start'], e['hover_end']
    def window(rows):
        return [row for row in rows if lo <= row[0] <= hi]
    def max_gap(rows):
        if len(rows) < 2:
            return None
        ts = [r[0] for r in rows]
        if not all(b > a for a,b in zip(ts, ts[1:])):
            return None
        return max(ts[0]-lo, hi-ts[-1], *(b-a for a,b in zip(ts,ts[1:])))
    estimated = window(series['POS'])
    gpi = window(telem)
    gaps = {k:max_gap(window(v)) for k,v in series.items()}
    gaps['GLOBAL_POSITION_INT'] = max_gap(gpi)
    checks = {
        'enter_within_60_boot_s': 0 <= lo-e['takeoff'] <= 60,
        'hover_at_least_30_boot_s': hi-lo >= 30,
        'estimated_altitude_between_9_and_11_m': all(view and all(math.isfinite(v[1]) and 9 <= v[1] <= 11 for v in view) for view in (estimated,gpi)),
        'required_stream_intervals_at_most_1_s': all(gap is not None and 0 < gap <= 1 for gap in gaps.values()),
        'selected_dataflash_fields_finite': all(all(math.isfinite(x) for x in r) for rows in series.values() for r in window(rows)),
        'land_and_auto_disarm_within_60_boot_s': 0 <= e['disarmed']-e['land'] <= 60 and tlog['arming_transitions'] == [False,True,False]
            and 4 in tlog['heartbeat_mode_transitions'] and 9 in tlog['heartbeat_mode_transitions']
            and 2 in tlog['landed_transitions'] and tlog['landed_transitions'][-1:]==[1],
        'readable_telemetry': tlog['bad_data_frames']==0 and tlog['selected_frame_count'] > 0,
    }
    return {'checks':checks, 'maximum_window_gap_s':gaps,'pass':all(checks.values())}


def analyze(run, fig_dir, target):
    d = load_data(run)
    e = load_event_times(run)
    link_report, telem = tlog_evidence(run)
    t0 = e['takeoff']
    h0, h1 = e['hover_start'], e['hover_end']
    ground = [v[1] for v in d['SIM'] if t0-1.5 <= v[0] <= t0-0.2]
    if len(ground) < 5:
        raise ValueError(f'{run}: no pre-takeoff SIM altitude datum')
    datum = median(ground)
    true = [(v[0],v[1]-datum,*v[2:]) for v in d['SIM']]
    boot_est = d['POS']
    last_landing = [v[1]-datum for v in d['SIM'] if e['disarmed']-1.5 <= v[0] <= e['disarmed']]
    summary = {
        'run': run.name,
        'tlog': link_report,
        'nominal': verify_nominal(e, d, link_report, telem),
        'commanded_height_m': target,
        'phase_boot_s_from_last_gpi': e,
        'measurement_counts': {k:len(rows) for k,rows in d.items()},
        'sim_ground_alt_m_asl': datum,
        'hover_s_from_boot_markers': h1-h0,
        'ctun_target_alt_origin_relative_hover_m': hover_stats([v[1] for v in d['CTUN'] if h0 <= v[0] <= h1], target),
        'ctun_est_minus_controller_target_hover_m': hover_stats([v[2]-v[1] for v in d['CTUN'] if h0 <= v[0] <= h1], 0),
        'hover_attitude_tracking_error_deg': {
            name: hover_stats([((v[i+1]-v[i]+180) % 360)-180 for v in d['ANG'] if h0 <= v[0] <= h1], 0)
            for name,i in (('roll',1), ('pitch',3), ('yaw',5))},
        'est_pos_relhome_hover_m': hover_stats([v[1] for v in boot_est if h0 <= v[0] <= h1], target),
        'truth_sim_relground_hover_m': hover_stats([v[1] for v in true if h0 <= v[0] <= h1], target),
        'est_hover_roll_peak_abs_deg': max(abs(v[2]) for v in d['ANG'] if h0 <= v[0] <= h1),
        'est_hover_pitch_peak_abs_deg': max(abs(v[4]) for v in d['ANG'] if h0 <= v[0] <= h1),
        'truth_hover_roll_peak_abs_deg': max(abs(v[2]) for v in true if h0 <= v[0] <= h1),
        'truth_hover_pitch_peak_abs_deg': max(abs(v[3]) for v in true if h0 <= v[0] <= h1),
        'takeoff_to_first_est_ge_95pct_s_approx': next(v[0]-t0 for v in boot_est if v[0] >= t0 and v[1] >= .95*target),
        'takeoff_to_first_truth_ge_95pct_s_approx': next(v[0]-t0 for v in true if v[0] >= t0 and v[1] >= .95*target),
        'land_command_to_disarm_s_approx': e['disarmed']-e['land'],
        'last_truth_near_disarm_relground_m': last_landing[-1] if last_landing else None,
    }
    b = []
    truth_map_times = [r[0] for r in true]
    for t, est in boot_est:
        if not h0 <= t <= h1:
            continue
        idx = bisect_left(truth_map_times, t)
        if 0 < idx < len(true):
            tl, vl = true[idx-1][:2]
            th, vh = true[idx][:2]
            if 0 < th-tl <= 0.25:
                b.append(est - (vl+(vh-vl)*(t-tl)/(th-tl)))
    summary['hover_est_minus_interpolated_truth_m'] = hover_stats(b, 0)

    fig, axes = plt.subplots(3, 1, figsize=(10.5, 8.3), sharex=True, layout='constrained')
    for v, rows, n, label, col, ls in (
            (axes[0], d['CTUN'], 1, 'Controller target: CTUN.DAlt (origin-relative)', '#874628', '--'),
            (axes[0], boot_est, 1, 'Estimated altitude: POS.RelHomeAlt', '#2855a4', '-'),
            (axes[0], true, 1, 'Truth: SIM.Alt minus ground datum', '#068876', ':'),
            (axes[1], d['ANG'], 1, 'Desired roll', '#874628', '--'),
            (axes[1], d['ANG'], 2, 'Estimated roll', '#2855a4', '-'),
            (axes[1], true, 2, 'Truth roll', '#068876', ':'),
            (axes[2], d['ANG'], 3, 'Desired pitch', '#874628', '--'),
            (axes[2], d['ANG'], 4, 'Estimated pitch', '#2855a4', '-'),
            (axes[2], true, 3, 'Truth pitch', '#068876', ':')):
        v.plot([r[0]-t0 for r in rows], [r[n] for r in rows], color=col, ls=ls, label=label, lw=1.25)
    axes[0].hlines(target, 0, e['land']-t0, color='#443f4a', lw=.9, ls='-.', label='Commanded altitude')
    axes[0].set_title(f'{run.name} | Stock ArduCopter SITL quad (+), P02-E02 nominal')
    for ax, yl in zip(axes, ('Altitude (m)', 'Roll (deg)', 'Pitch (deg)')):
        ax.set_ylabel(yl)
        ax.axvspan(h0-t0, h1-t0, color='#8f9db8', alpha=.13, lw=0)
        ax.axvline(e['land']-t0, color='#626b79', alpha=.75, lw=.8)
        ax.grid(alpha=.2)
        ax.legend(loc='upper right', fontsize=8, ncols=2)
    axes[2].set_xlabel('Seconds from takeoff marker (boot time, approximate alignment)')
    fig.savefig(fig_dir / f'{run.name}.png', dpi=145)
    plt.close(fig)

    with (fig_dir / f'{run.name}-channels.csv').open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(('time_boot_s','series','value'))
        for k, rows in d.items():
            for row in rows:
                for channel, value in zip(CHANNELS[k],row[1:]):
                    writer.writerow((row[0], f'{k}.{channel}', value))
        for row in true:
            writer.writerow((row[0], 'SIM.alt_m_rel_preflight_ground', row[1]))
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path)
    p.add_argument('runs', type=Path, nargs='+')
    p.add_argument('--target-m', type=float, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    results = [analyze(run, a.out, a.target_m) for run in a.runs]
    repeatability = {}
    for k in ('est_pos_relhome_hover_m','truth_sim_relground_hover_m'):
        vals = [row[k]['mean'] for row in results]
        repeatability[k] = {'n': len(vals), 'mean_of_means_m': mean(vals),
                            'population_sd_of_run_means_m': pstdev(vals), 'range_of_run_means_m': max(vals)-min(vals)}
    report = {'formal_scope': 'P02-E02 only', 'independent_runs': results, 'repeatability': repeatability,
              'method': 'Hover errors use unweighted finite samples. Command/disarm markers are the most recent GLOBAL_POSITION_INT boot times; response approximations include the marker sampling lag. 95% is a reporting statistic, not an acceptance threshold.'}
    (a.out/'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    print(json.dumps(report, indent=2, allow_nan=False))
    if not all(run['nominal']['pass'] for run in results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
