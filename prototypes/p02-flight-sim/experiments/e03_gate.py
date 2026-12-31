#!/usr/bin/env python3
"""Before proceeding to the next E03 run, verify inputs, logs and safe termination."""
import csv
import json
import math
from pathlib import Path
from statistics import median
import argparse

from analyze_quad_smoke import tlog_evidence, load_event_times, load_data, verify_nominal
from e03_wind import TOLERANCE, sha
from pymavlink.DFReader import DFReader_binary


def sample_fdm(run):
    with (run/'fdm-wind.csv').open(newline='') as f:
        rows = [tuple(float(r[k]) for k in ('fdm_time_us','position_boot_ms','wind_n_mps','wind_e_mps','wind_d_mps','fdm_agl_m'))
                for r in csv.DictReader(f)]
    if len(rows)<10 or any(not all(map(math.isfinite,r)) for r in rows):
        raise ValueError('missing or non-finite FDM samples')
    if not all(b[0]>a[0] and b[1]>a[1] for a,b in zip(rows,rows[1:])):
        raise ValueError('invalid FDM or paired GPI clock')
    return rows


def audit_case(run):
    e = load_event_times(run)
    with (run/'events.csv').open(newline='') as f:
        events = list(csv.DictReader(f))
    config = json.loads((run/'e03-config.json').read_text())
    version = next(json.loads(x['detail']) for x in events if x['event']=='version_and_params')
    status = json.loads((run/'process-summary.json').read_text())
    tlog, gpi = tlog_evidence(run)
    df = load_data(run)
    nominal = verify_nominal(e,df,tlog,gpi)
    if not all(x for k,x in nominal['checks'].items() if k != 'estimated_altitude_between_9_and_11_m'):
        raise ValueError(f'invalid or unsafe run: {nominal}')
    if config['speed_mps']==0 and not nominal['pass']:
        raise ValueError('matched zero-wind regression failed its original criteria')
    if sha(run/'mav.parm') != config['snapshot_sha256'] or version['version']['semver']!='4.7.2':
        raise ValueError('snapshot or firmware version mismatch')
    if status['proxy_exit'] not in (0,1) or status['sitl_exit'] not in (0,-2):
        raise ValueError('abnormal shutdown')
    proxy = (run/'mavproxy-console.log').read_text(errors='replace')
    if 'P02: MAVProxy log writer drained' not in proxy or 'Exception in thread' in proxy:
        raise ValueError('MAVProxy log shutdown not verified')
    with (run/'network.json').open() as f:
        net = json.load(f)
    if [i['ifname'] for i in net['links']]!=['lo'] or net['routes']:
        raise ValueError('unexpected network interface or route')
    critical = [x['detail'] for x in events if x['event']=='status_text' and
                x['process_s'] and x['last_position_boot_ms'] and
                e['takeoff']<=int(x['last_position_boot_ms'])/1000<=e['disarmed'] and
                int(x['detail'].split(':',1)[0])<=2]
    if critical:
        raise ValueError(f'critical airborne status: {critical}')
    logs = list((run/'logs').glob('*.BIN'))
    parser = DFReader_binary(str(logs[0]),zero_time_base=True)
    actual_wind_params = {}
    while m:=parser.recv_match(type=['ERR','MOTB','PARM']):
        kind=m.get_type()
        if kind=='ERR' or (kind=='MOTB' and bool(m.FailFlags&1)):
            raise ValueError(f'DataFlash error/motor failure requires review: {m}')
        if kind=='PARM' and m.Name in config['readback']:
            if abs(m.Value-config['readback'][m.Name])>1e-6:
                raise ValueError(f'logged wind parameter varied: {m}')
            actual_wind_params[m.Name]=m.Value
    if actual_wind_params.keys()!=config['readback'].keys():
        raise ValueError('DataFlash wind parameter records missing')
    samples = sample_fdm(run)
    # FDM and telemetry are boot-based; the paired GPI marker can be one or more samples older.
    clock_lag = [r[0]/1e6-r[1]/1000 for r in samples]
    if abs(median(clock_lag))>0.5:
        raise ValueError('clock basis mismatch between FDM and MAVLink')
    t0,t1 = e['takeoff'],e['disarmed']
    flight = [r for r in samples if t0<=r[0]/1e6<=t1]
    if len(flight)<2:
        raise ValueError('missing FDM flight window')
    ts=[t0,*(r[0]/1e6 for r in flight),t1]
    gap=max(b-a for a,b in zip(ts,ts[1:]))
    if gap>1 or any(max(abs(r[2]-config['speed_mps']),abs(r[3]),abs(r[4]))>TOLERANCE for r in flight):
        raise ValueError(f'FDM exposure or coverage differs from plan (gap {gap:.3f}s)')
    return {'nominal_e02_comparison':nominal,'fdm_flight_samples':len(flight),'fdm_flight_max_gap_s':gap,
            'fdm_vs_paired_gpi_median_s':median(clock_lag),'status':status,'tlog':tlog,'config':config}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run',type=Path)
    a=p.parse_args()
    print(json.dumps(audit_case(a.run),indent=2,allow_nan=False))
