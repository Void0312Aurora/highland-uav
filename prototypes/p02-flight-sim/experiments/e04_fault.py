"""Opt-in E04 runner for the pinned, isolated built-in SITL bench only."""
import csv
import json
import math
import subprocess
import time

from e03_wind import BIN_SHA, DEFAULTS_SHA, E02_COUNT, SOURCE, read_params, sha

CASES = ('N00', 'F01', 'R01', 'F02', 'R02', 'F03', 'R03')
# Case-specific simulated inputs only. No protection parameter is writable.
INPUTS = {'F01': ('SIM_RC_FAIL', 0, 1, 2), 'F02': ('SIM_GPS1_ENABLE', 1, 0, 2),
          'F03': ('SIM_BATT_VOLTAGE', 12.6, 10, 9)}  # MAV_PARAM_TYPE_INT8, REAL32
WINDOW = {'F01': 15, 'F02': 90, 'F03': 45}
BATT_CASES = ('N00', 'F03', 'R00')
BATT_CONFIG = 'P02-E04-BATT-LAND-v01'
BASE_CONFIG = 'P02-CANDIDATE-2026-12-31-v01'
BATT_ACTION = 'BATT_FS_LOW_ACT'
RC_MASK = 1 << 16


def match_echo(name, value, kind, msg):
    return (msg is not None and msg.get_type() == 'PARAM_VALUE'
            and str(msg.param_id).rstrip('\0') == name and msg.param_type == kind
            and math.isfinite(msg.param_value) and abs(msg.param_value - value) <= 1e-5)


def compare_parameters(observed, reference, batt_land=False):
    if len(reference) != E02_COUNT or observed.keys() != reference.keys():
        raise ValueError('E04 full prearm parameter set differs from E02')
    if batt_land and reference.get(BATT_ACTION) != 0:
        raise ValueError('Candidate requires default BATT_FS_LOW_ACT=0 as reference')
    expected = reference | ({BATT_ACTION:1} if batt_land else {})
    changed = [key for key in reference if observed[key] != expected[key]]
    if changed:
        raise ValueError(f'E04 unexpected prearm parameter change: {changed}')


