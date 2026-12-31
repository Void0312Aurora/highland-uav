#!/usr/bin/env python3
"""Offline, same-window E02/E03 wind comparison; source logs are never modified."""
import argparse
from bisect import bisect_left
from collections import Counter
import csv
import json
import math
from pathlib import Path
from statistics import mean, median, pstdev

STREAMS = {
    'POS': ('RelHomeAlt','Lat','Lng'),
    'SIM': ('Alt','Roll','Pitch','Yaw'),
    'SIM2': ('PN','PE','PD','ASpdU','UFC'),
    'CTUN': ('DAlt','Alt'),
    'ANG': ('DesRoll','Roll','DesPitch','Pitch','DesYaw','Yaw'),
    'PSCN': ('TPN','PN'), 'PSCE': ('TPE','PE'),
    'RCOU': ('C1','C2','C3','C4'),
    'MOTB': ('ThLimit','ThrAvMx','ThrOut','FailFlags'),
}


def stats(values):
    values = list(values)
    if not values or not all(map(math.isfinite,values)):
        raise ValueError('missing or non-finite samples in metric')
    return {'n':len(values),'mean':mean(values),'rmse':math.sqrt(mean(x*x for x in values)),
            'max_abs':max(map(abs,values)),'std_population':pstdev(values),'min':min(values),'max':max(values)}


def as_signed_angle(value):
    return (value+180)%360-180


def coverage(samples, bounds):
    start,end = bounds
    subset = [r for r in samples if start <= r[0] <= end]
    if len(subset)<2:
        raise ValueError(f'missing samples for window {bounds}')
    times = [r[0] for r in subset]
    if not all(b>a for a,b in zip(times,times[1:])):
        raise ValueError('duplicate or reversed timestamp within required window')
    if not all(all(map(math.isfinite,r)) for r in subset):
        raise ValueError('non-finite sample within required window')
    gap = max(times[0]-start,end-times[-1],*(b-a for a,b in zip(times,times[1:])))
    if gap>1:
        raise ValueError(f'window not covered; max gap {gap:.3f}s')
    return subset, {'samples':len(times),'max_gap_s':gap,'sample_hz':(len(times)-1)/(times[-1]-times[0])}


def interpolate(samples, t, max_gap=.25):
    index=bisect_left(samples,t,key=lambda x:x[0])
    if index<len(samples) and samples[index][0]==t:
        return samples[index][1]
    if index==0 or index==len(samples):
        return None
    a,b=samples[index-1],samples[index]
    if b[0]-a[0]>max_gap:
        return None
    return a[1]+(b[1]-a[1])*(t-a[0])/(b[0]-a[0])


def extract(path):
    from pymavlink.DFReader import DFReader_binary
    logs=list((path/'logs').glob('*.BIN'))
    if len(logs)!=1:
        raise ValueError(f'{path.name}: expected exactly one DataFlash BIN')
    data={k:[] for k in STREAMS}
    events={k:[] for k in ('MODE','ERR','EV','MSG')}
    reader=DFReader_binary(str(logs[0]),zero_time_base=True)
    while m:=reader.recv_match(type=[*data,*events]):
        k=m.get_type()
        if k in data:
            data[k].append((m.TimeUS/1e6,*(getattr(m,x) for x in STREAMS[k])))
        elif k=='MODE':
            events[k].append([m.TimeUS/1e6,m.ModeNum,m.Rsn])
        elif k=='ERR':
            events[k].append([m.TimeUS/1e6,m.Subsys,m.ECode])
        elif k=='EV':
            events[k].append([m.TimeUS/1e6,m.Id])
        else:
            events[k].append([m.TimeUS/1e6,m.Message])
    return data,events,logs[0]


def get_offsets(data, takeoff):
    ground = (takeoff-1.5,takeoff-.2)
    def baseline(k, idx):
        sub,_=coverage(data[k],ground)
        return median(x[idx] for x in sub)
    return {'truth_alt_m':baseline('SIM',1),'est_lat_deg':baseline('POS',2),'est_lon_deg':baseline('POS',3),
            'truth_n_m':baseline('SIM2',1),'truth_e_m':baseline('SIM2',2)}


