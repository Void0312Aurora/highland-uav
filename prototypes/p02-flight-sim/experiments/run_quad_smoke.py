#!/usr/bin/env python3
"""P02-E01/E02 per e96dc24 work plan, strictly host-isolated quad SITL."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import signal
import resource
import subprocess
import sys
import time

from pymavlink import mavutil


M = mavutil.mavlink
HOME = '10,20,15,0'  # Synthetic SITL spawn; not a real test site.
ALT_M = 10.0
HOLD_S = 31.0  # Collect at least 30 simulation seconds; use boot time, not wall time.
FIELDS = ('event', 'process_s', 'last_position_boot_ms', 'detail')


def emit(message):
    print(message, flush=True)


def stop(proc):
    if proc is None or proc.poll() is not None:
        return
    for sig, wait_s in ((signal.SIGINT, 4), (signal.SIGTERM, 4), (signal.SIGKILL, 2)):
        proc.send_signal(sig)
        try:
            proc.wait(timeout=wait_s)
            return
        except subprocess.TimeoutExpired:
            continue


def run(mode, source, output, wind=None, fault=None):
    assert source.is_absolute() and output.is_absolute()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    links = subprocess.check_output(['ip', '-j', 'link', 'show'], text=True)
    routes = subprocess.check_output(['ip', '-j', 'route', 'show'], text=True)
    if [x['ifname'] for x in json.loads(links)] != ['lo'] or json.loads(routes):
        raise RuntimeError('Run only in a dedicated network namespace with loopback and no route')
    if fault is not None:
        fault.verify_baseline(source)
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    firmware = source / 'build/sitl/bin/arducopter'
    defaults = source / 'Tools/autotest/default_params/copter.parm'
    defaults_arg = str(defaults) if wind is None else wind.setup(firmware, output, defaults)
    if fault is not None:
        defaults_arg = fault.defaults(defaults, output)
    home_arg = fault.home_arg if mode.startswith('e05-') else HOME
    command_sitl = [str(firmware), '--model', '+', '--speedup', '1', '--home', home_arg,
                    '--defaults', defaults_arg, '--sim-address=127.0.0.1', '-w']
    command_proxy = [sys.executable, str(Path(__file__).with_name('mavproxy_drain.py')),  '--master=tcp:127.0.0.1:5760',
                     '--out=udp:127.0.0.1:14550', '--streamrate=10', '--non-interactive',
                     '--logfile=telemetry.tlog', '--cmd=set flushlogs True']
    (output / 'commands.json').write_text(json.dumps({'sitl': command_sitl, 'proxy': command_proxy,
        'mode': mode, 'home_is_synthetic': True, 'baseline': 'e96dc2440b1e51897876c98d250f9b96f01d1ec0'}, indent=2) + '\n')
    (output / 'network.json').write_text(json.dumps({'links': json.loads(links), 'routes': json.loads(routes)}, indent=2) + '\n')
    os.chdir(output)
    isolated_home = output / 'home'
    isolated_home.mkdir(mode=0o700)
    child_env = dict(os.environ, HOME=str(isolated_home), XDG_CONFIG_HOME=str(isolated_home / 'config'),
                     PYTHONUNBUFFERED='1', XDG_DATA_HOME=str(isolated_home / 'data'), XDG_CACHE_HOME=str(isolated_home / 'cache'))
    if fault is not None:
        os.environ['MAVLINK20'] = child_env['MAVLINK20'] = '1'
        mavutil.set_dialect('ardupilotmega')
        fault.open(output)
    boot = None
    altitude = None
    heartbeat = None
    cpu_s = {'sitl': 0.0, 'proxy': 0.0}
    pos_max_rss = {'sitl': 0, 'proxy': 0}
    version = None
    prearm = False
    landed = None
    ekf_position_ok = False
    params = {}
    source_id = None
    armed = False
    ready_since = time.monotonic()
    sim = proxy = None
    link = mavutil.mavlink_connection('udpin:127.0.0.1:14550', source_system=252, source_component=191)
    with open('sitl-console.log', 'wb') as slog, open('mavproxy-console.log', 'wb') as plog, open('events.csv', 'w', newline='') as f:
        events = csv.DictWriter(f, fieldnames=FIELDS)
        events.writeheader()

        def mark(event, detail=''):
            events.writerow(dict(event=event, process_s=round(time.monotonic()-ready_since, 4),
                                 last_position_boot_ms=boot, detail=detail))
            f.flush()
            emit(f'{event} {detail}')

        def receive():
            nonlocal boot, altitude, heartbeat, armed, source_id, version, prearm, landed, ekf_position_ok
            if sim.poll() is not None or proxy.poll() is not None:
                raise RuntimeError(f'Process exited early: SITL {sim.poll()}, MAVProxy {proxy.poll()}')
            for key, proc in (('sitl', sim), ('proxy', proxy)):
                try:
                    stat = Path(f'/proc/{proc.pid}/stat').read_text().rsplit(')', 1)[1].split()
                    cpu_s[key] = (int(stat[11])+int(stat[12])) / os.sysconf('SC_CLK_TCK')
                except FileNotFoundError:
                    pass
                status = Path(f'/proc/{proc.pid}/status')
                if status.exists():
                    text = status.read_text()
                    for line in text.splitlines():
                        if line.startswith('VmHWM:'):
                            pos_max_rss[key] = max(pos_max_rss[key], int(line.split()[1]))
            msg = link.recv_match(blocking=True, timeout=0.4)
            if msg is None:
                if fault is not None:
                    fault.check(armed)
                return None
            k = msg.get_type()
            if k == 'HEARTBEAT' and msg.autopilot == M.MAV_AUTOPILOT_ARDUPILOTMEGA:
                source_id = (msg.get_srcSystem(), msg.get_srcComponent())
                heartbeat = msg
                armed = bool(msg.base_mode & M.MAV_MODE_FLAG_SAFETY_ARMED)
            if source_id != (msg.get_srcSystem(), msg.get_srcComponent()):
                return None
            if k == 'GLOBAL_POSITION_INT':
                boot = msg.time_boot_ms
                altitude = msg.relative_alt / 1000.0
                if wind is not None:
                    wind.observe(boot, armed)
                if (fault is None or not fault.active) and (not math.isfinite(altitude) or altitude > 2*ALT_M):
                    raise RuntimeError(f'Invalid altitude or virtual safety limit exceeded: {altitude}')
            elif k == 'SYS_STATUS':
                mask = M.MAV_SYS_STATUS_PREARM_CHECK
                prearm = bool(msg.onboard_control_sensors_health & mask)
            elif k == 'EKF_STATUS_REPORT':
                required = M.EKF_POS_HORIZ_ABS | M.EKF_PRED_POS_HORIZ_ABS | M.EKF_VELOCITY_HORIZ
                ekf_position_ok = (msg.flags & required) == required and not (msg.flags & M.EKF_CONST_POS_MODE)
            elif k == 'EXTENDED_SYS_STATE':
                landed = msg.landed_state
            elif k == 'AUTOPILOT_VERSION':
                raw = bytes(msg.flight_custom_version)
                version = {'packed_flight_sw_version': msg.flight_sw_version,
                           'git_word_bytes_hex': raw.hex(),
                           'semver': '.'.join(str(msg.flight_sw_version >> n & 255) for n in (24,16,8))}
            elif k == 'PARAM_VALUE':
                params[str(msg.param_id).rstrip('\0')] = msg.param_value
            elif k == 'STATUSTEXT':
                mark('status_text', f'{msg.severity}: {msg.text}')
            if fault is not None:
                fault.observe(msg, armed)
            return msg

        def wait(pred, seconds, label):
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                if pred(receive()):
                    return
            raise TimeoutError(f'{label}; armed={armed}, altitude={altitude}, mode={getattr(heartbeat,"custom_mode",None)}')

        def command(cmd, label, *values, acknowledge=True):
            padded = [*values, *([0] * (7-len(values)))]
            mark(label, f'{cmd}: {values}')
            link.mav.command_long_send(*source_id, cmd, 0, *padded)
            if not acknowledge:
                return
            def accepted(msg):
                if msg is None or msg.get_type() != 'COMMAND_ACK' or msg.command != cmd:
                    return False
                tgt = getattr(msg, 'target_system', 0)
                if tgt not in (0, 252):
                    return False
                mark(f'{label}_ack', str(msg.result))
                if msg.result != M.MAV_RESULT_ACCEPTED:
                    raise RuntimeError(f'{label} rejected with MAV_RESULT {msg.result}')
                return True
            wait(accepted, 12, f'ACK {label}')

        def change_mode(number, label):
            command(M.MAV_CMD_DO_SET_MODE, label, M.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, number)
            wait(lambda _: heartbeat.custom_mode == number, 12, f'heartbeat mode {label}')
            mark(f'{label}_confirmed')

        try:
            sim = subprocess.Popen(command_sitl, stdin=subprocess.DEVNULL, stdout=slog, stderr=subprocess.STDOUT, env=child_env)
            time.sleep(1)
            if mode.startswith('e05-'):
                fault.open_model(firmware, sim, source.parent/'evidence/e05-layout.json')
            if fault is not None and fault.case == 'F01':
                from e04_rc import RCFrameClock
                fault.rc_sample = RCFrameClock(firmware, sim, source.parent/'evidence/e04-rc-layout.json')
            proxy = subprocess.Popen(command_proxy, stdin=subprocess.DEVNULL, stdout=plog, stderr=subprocess.STDOUT, env=child_env)
            wait(lambda _: heartbeat is not None and boot is not None, 45, 'firmware heartbeat and position')
            mark('heartbeat_and_position', f'{source_id}; rel_alt_m={altitude}')
            command(M.MAV_CMD_REQUEST_MESSAGE, 'request_version', M.MAVLINK_MSG_ID_AUTOPILOT_VERSION, acknowledge=False)
            requested = ('FRAME_CLASS', 'FRAME_TYPE', 'ARMING_SKIPCHK', 'LOG_DISARMED', 'SIM_SPEEDUP', 'SIM_WIND_SPD')
            if wind is not None:
                wind.open_sample(sim, output)
                requested = tuple(dict.fromkeys([*requested, *wind.values]))
            for name in requested:
                link.mav.param_request_read_send(*source_id, name.encode(), -1)
            wait(lambda _: version is not None and all(n in params for n in requested), 25,
                 f'version and parameter reads {requested}')
            if version['semver'] != '4.7.2':
                raise RuntimeError(f'Unexpected onboard Copter version: {version}')
            if params['FRAME_CLASS'] != 1 or params['FRAME_TYPE'] != 0:
                raise RuntimeError(f'Unexpected frame defaults: {params}')
            if params['ARMING_SKIPCHK'] != 0:
                raise RuntimeError('Unexpected nonzero ARMING_SKIPCHK; not arming')
            mark('version_and_params', json.dumps({'version': version, 'selected_params': {n:params[n] for n in requested}}))
            if wind is None:
                if params['SIM_WIND_SPD'] != 0 or params['SIM_SPEEDUP'] != 1:
                    raise RuntimeError(f'Expected no added wind and real-time simulation: {params}')
            elif params['SIM_SPEEDUP'] != 1 or any(abs(params[k]-v)>1e-6 for k,v in wind.values.items()):
                raise RuntimeError('E03 wind or speed does not match declared prearm readback')
            wait(lambda _: prearm and not armed, 80, 'healthy ArduCopter pre-arm status while disarmed')
            mark('prearm_ready', f'MAV_SYS_STATUS_PREARM_CHECK healthy; custom_mode={heartbeat.custom_mode}')
            (output / 'observed-parameters.json').write_text(json.dumps(params, sort_keys=True, indent=2)+'\n')
            (output / 'listeners.txt').write_text(subprocess.check_output(['ss','-lntup'], text=True))
            if fault is not None:
                fault.check_parameters(output, wait)
                for mid in (M.MAVLINK_MSG_ID_SYSTEM_TIME, M.MAVLINK_MSG_ID_SIM_STATE):
                    command(M.MAV_CMD_SET_MESSAGE_INTERVAL, f'e04_stream_{mid}', mid, 100_000)
            if mode == 'e05-ground':
                wait(lambda _: fault.environment_observed() and not armed, 28, 'E05 independent environment samples')
                fault.event('ground_observed', 'no arming command issued')
            elif mode == 'e01':
                wait(lambda _: time.monotonic()-ready_since >= 20, 25, 'telemetry observation')
                if armed:
                    raise RuntimeError('E01 was expected to remain disarmed')
            else:
                command(M.MAV_CMD_SET_MESSAGE_INTERVAL, 'landed_state_stream', M.MAVLINK_MSG_ID_EXTENDED_SYS_STATE, 200_000)
                wait(lambda _: landed == M.MAV_LANDED_STATE_ON_GROUND, 15, 'initial simulated landed state')
                change_mode(4, 'guided')
                command(M.MAV_CMD_SET_MESSAGE_INTERVAL, 'ekf_stream', M.MAVLINK_MSG_ID_EKF_STATUS_REPORT, 200_000)
                position_ready_since = None

                def guided_ready(msg):
                    nonlocal position_ready_since
                    if not (ekf_position_ok and prearm and heartbeat.custom_mode == 4 and not armed):
                        position_ready_since = None
                        return False
                    if position_ready_since is None:
                        position_ready_since = boot
                    return boot-position_ready_since >= 2000

                wait(guided_ready, 90, 'guided pre-arm and initialized absolute EKF position')
                mark('guided_ready', 'healthy pre-arm and absolute-position flags stable >=2 boot seconds')
                if wind is not None:
                    wind.verify(output)
                    wait(lambda _: wind.stable() and prearm and ekf_position_ok and not armed,
                         45, 'stable directly observed model wind and prearm checks')
                    mark('e03_wind_ready', f'FDM vector at prearm: {wind.latest}')
                if fault is not None:
                    wait(lambda _: fault.nominal_ready(), 15, 'E04 independent truth and healthy inputs')
                    fault.event('T_ready')
                command(M.MAV_CMD_COMPONENT_ARM_DISARM, 'arm', 1)
                wait(lambda _: armed, 15, 'heartbeat armed')
                mark('armed')
                started = boot
                wait(lambda _: boot >= started+2300, 8, 'armed on ground for DataFlash datum')
                takeoff_boot = boot
                command(M.MAV_CMD_NAV_TAKEOFF, 'takeoff', 0, 0, 0, 0, 0, 0, ALT_M)

                def at_height(msg):
                    if boot-takeoff_boot > 60_000:
                        raise TimeoutError('Did not reach 9–11 m within 60 simulation seconds')
                    return msg is not None and msg.get_type() == 'GLOBAL_POSITION_INT' and 9 <= altitude <= 11

                wait(at_height, 75, 'enter nominal altitude band')
                hold_boot = previous_boot = boot
                mark('hover_start', f'est relative_alt_m={altitude}')

                def held_height(msg):
                    nonlocal previous_boot
                    if msg is None or msg.get_type() != 'GLOBAL_POSITION_INT':
                        return False
                    if not 0 < boot-previous_boot <= 1000 or (wind is None and not 9 <= altitude <= 11):
                        raise RuntimeError(f'Nominal hover violated: est_alt={altitude}, interval_ms={boot-previous_boot}')
                    previous_boot = boot
                    return boot-hold_boot >= 1000*HOLD_S

                wait(held_height, HOLD_S + 12, 'nominal uninterrupted hover')
                mark('hover_end', f'est relative_alt_m={altitude}')
                if landed != M.MAV_LANDED_STATE_IN_AIR:
                    raise RuntimeError(f'Missing in-air state before landing: {landed}')
                mark('in_air_confirmed', str(landed))
                if fault is not None and fault.name is not None:
                    fault.exercise(link, source_id, wait, change_mode)
                else:
                    land_boot = boot
                    change_mode(9, 'land')

                    def safely_landed(_):
                        if boot-land_boot > 60_000:
                            raise TimeoutError('No touchdown and automatic disarm within 60 simulation seconds')
                        return not armed and landed == M.MAV_LANDED_STATE_ON_GROUND

                    wait(safely_landed, 75, 'touchdown and automatic disarm')
                    mark('disarmed', f'landed_state={landed}; est relative_alt_m={altitude}')
                started = time.monotonic()
                wait(lambda _: time.monotonic()-started>=3, 5, 'post landing telemetry')
            mark('observed', 'Online observations complete; verify original logs offline')
        except BaseException as exc:
            mark('error', repr(exc))
            if armed and source_id and (fault is None or fault.fallback_safe()):
                try:
                    if fault is not None:
                        fault.event('manual_land', 'abort fallback')
                    command(M.MAV_CMD_DO_SET_MODE, 'fallback_land', M.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, 9)
                    wait(lambda _: not armed, 90, 'fallback auto-disarm')
                except Exception as err:
                    mark('fallback_error', repr(err))
            raise
        finally:
            if fault is not None:
                fault.event('T_stop', 'shutdown initiated; boot time last observed')
                fault.close()
            stop(sim)
            time.sleep(0.75)  # Drain/flush proxy logs with its upstream stream stopped.
            stop(proxy)
            link.close()
            if wind is not None:
                wind.close()
            (output / 'process-summary.json').write_text(json.dumps({'rss_hwm_kib': pos_max_rss, 'last_sampled_cpu_s': cpu_s,
                'sitl_exit': None if sim is None else sim.returncode, 'proxy_exit':None if proxy is None else proxy.returncode,
                'duration_s': time.monotonic()-ready_since}, indent=2) + '\n')
    if proxy.returncode not in (0, 1) or b'Exception in thread' in Path('mavproxy-console.log').read_bytes() \
            or b'Fatal Python error' in Path('mavproxy-console.log').read_bytes():
        raise RuntimeError(f'MAVProxy stopped abnormally: {proxy.returncode}')
    if not Path('telemetry.tlog').is_file() or Path('telemetry.tlog').stat().st_size == 0:
        raise RuntimeError('Missing MAVProxy telemetry log')
    if mode not in ('e01','e05-ground') and not list(Path('logs').glob('*.BIN')):
        raise RuntimeError('Missing DataFlash BIN')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['e01','e02','e03','e04','e04-batt-land','e05-ground','e05-flight'])
    p.add_argument('source', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--wind-mps', type=int)
    p.add_argument('--reference-params', type=Path)
    p.add_argument('--fdm-layout', type=Path)
    p.add_argument('--case')
    a = p.parse_args()
    fault = None
    if a.mode in ('e04','e04-batt-land'):
        from e04_fault import FaultCase, CASES, BATT_CASES
        is_batt = a.mode == 'e04-batt-land'
        if a.case not in (BATT_CASES if is_batt else CASES) or a.reference_params is None or a.wind_mps is not None or a.fdm_layout is not None:
            p.error('E04 requires a registered case and reference snapshot, without wind options')
        fault = FaultCase(a.case, a.reference_params, batt_matrix=is_batt)
    elif a.mode.startswith('e05-'):
        from e05_probe import EnvironmentCase, SITES
        if a.case not in SITES or a.reference_params is None or a.wind_mps is not None or a.fdm_layout is not None:
            p.error('E05 requires a registered environment and E02 parameter snapshot')
        fault = EnvironmentCase(a.case, a.reference_params, a.mode)
    elif a.case is not None:
        p.error('case is only supported in E04')
    extra = (a.wind_mps,a.reference_params,a.fdm_layout)
    if a.mode == 'e03' and all(x is not None for x in extra):
        from e03_wind import WindCase
        wind = WindCase(*extra)
    elif fault is not None or (a.mode != 'e03' and all(x is None for x in extra)):
        wind = None
    else:
        p.error('exactly the three wind options are required for E03 only')
    run(a.mode, a.source.resolve(strict=True), a.output.absolute(), wind, fault)


if __name__ == '__main__':
    main()