class FaultCase:
    def __init__(self, case, reference, batt_matrix=False):
        if case not in (BATT_CASES if batt_matrix else CASES):
            raise ValueError(f'Unregistered E04 case {case!r}')
        self.case = case
        self.batt_matrix = batt_matrix
        self.batt_land = batt_matrix and case in ('N00', 'F03')
        self.name = INPUTS[case][0] if case in INPUTS else None
        self.reference = read_params(reference)
        self.active = False
        self.boot = None
        self.clock_wall = None
        self.latest = {}
        self.health = None
        self.truth_ok = False
        self.ground_m = 15.0
        self.last_truth_wall = None
        self.armed = False
        self.state = None
        self.flight_started = False
        self.detector = None
        self.action = None
        self.manual = False
        self.input_time = None
        self.req = None
        self.initial_fix = False
        self.battery_mv = None
        self.mode = None
        self.land = self.disarm = None
        self.max_truth = {'rel_alt_m': -math.inf, 'radius_m': 0}
        self.rc_sample = None
        self.rc_prior = None

    def verify_baseline(self, src):
        if (sha(src/'build/sitl/bin/arducopter') != BIN_SHA
                or sha(src/'Tools/autotest/default_params/copter.parm') != DEFAULTS_SHA
                or subprocess.check_output(['git','-C',src,'rev-parse','HEAD'], text=True).strip() != SOURCE):
            raise RuntimeError('E04 requires the unchanged E02 firmware, source and defaults')

    def defaults(self, base, output):
        if not self.batt_land:
            return str(base)
        path = output/'candidate-boot.parm'
        with path.open('x') as f:
            f.write(f'{BATT_ACTION} 1\n')
        return f'{base},{path}'

    def open(self, output):
        self.output = output
        self.log = (output/'e04-state.jsonl').open('x')
        self.events = (output/'e04-events.csv').open('x', newline='')
        self.writer = csv.writer(self.events)
        self.writer.writerow(('event','boot_ms','wall_since_start_s','clock_age_ms','detail'))
        self.start = time.monotonic()

    def record(self, kind, data):
        self.log.write(json.dumps({'kind':kind,'boot_ms':self.boot, **data}, allow_nan=False)+'\n')

    def event(self, label, detail=''):
        now = time.monotonic()
        self.writer.writerow((label, self.boot, round(now-self.start, 6),
                              None if self.clock_wall is None else round(1000*(now-self.clock_wall), 2), detail))
        self.events.flush()
        print(f'E04 {self.case} {label} boot={self.boot} {detail}', flush=True)

    def close(self):
        if self.rc_sample is not None:
            self.rc_sample.close()
        self.events.close()
        self.log.close()

    def check_parameters(self, output, wait):
        def snapshot(_):
            try:
                result = read_params(output/'mav.parm')
            except (OSError, ValueError):
                return False
            if len(result) < E02_COUNT:
                return False
            compare_parameters(result, self.reference, self.batt_land)
            if self.batt_matrix:
                config = {'configuration_id':BATT_CONFIG if self.batt_land else BASE_CONFIG,
                          'parent_configuration_id':BASE_CONFIG,
                          'parameters_checked':len(result), 'snapshot_sha256':sha(output/'mav.parm'),
                          'differences_from_default':{k:[v,result[k]] for k,v in self.reference.items() if v!=result[k]}}
                (output/'e04-batt-config.json').write_text(json.dumps(config,indent=2)+'\n')
            return True
        wait(snapshot, 25, 'complete unchanged E02 prearm snapshot')
        self.event('param_baseline_verified', f'{E02_COUNT} params; E02 zero wind; ' +
                   (f'{BATT_ACTION}=1 only' if self.batt_land else 'unchanged default'))

    def fresh(self, kind, seconds=1.0):
        ts = self.latest.get(kind)
        return ts is not None and time.monotonic()-ts < seconds

    def nominal_ready(self):
        return (self.truth_ok and self.fresh('SYSTEM_TIME') and self.fresh('SIM_STATE') and self.fresh('GPS_RAW_INT')
                and self.initial_fix and self.fresh('BATTERY_STATUS') and self.battery_mv > 10500
                and self.fresh('SYS_STATUS') and self.health is True
                and (self.rc_sample is None or self.rc_prior is not None and self.rc_sample.selected == 17
                    and abs(self.boot-self.rc_prior) < 150))

    def fallback_safe(self):
        return (all(self.fresh(k) for k in ('HEARTBEAT','SIM_STATE','SYSTEM_TIME','ATTITUDE'))
                and self.truth_ok)

    def check(self, armed):
        if armed and not all(self.fresh(k, 2 if k == 'HEARTBEAT' else 1.0) for k in
                             ('HEARTBEAT','SIM_STATE','SYSTEM_TIME','ATTITUDE','SYS_STATUS','BATTERY_STATUS')):
            raise RuntimeError('E04 missing an independent safety stream while armed')
        if armed and not self.truth_ok:
            raise RuntimeError('E04 independent truth breached virtual range')

    def observe(self, msg, armed):
        k = msg.get_type()
        now = time.monotonic()
        self.latest[k] = now
        if k == 'SYSTEM_TIME':
            new = msg.time_boot_ms  # from AP_HAL::millis(); does not depend on GPS/RTC UTC
            if self.boot is not None and new < self.boot:
                raise ValueError('E04 independent clock regressed')
            if new != self.boot:
                self.boot, self.clock_wall = new, now
            else:
                self.latest[k] = self.clock_wall
            if self.rc_sample is not None:
                frame = self.rc_sample.read()
                if frame is not None:
                    prev = self.rc_prior
                    self.rc_prior = frame
                    self.record('RC_UDP_STATE', {'last_frame_ms':frame, 'selected_protocol':self.rc_sample.selected})
                    if self.active and self.req is not None and self.input_time is None and self.case == 'F01':
                        if frame == prev and self.boot-frame >= 200:
                            self.confirm_input(f'RC UDP frame timestamp froze at {frame} ms (gap >=200 ms)')
        elif k == 'SIM_STATE':
            # SIM_STATE alt is absolute (not GNSS); latitude/longitude integer MAVLink2 extensions.
            lat, lng, alt = msg.lat_int*1e-7, msg.lon_int*1e-7, msg.alt-self.ground_m
            r = 6371000*math.hypot(math.radians(lat-10), math.radians(lng-20)*math.cos(math.radians(10)))
            self.truth_ok = (all(map(math.isfinite, (alt, r, msg.roll, msg.pitch, msg.yaw)))
                             and alt <= 20 and r <= 25)
            if armed:
                self.max_truth['rel_alt_m'] = max(self.max_truth['rel_alt_m'], alt)
                self.max_truth['radius_m'] = max(self.max_truth['radius_m'], r)
            self.record(k, {'rel_alt_m':alt, 'radius_m':r, 'lat_deg':lat, 'lon_deg':lng,
                            'roll_rad':msg.roll, 'pitch_rad':msg.pitch, 'yaw_rad':msg.yaw})
        elif k == 'HEARTBEAT':
            if self.mode != msg.custom_mode:
                self.mode = msg.custom_mode
                self.event('mode', str(self.mode))
            if self.active and self.req is not None and not self.manual and self.mode != 4 and self.action is None:
                allowed = {'F01': (6, 9), 'F02': (6, 9), 'F03': (9,) if self.batt_land else ()}[self.case]
                if self.mode not in allowed:
                    raise RuntimeError(f'Unexpected mode under {self.case}: {self.mode}')
                self.action = self.boot
                self.event('T_action', str(self.mode))  # authoritative mode reason checked offline
            if self.armed and not armed:
                self.disarm = self.boot
                self.event('T_disarm')
            self.armed = armed
        elif k == 'EXTENDED_SYS_STATE':
            if self.flight_started and self.state != 1 and msg.landed_state == 1:
                self.land = self.boot
                self.event('T_land')
            self.state = msg.landed_state
            self.flight_started |= self.state == 2
        elif k == 'SYS_STATUS':
            rc = bool(msg.onboard_control_sensors_health & RC_MASK)
            if self.health is not None and rc != self.health:
                self.event('rc_health', str(rc))
                if armed and not rc and (not self.active or self.case != 'F01'):
                    raise RuntimeError('Unexpected RC loss')
            self.health = rc
        elif k == 'GPS_RAW_INT':
            self.initial_fix = msg.fix_type >= 3
            if self.active and self.case == 'F02' and self.req is not None and not self.initial_fix:
                self.confirm_input(f'GPS_RAW_INT fix_type={msg.fix_type} sats={msg.satellites_visible}')
            self.record(k, {'fix_type':msg.fix_type,'satellites':msg.satellites_visible,'gps_time_us':msg.time_usec})
        elif k == 'BATTERY_STATUS' and msg.id == 0:
            self.battery_mv = msg.voltages[0]
            if not 0 < self.battery_mv < 30000:
                raise RuntimeError(f'Invalid virtual battery monitor voltage: {self.battery_mv}')
            if self.active and self.case == 'F03' and self.req is not None and self.battery_mv < 10500:
                self.confirm_input(f'BATTERY_STATUS raw pack voltage={self.battery_mv} mV')
            self.record(k, {'mv':self.battery_mv, 'centiamp':msg.current_battery,
                            'used_mah':msg.current_consumed, 'remaining_pct':msg.battery_remaining})
        elif k in ('GLOBAL_POSITION_INT','ATTITUDE','EKF_STATUS_REPORT','RC_CHANNELS','STATUSTEXT'):
            self.record(k, msg.to_dict() | {'mavpackettype':k})
            if k == 'STATUSTEXT':
                self.notice(msg.text)
        self.check(armed)

    def confirm_input(self, detail):
        if self.input_time is None:
            self.input_time = self.boot
            self.event('T_input', detail)

    def notice(self, text):
        signal = next((label for prefix,label in (('Radio Failsafe','F01'), ('EKF Failsafe','F02'),
                      ('Dead Reckoning started','F02'), ('Battery 1 is low','F03'),
                      ('Battery 1 is critical','other'), ('GCS Failsafe','other'),
                      ('Crash:','other'), ('Terrain Failsafe','other')) if text.startswith(prefix)), None)
        if text.startswith('Dead Reckoning'):
            self.event('dead_reckoning', text)
        if signal and 'Cleared' not in text:
            if self.armed and (not self.active or signal != self.case):
                raise RuntimeError(f'Unexpected protection: {text}')
            if self.active and self.detector is None:
                self.detector = self.boot
                self.event('T_detect', text)

    def exercise(self, link, dst, wait, change_mode):
        if not self.nominal_ready() or not self.fresh('EXTENDED_SYS_STATE') or self.state != 2 or self.mode != 4:
            raise RuntimeError('E04 fault injection refused without healthy, confirmed GUIDED hover')
        name, original, value, kind = INPUTS[self.case]
        if self.reference.get(name) != original or self.name != name:
            raise ValueError('Fault rejected: not the registered case and original value')
        self.active = True

        def write(value, label):
            self.event(label, f'{name}={value}')
            link.mav.param_set_send(*dst, name.encode(), value, kind)
            wait(lambda msg: match_echo(name, value, kind, msg), 4, 'E04 matching parameter echo')
            self.event(label+'_echo', f'{name}={value}')

        self.req = self.boot
        write(value, 'T_req')
        wait(lambda _: self.input_time is not None, 8, 'E04 independently confirmed fault input')

        def detected(_):
            return self.detector is not None or self.boot-self.input_time >= WINDOW[self.case]*1000
        wait(detected, WINDOW[self.case]+5, 'virtual detection observation')
        if self.detector is None:
            self.event('observation_limit', 'no detector in the preregistered window')
        if self.batt_land and self.detector is None:
            raise TimeoutError('Candidate low battery detection was not observed within 45 simulation seconds')
        if (self.case == 'F03' and not self.batt_land) or self.detector is None:
            if not self.fallback_safe():
                raise RuntimeError('E04 cannot safely request manual LAND')
            self.manual = True
            self.event('manual_land', 'observation complete' if self.detector is not None else 'detector not observed')
            change_mode(9, 'manual_land')
        else:
            wait(lambda _: self.action is not None, 6, 'automatic action')

        terminal_start = self.boot
        def terminal(_):
            if self.boot-self.req > 180000 or self.boot-terminal_start > 60000:
                raise TimeoutError('E04 virtual termination deadline exceeded')
            return self.armed is False and self.state == 1 and self.land is not None and self.disarm is not None
        wait(terminal, 65, 'virtual touchdown and automatic disarm')
        write(original, 'clear')
        if self.case in ('F01','F02','F03'):
            wait(lambda _: self.nominal_ready(), 18, 'observational recovery after input clear')
            self.event('clear_inputs_observed', 'physical monitor signals; no internal failsafe flag reset')