def horizontal(rows):
    n=[r[1] for r in rows]; e=[r[2] for r in rows]
    return {'north_along_wind_m':stats(n),'east_cross_wind_m':stats(e),
            'from_start_radial_m':stats(math.hypot(x,y) for x,y in zip(n,e)),
            'window_delta_n_e_m':[n[-1]-n[0],e[-1]-e[0]],'window_final_n_e_m':[n[-1],e[-1]]}


def band_changes(pos, bounds):
    rows,_=coverage(pos,bounds)
    out=[]; current=None
    for time,alt,*_ in rows:
        if not 9<=alt<=11:
            if current is None:
                current={'exit_boot_s':time,'reenter_boot_s':None,'min_m':alt,'max_m':alt}
            current['min_m']=min(current['min_m'],alt); current['max_m']=max(current['max_m'],alt)
        elif current is not None:
            current['reenter_boot_s']=time; current['observed_duration_s']=time-current['exit_boot_s']
            out.append(current); current=None
    if current is not None:
        current['observed_duration_s']=bounds[1]-current['exit_boot_s']; out.append(current)
    return out


def compare_run(run):
    from analyze_quad_smoke import load_event_times
    from e03_gate import audit_case, sample_fdm
    from e03_wind import read_params

    mode='E02-reference' if run.name.startswith('P02-E02-') else 'E03'
    e=load_event_times(run)
    data, events, log=extract(run)
    t0,t1=e['takeoff'],e['disarmed']
    h0,h1=e['hover_start'],e['hover_end']
    bounds={'flight':(t0,t1),'primary':(h0,h1),'late':(t0+20,t0+30)}
    offset=get_offsets(data,t0)
    gps_scale=math.pi/180*6378137
    coslat=math.cos(math.radians(offset['est_lat_deg']))
    nt=[(t,(lat-offset['est_lat_deg'])*gps_scale,(lon-offset['est_lon_deg'])*gps_scale*coslat)
        for t,h,lat,lon in data['POS']]
    truth_h=[(r[0],r[1]-offset['truth_alt_m']) for r in data['SIM']]
    truth_xy=[(r[0],r[1]-offset['truth_n_m'],r[2]-offset['truth_e_m']) for r in data['SIM2']]
    fdm=None
    case=None
    if mode=='E03':
        case=audit_case(run)
        fdm=[(r[0]/1e6,*r[2:]) for r in sample_fdm(run)]
    params=read_params(run/'mav.parm')
    lo,hi=params['MOT_PWM_MIN'],params['MOT_PWM_MAX']
    if not (0<lo<hi) or any(params[f'SERVO{i}_FUNCTION']!=32+i for i in range(1,5)):
        raise ValueError('PWM bounds or motor channel mapping not verified')
    windows={}
    for label,window in bounds.items():
        selected={}; quality={}
        for k,rows in data.items():
            selected[k],quality[k]=coverage(rows,window)
        for k,rows in [('estimate_ne',nt),('truth_ne',truth_xy),('truth_alt',truth_h)]:
            selected[k],_=coverage(rows,window)
        v=selected
        estimated=v['POS']; truth=v['truth_alt']
        matched=[z-h for t,z,*_ in estimated if (h:=interpolate(truth_h,t)) is not None]
        if len(matched)<len(estimated)-2:
            raise ValueError('insufficient time-aligned estimate/truth altitude pairs')
        win={'bounds_boot_s':window,'quality':quality,
            'estimate_alt_error_to_10_m':stats(r[1]-10 for r in estimated),
            'truth_alt_error_to_10_m':stats(z-10 for t,z in truth),
            'estimate_minus_truth_alt_m':stats(matched),
            'ctun_estimate_minus_dynamic_target_m':stats(r[2]-r[1] for r in v['CTUN']),
            'horizontal_estimate':horizontal(v['estimate_ne']),'horizontal_truth':horizontal(v['truth_ne']),
            'controller_horizontal_estimate_minus_target_m':{axis:stats(r[2]-r[1] for r in v[key])
                for axis,key in (('north','PSCN'),('east','PSCE'))},
            'attitude':{},'motor_pwm':{},'motor_motb':{},
            'sim2_achieved_speedup':stats(r[4] for r in v['SIM2']),
            'sim2_uart_full_counter_delta':v['SIM2'][-1][5]-v['SIM2'][0][5]}
        for name,i,j in [('roll',1,2),('pitch',3,3),('yaw',5,4)]:
            sim_angle=[(r[0],r[j]) for r in data['SIM']]
            # Unwrap before interpolating truth; report yaw differences wrapped.
            if name=='yaw':
                unwrap=[]
                for t,a in sim_angle:
                    unwrap.append((t,unwrap[-1][1]+as_signed_angle(a-unwrap[-1][1]) if unwrap else a))
                sim_angle=unwrap
            d1=[as_signed_angle(r[i+1]-r[i]) for r in v['ANG']]
            d2=[as_signed_angle(r[i+1]-q) for r in v['ANG'] if (q:=interpolate(sim_angle,r[0])) is not None]
            win['attitude'][name]={'command_deg':stats(as_signed_angle(r[i]) for r in v['ANG']),
                'estimated_deg':stats(as_signed_angle(r[i+1]) for r in v['ANG']),
                'truth_deg':stats(as_signed_angle(r[j]) for r in v['SIM']),
                'estimate_minus_command_deg':stats(d1),'estimate_minus_truth_deg':stats(d2)}
        for j in range(1,5):
            col=[r[j] for r in v['RCOU']]
            win['motor_pwm'][f'C{j}']={'stats_us':stats(col),'at_or_below_pwm_min':sum(x<=lo for x in col),
                'at_or_above_pwm_max':sum(x>=hi for x in col),'configured_pwm_range_us':[lo,hi],
                'min_observed_margin_to_high_endpoint_us':hi-max(col)}
        win['motor_motb']={'thlimit':stats(r[1] for r in v['MOTB']),
            'average_attitude_preserving_throttle_ceiling':stats(r[2] for r in v['MOTB']),
            'throut':stats(r[3] for r in v['MOTB']),'motor_failed_bit_samples':sum(bool(int(r[4])&1) for r in v['MOTB']),
            'fail_flags_counts':dict(sorted(Counter(str(int(r[4])) for r in v['MOTB']).items()))}
        if fdm:
            observed,quality['FDM_wind']=coverage(fdm,window)
            win['fdm_truth_wind_n_e_d_mps']={axis:stats(r[j] for r in observed) for j,axis in enumerate(('north','east','down'),1)}
            win['fdm_truth_agl_m']=stats(r[4] for r in observed)
        else:
            win['fdm_truth_wind_n_e_d_mps']=None
        windows[label]=win
    if any(events['ERR']) or windows['flight']['motor_motb']['motor_failed_bit_samples']:
        # Keep and report the record; this flag must be reviewed before crediting a run.
        needs_error_review=True
    else:
        needs_error_review=False
    excursions=band_changes(data['POS'],bounds['primary'])
    result={'run':run.name,'comparison_group':run.name.split('-')[2] if case else 'historical_E02',
            'set_wind_mps':case['config']['speed_mps'] if case else 0,
            'phase_boot_s':e,'enter_9_11_s':h0-t0,'land_to_auto_disarm_s':t1-e['land'],
            'height_band_excursions_primary':excursions,'windows':windows,'events':events,
            'needs_error_review':needs_error_review,'exposure_check':case,
            'raw_bytes':{'bin':log.stat().st_size,'tlog':(run/'telemetry.tlog').stat().st_size},
            'flight_clock_s':t1-t0,
            'log_growth':{'dataflash_record_s':data['SIM2'][-1][0]-data['SIM2'][0][0],
                'dataflash_bytes_per_sim_s':log.stat().st_size/(data['SIM2'][-1][0]-data['SIM2'][0][0]),
                'tlog_bytes_per_wall_s_run_including_startup':
                (run/'telemetry.tlog').stat().st_size/json.loads((run/'process-summary.json').read_text())['duration_s']}}
    return result, {'estimated_h':[(r[0],r[1]) for r in data['POS']], 'truth_h':truth_h,
                    'estimate_ne':nt,'truth_ne':truth_xy, 'estimated_attitude':[(r[0],r[2],r[4]) for r in data['ANG']],
                    'truth_attitude':[(r[0],r[2],r[3]) for r in data['SIM']], 'fdm':fdm or [], 'pwm':data['RCOU']}


