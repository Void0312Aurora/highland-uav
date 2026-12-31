"""Analyze E05 disarmed environment and conditional closed-loop comparisons, read-only."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import resource
import tempfile
import time

from pymavlink import mavutil
from pymavlink.DFReader import DFReader_binary

from analyze_e04 import between,csv_data,log_evidence,measures,quality,read_state,timeline,write_json
from audit_e03 import verify_record
from e03_wind import read_params,sha
from e05_probe import CONFIG,SITES,agl,compare_environment_params
from standard_atmosphere import atmosphere


def compare_air(h):
    # With the model's geometric->geopotential mapping, approximating its constants
    # with the separately specified project values. A prediction, not an observation.
    return atmosphere(6356766.0*h/(6356766.0+h))


def analysis_window(s,lo,hi):
    model=between(s['E05_MODEL'],lo,hi)
    baro=between(s['E05_BARO'],lo,hi)
    truth_alt=[agl(r['truth_msl_m'],r['ground_msl_m']) for _,r in model]
    delta=[r['rho_dynamics_same_alt_kg_m3']-compare_air(r['truth_msl_m'])['density_kg_m3'] for _,r in model]
    return dict(window_boot_s=[lo,hi],model_samples=len(model),baro_samples=len(baro),
        model_stream=quality([t for t,_ in model],lo,hi),
        actual_ground_msl_m=measures([r['ground_msl_m'] for _,r in model]),
        actual_truth_msl_m=measures([r['truth_msl_m'] for _,r in model]),
        truth_model_ground_relative_m=measures(truth_alt),
        native_fdm_agl_m=measures([r['native_agl_m'] for _,r in model]),
        aircraft_body_frame_height_m=measures([r['frame_height_m'] for _,r in model]),
        air_density_kg_m3=measures([r['rho_dynamics_same_alt_kg_m3'] for _,r in model]),
        predicted_density_at_truth_msl_kg_m3=measures([compare_air(r['truth_msl_m'])['density_kg_m3'] for _,r in model]),
        observed_minus_predicted_density_kg_m3=measures(delta,0),
        pressure_sensor_pa=measures([r['pressure_pa'] for _,r in baro]),
        temperature_sensor_c=measures([r['temperature_c'] for _,r in baro]))


def params(lab,path):
    cfg=json.loads((path/'e05-config.json').read_text())
    if cfg['configuration_id']!=CONFIG or cfg['battery_low_action']!=0 or cfg['declared_ground_msl_m']!=SITES[cfg['site']]:
        raise ValueError('E05 configuration or isolation changed')
    diff=compare_environment_params(read_params(path/'mav.parm'),read_params(lab/'runs/P02-E02-r03/mav.parm'),
                                    cfg['declared_ground_msl_m'])
    captured=json.loads((path/'e05-parameter-audit.json').read_text())
    if captured['snapshot_sha256']!=sha(path/'mav.parm') or captured['barometer_boot_calibration_values_pa']!=diff:
        raise ValueError('E05 parameter audit mismatch')
    net=json.loads((path/'network.json').read_text())
    if [x['ifname'] for x in net['links']]!=['lo'] or net['routes']:
        raise ValueError('E05 not an isolated loopback instance')
    return cfg | dict(parameters_checked=1370,unchanged_config_overrides=[],barometer_boot_calibration_values_pa=diff,network_isolated=True)


def ground(lab,rev):
    result=[]
    for site,h in SITES.items():
        name=f'P02-E05-{site}-GROUND-r{rev}';path=lab/'runs'/name
        cfg=params(lab,path); s=read_state(path/'e04-state.jsonl'); t=timeline(csv_data(path/'e04-events.csv'))
        model,meta=log_evidence(path)
        stream=mavutil.mavlink_connection(str(path/'telemetry.tlog'))
        heartbeats=0;armed=False
        try:
            while m:=stream.recv_match(type='HEARTBEAT'):
                if (m.get_srcSystem(),m.get_srcComponent())==(1,1):
                    heartbeats+=1
                    armed|=bool(m.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
        finally: stream.close()
        limits=False; w={}
        if 'ground_observed' in t:
            hi=t['ground_observed']; w=analysis_window(s,hi-6,hi)
            if w['model_samples'] and w['baro_samples']:
                rho_delta=w['observed_minus_predicted_density_kg_m3'];rel=w['truth_model_ground_relative_m'];baro=w['pressure_sensor_pa'];temp=w['temperature_sensor_c']
                limits=(w['model_samples']>=50 and w['baro_samples']>=10 and w['model_stream']['max_internal_gap_s']<=1
                    and abs(w['actual_ground_msl_m']['mean']-h)<=.05 and max(abs(rel['min']),abs(rel['max']))<=.25
                    and max(abs(rho_delta['min']),abs(rho_delta['max']))<.005 and baro['min']>10000 and -60<temp['min']<60)
        rc=int((lab/'evidence'/f'{name}.exit').read_text())
        result.append(cfg|dict(run=name,state_sha256=sha(path/'e04-state.jsonl'),
                           passed=limits and not armed and heartbeats>0 and rc==0 and model['bad_data_frames']==0,
                           saw_armed=armed,raw_heartbeat_frames=heartbeats,
                           pressure_expected_using_nominal_msl_pa=compare_air(h)['pressure_pa'],
                           process=json.loads((path/'process-summary.json').read_text()),window=w,log=model))
    def decreasing(key):
        vals=[r['window'].get(key) for r in result]
        return all(x is not None for x in vals) and all(a['mean']>b['mean'] for a,b in zip(vals,vals[1:]))
    return dict(configuration_id=CONFIG,revision=rev,sites=result,
                flight_gate_passed=all(r['passed'] for r in result) and decreasing('air_density_kg_m3'),
                sensor_pressure_monotonic=decreasing('pressure_sensor_pa'),sensor_temperature_monotonic=decreasing('temperature_sensor_c'))


def read_flight_data(path):
    bins=list((path/'logs').glob('*.BIN'))
    out=defaultdict(list)
    if not bins: return out
    if len(bins)!=1: raise ValueError('E05 expected one DataFlash per flight')
    read=DFReader_binary(str(bins[0]),zero_time_base=True)
    while m:=read.recv_match(type=['POS','SIM','CTUN','RCOU','ERR','EV','MODE','ARM','ANG','MOTB','BAT']):
        out[m.get_type()].append((m.TimeUS/1e6,m.to_dict()))
    return out


def flight(lab,rev,site):
    name=f'P02-E05-{site}-FLIGHT-r{rev}';path=lab/'runs'/name
    cfg=params(lab,path);s=read_state(path/'e04-state.jsonl');d=read_flight_data(path)
    t=timeline(csv_data(path/'e04-events.csv'));e={r['event']:r for r in csv_data(path/'events.csv')}
    telem,series=log_evidence(path)
    result=cfg|dict(run=name,process=json.loads((path/'process-summary.json').read_text()),
        flight_errors=[r['detail'] for k,r in e.items() if k in ('error','fallback_error')],
        mode_sequence=[[x,r['ModeNum'],r['Rsn']] for x,r in d['MODE']], dataflash_errors=[[x,r['Subsys'],r['ECode']] for x,r in d['ERR']],
        telemetry_bytes=telem['bytes'],telemetry_bad_data_frames=telem['bad_data_frames'],independent_events=t)
    result['nominal_pass']=False
    if all(k in e for k in ('takeoff','hover_start','hover_end','land','disarmed')):
        start,lo,hi,ld,dis=[int(e[k]['last_position_boot_ms'])/1000 for k in ('takeoff','hover_start','hover_end','land','disarmed')]
        values=between(d['POS'],lo,hi)
        th=between(d['CTUN'],lo,hi)
        controls=between(d['RCOU'],lo,hi);angles=between(d['ANG'],lo,hi)
        df_ground=SITES[site]
        env=analysis_window(s,lo,hi)
        if env['actual_ground_msl_m'] is not None: df_ground=env['actual_ground_msl_m']['mean']
        land_df=[x for x,r in d['EV'] if r['Id']==18 and x>=ld]
        disarm_df=[x for x,r in d['ARM'] if r['ArmState']==0 and not r['Forced'] and r['Method'] in (13,17,28)]
        telemetry={k:quality(series[k],lo,hi) for k in ('SYSTEM_TIME','GLOBAL_POSITION_INT','SIM_STATE','ATTITUDE')}
        result.update(reach_s=lo-start,hover_s=hi-lo,land_request_to_disarm_s=dis-ld,
                      touchdown_df_s=land_df,auto_disarm_df_s=disarm_df,hover_environment=env,
                      dataflash_est_relative_alt_m=measures([r['RelHomeAlt'] for _,r in values],10),
                      dataflash_truth_alt_above_model_ground_m=measures([agl(r['Alt'],df_ground) for _,r in between(d['SIM'],lo,hi)],10),
                      hover_truth_attitude_deg={k:measures([r[k] for _,r in between(d['SIM'],lo,hi)]) for k in ('Roll','Pitch','Yaw')},
                      hover_attitude_control_deg={k:measures([r[k] for _,r in angles]) for k in ('DesRoll','Roll','DesPitch','Pitch','DesYaw','Yaw')},
                      throttle_output=measures([r['ThO'] for _,r in th]),
                      motor_pwm_us={k:measures([r[k] for _,r in controls if k in r]) for k in ('C1','C2','C3','C4')},
                      throttle_at_or_above_0p99_samples=sum(r['ThO']>=.99 for _,r in th),
                      pwm_at_or_above_2000_samples=sum(r.get(k,0)>=2000 for _,r in controls for k in ('C1','C2','C3','C4')),
                      position_radius_truth_m=measures([r['radius_m'] for _,r in between(s['SIM_STATE'],start,dis)]),
                      hover_telemetry=telemetry,
                      dataflash_motb_hover={k:measures([r[k] for _,r in between(d['MOTB'],lo,hi) if k in r])
                                             for k in ('LiftMax','BatVolt','ThLimit','ThrAvMx','ThrOut')},
                      dataflash_motb_fail_flag_values=sorted({r['FailFlags'] for x,r in between(d['MOTB'],start,dis)}),
                      dataflash_thrust_boost_samples=sum(bool(r['FailFlags']&1) for _,r in between(d['MOTB'],start,dis)))
        result['nominal_pass']=bool(0<lo-start<=60 and hi-lo>=30.999 and 0<dis-ld<=60 and len(values)>=300
                and all(9<=r['RelHomeAlt']<=11 for _,r in values) and len(land_df)==1 and len(disarm_df)==1
                and land_df[0]<=disarm_df[0] and all(v['max_internal_gap_s'] is not None and v['max_internal_gap_s']<=1 for v in telemetry.values())
                and not result['flight_errors'] and not d['ERR'] and not telem['bad_data_frames']
                and int((lab/'evidence'/f'{name}.exit').read_text())==0)
    return result,s,d


def raw_files(lab,names):
    paths=[]
    for n in names:
        root=lab/'runs'/n
        paths.extend(p for p in root.rglob('*') if p.is_file() and 'home' not in p.relative_to(root).parts)
        paths.extend((lab/'evidence').glob(n+'.*'))
    paths.extend(lab/'evidence'/n for n in ('e05-plan.md','e05-plan-amendment.md','e05-layout.json','e05-ground-gate.json'))
    for old in ('H00','H25','H50'):
        n=f'P02-E05-{old}-GROUND-r01'; root=lab/'runs'/n
        if n not in names and root.exists():
            paths.extend(p for p in root.rglob('*') if p.is_file() and 'home' not in p.relative_to(root).parts)
            paths.extend((lab/'evidence').glob(n+'.*'))
    return {p.relative_to(lab).as_posix():dict(bytes=p.stat().st_size,sha256=sha(p)) for p in sorted(set(paths))}


def plots(out,gate,runs):
    import matplotlib
    matplotlib.use('Agg');matplotlib.rcParams['svg.hashsalt']='p02-e05'
    import matplotlib.pyplot as plt
    from analyze_e04 import save_svg
    fig, axes=plt.subplots(1,2,layout='constrained',figsize=(11,4.2))
    hs=[r['declared_ground_msl_m'] for r in gate['sites']]
    w=[r['window'] for r in gate['sites']]
    axes[0].plot(hs,[r['air_density_kg_m3']['mean'] for r in w],'o-',label='Owned SITL aircraft state')
    axes[0].plot(hs,[r['predicted_density_at_truth_msl_kg_m3']['mean'] for r in w],'x--',label='Independent estimate at measured MSL')
    axes[0].set(xlabel='Virtual ground MSL (m)',ylabel='Density (kg/m³)');axes[0].legend(fontsize=8)
    for r,s,_ in runs:
        if 'hover_environment' not in r:continue
        left,right=r['hover_environment']['window_boot_s'];base=left-r['reach_s']
        end=r['independent_events']['T_land']
        pts=between(s['E05_MODEL'],base,end)
        axes[1].plot([x-base for x,_ in pts],[v['truth_above_model_ground_m'] for _,v in pts],label=r['site'])
    axes[1].set(xlabel='Boot time since takeoff request (s)',ylabel='Truth above each model ground (m)')
    if runs: axes[1].legend()
    else: axes[1].text(.5,.5,'No flight comparisons',ha='center',transform=axes[1].transAxes)
    save_svg(fig,out/'environment-comparison.svg');plt.close(fig)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('lab',type=Path);p.add_argument('output',type=Path)
    p.add_argument('revision');p.add_argument('--ground-gate-only',action='store_true');p.add_argument('--with-flights',action='store_true')
    a=p.parse_args();lab=a.lab.resolve(strict=True);out=a.output.resolve()
    if len(a.revision)!=2 or not a.revision.isascii() or not a.revision.isdecimal(): p.error('use a two-digit revision')
    if out.is_relative_to(lab/'runs'): p.error('refuse writing derived data under raw runs')
    t0=time.monotonic();gate=ground(lab,a.revision)
    if a.ground_gate_only:
        write_json(out,gate)
        if not gate['flight_gate_passed']: raise RuntimeError('Do not launch armed E05 comparisons: ground gate failed')
        return
    if a.with_flights and not gate['flight_gate_passed']: p.error('ground conditions did not clear flight gate')
    names=[r['run'] for r in gate['sites']]+([f'P02-E05-{s}-FLIGHT-r{a.revision}' for s in SITES] if a.with_flights else [])
    before=raw_files(lab,names)
    historical={k:json.loads((lab/'project/data/prototypes/p02-flight-sim'/k/'raw-manifest.json').read_text()) for k in ('e00-e02','e03','e04')}
    for h in historical.values(): verify_record(lab,h)
    out.mkdir();runs=[flight(lab,a.revision,k) for k in SITES] if a.with_flights else []
    report=dict(configuration_id=CONFIG,ground=gate,flights=[r for r,*_ in runs])
    attempts=[]
    for k in SITES:
        n=f'P02-E05-{k}-GROUND-r01'; root=lab/'runs'/n
        if not root.exists() or a.revision=='01': continue
        errors=[e['detail'] for e in csv_data(root/'events.csv') if e['event']=='error']
        attempts.append(dict(run=n,errors=errors,process=json.loads((root/'process-summary.json').read_text()),
             exit_code=int((lab/'evidence'/f'{n}.exit').read_text())))
    report['prior_ground_attempts']=attempts
    write_json(out/'summary.json',report);plots(out,gate,runs)
    with tempfile.TemporaryDirectory(prefix='e05-replay-',dir=lab) as t:
        new=Path(t)/'summary.json'
        write_json(new,dict(configuration_id=CONFIG,ground=ground(lab,a.revision),
            flights=[flight(lab,a.revision,k)[0] for k in SITES] if a.with_flights else [],prior_ground_attempts=attempts))
        if sha(new)!=sha(out/'summary.json'): raise ValueError('E05 replay differs')
    for h in historical.values(): verify_record(lab,h)
    if before!=raw_files(lab,names): raise ValueError('E05 originals changed')
    write_json(out/'raw-manifest.json',before)
    u=resource.getrusage(resource.RUSAGE_SELF)
    write_json(out/'analysis-audit.json',dict(files={k:len(v) for k,v in historical.items()}|{'e05':len(before)},
        raw_bytes=sum(x['bytes'] for x in before.values()),readonly_and_summary_byte_identical=True,
        runtime_s=time.monotonic()-t0,cpu_s=u.ru_utime+u.ru_stime,maximum_rss_kib=u.ru_maxrss))


if __name__=='__main__':main()