METRICS = {
    'height_est_error_rmse_m':('estimate_alt_error_to_10_m','rmse'),
    'height_truth_error_rmse_m':('truth_alt_error_to_10_m','rmse'),
    'height_est_truth_rmse_m':('estimate_minus_truth_alt_m','rmse'),
    'ctun_tracking_rmse_m':('ctun_estimate_minus_dynamic_target_m','rmse'),
    'estimated_horizontal_peak_m':('horizontal_estimate','from_start_radial_m','max_abs'),
    'truth_horizontal_peak_m':('horizontal_truth','from_start_radial_m','max_abs'),
    'truth_along_wind_mean_m':('horizontal_truth','north_along_wind_m','mean'),
    'truth_cross_wind_mean_m':('horizontal_truth','east_cross_wind_m','mean'),
    'roll_est_peak_deg':('attitude','roll','estimated_deg','max_abs'),
    'pitch_est_peak_deg':('attitude','pitch','estimated_deg','max_abs'),
    'pitch_truth_mean_deg':('attitude','pitch','truth_deg','mean'),
}


def aggregate(rows):
    out={}
    for run in rows:
        out.setdefault(run['comparison_group'],[]).append(run)
    all_cases={}
    for group,members in out.items():
        by_window={}
        for win in ('flight','primary','late'):
            window={}
            for metric,keys in METRICS.items():
                vals=[]
                for r in members:
                    v=r['windows'][win]
                    for k in keys:
                        v=v[k]
                    vals.append(v)
                window[metric]={'n':len(vals),'mean':mean(vals),'range':max(vals)-min(vals),
                                'std_population':pstdev(vals) if len(vals)>1 else None}
            by_window[win]=window
        all_cases[group]={'n':len(members),'windows':by_window}
    return all_cases


def output_plot(out,runs,tracks):
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    fig,axes=plt.subplots(5,1,figsize=(11,11.5),sharex=True,layout='constrained')
    colors={'W00':'#2166ac','W02':'#058161','W04':'#bc5727','historical_E02':'#697387'}
    used=set()
    for run,tr in zip(runs,tracks):
        group=run['comparison_group']; color=colors[group]; t0=run['phase_boot_s']['takeoff']
        until=run['phase_boot_s']['disarmed']
        label=group if group not in used else None
        used.add(group)
        hover=run['phase_boot_s']['hover_start']-t0
        for ax,(key,j) in zip(axes,[('truth_h',1),('truth_ne',1),('truth_ne',2),('truth_attitude',2),('fdm',1)]):
            values=[(r[0]-t0,r[j]) for r in tr[key] if t0<=r[0]<=until]
            if values:
                x,y=zip(*values); ax.plot(x,y,color=color,lw=1.1,alpha=.77,label=label)
            if key=='truth_h' and group=='W00':
                ax.axvline(hover,color=color,alpha=.25)
                ax.axvline(run['phase_boot_s']['hover_end']-t0,color=color,alpha=.25)
    axes[0].axhline(10,color='#2b2d39',ls='--',lw=.8,label='10 m command')
    axes[0].legend(ncols=3,fontsize=8)
    labels=['Truth AGL rel. datum (m)','Truth N (+ downwind) (m)','Truth E (m)','Truth pitch (deg)','FDM wind N (m/s)']
    axes[0].set_title('P02-E03 | matched profile: no altitude decay | synthetic QUAD/PLUS SITL')
    for a,l in zip(axes,labels):
        a.axvspan(20,30,color='#c8d1db',alpha=.30,lw=0)
        a.set_ylabel(l); a.grid(alpha=.25)
    axes[-1].set_xlabel('Seconds after takeoff command (simulation boot clock)')
    fig.savefig(out/'wind-comparison.png',dpi=135)
    plt.close(fig)

    fig, axes=plt.subplots(4,1,figsize=(10.5,9),sharex=True,layout='constrained')
    used.clear()
    for run,tr in zip(runs,tracks):
        group=run['comparison_group']; color=colors[group]; e=run['phase_boot_s']
        label=group if group not in used else None
        used.add(group)
        for axis,(key,col,bias) in zip(axes,[('estimated_h',1,10),('estimated_attitude',1,0),
                                          ('estimated_attitude',2,0),('pwm',0,0)]):
            rr=[r for r in tr[key] if e['takeoff']<=r[0]<=e['disarmed']]
            xx=[r[0]-e['takeoff'] for r in rr]
            if key=='pwm':
                axis.plot(xx,[max(r[1:]) for r in rr],color=color,alpha=.7,lw=1.1,label=label)
                axis.plot(xx,[min(r[1:]) for r in rr],color=color,alpha=.65,lw=.9,ls=':')
            else:
                axis.plot(xx,[r[col]-bias for r in rr],color=color,alpha=.75,lw=1.1,label=label)
    axes[0].legend(ncols=3,fontsize=8)
    axes[0].set_title('P02-E03 | estimated state and virtual motor outputs')
    axes[-1].axhline(2000,color='#292934',ls='--',lw=.8,label='PWM endpoint')
    axes[-1].set_ylim(950,2040)
    for a,l in zip(axes,['Estimated height - 10 m (m)','Estimated roll (deg)','Estimated pitch (deg)','PWM min/max (us)']):
        a.axvspan(20,30,color='#c8d1db',alpha=.30,lw=0); a.set_ylabel(l); a.grid(alpha=.25)
    axes[-1].set_xlabel('Seconds after takeoff command (simulation boot clock)')
    fig.savefig(out/'wind-outputs.png',dpi=135)
    plt.close(fig)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('runs',nargs='+',type=Path)
    p.add_argument('--no-plot',action='store_true')
    a=p.parse_args()
    out=a.output.resolve()
    if any(out.is_relative_to(r.resolve()) for r in a.runs):
        p.error('analysis must not write within an original run')
    rows=[]; tracks=[]
    for r in a.runs:
        row,track=compare_run(r)
        rows.append(row); tracks.append(track)
    result={'scope':'P02-E03; software only; historical default profile reported separately',
            'units':{'altitude_and_position':'m','attitude':'deg','pwm':'us','phase_markers':'simulation boot s'},
            'run_results':rows,'groups':aggregate(rows)}
    out.mkdir(parents=True,exist_ok=True)
    (out/'summary.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    with (out/'comparison.csv').open('w',newline='') as f:
        w=csv.writer(f); w.writerow(['run','group','window',*METRICS])
        for row in rows:
            for name,window in row['windows'].items():
                values=[]
                for keys in METRICS.values():
                    v=window
                    for k in keys:
                        v=v[k]
                    values.append(v)
                w.writerow([row['run'],row['comparison_group'],name,*values])
    if not a.no_plot:
        output_plot(out,rows,tracks)
    print(f'{len(rows)} records analyzed: '+', '.join(f'{k}={v["n"]}' for k,v in result['groups'].items()))


if __name__=='__main__':
    main()
