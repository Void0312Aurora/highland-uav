"""Reproduce the E04 dossier from immutable HEI run directories."""
import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
import statistics as stats

from pymavlink import mavutil
from pymavlink.DFReader import DFReader_binary

from e04_checks import classify, lag, validate_clock
from e04_fault import CASES, INPUTS, WINDOW

M = mavutil.mavlink
TIMED = {'SYSTEM_TIME','GLOBAL_POSITION_INT','ATTITUDE','RC_CHANNELS','GPS_RAW_INT','BATTERY_STATUS',
         'SIM_STATE','EKF_STATUS_REPORT','HEARTBEAT','EXTENDED_SYS_STATE','SYS_STATUS'}
DF = ['MODE','ERR','EV','ARM','POS','SIM','ATT','GPS','BAT','XKF4','PARM','CTUN','MSG']
POSITION_OK = M.EKF_POS_HORIZ_ABS | M.EKF_PRED_POS_HORIZ_ABS | M.EKF_VELOCITY_HORIZ


def write_json(path, data):
    with path.open('x',encoding='utf-8') as f:
        f.write(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)+'\n')


def csv_data(path):
    with path.open(newline='',encoding='utf-8') as f:
        return list(csv.DictReader(f))


def timeline(events):
    validate_clock(events)
    return {r['event']:int(r['boot_ms'])/1000 for r in events if r['boot_ms'] and r['event'] not in ('mode','dead_reckoning')}


def read_state(path):
    def invalid(val):
        raise ValueError(f'{path.name}: non-finite telemetry value {val}')
    data = defaultdict(list)
    last = -1
    with path.open(encoding='utf-8') as f:
        for line in f:
            r = json.loads(line,parse_constant=invalid)
            t = r['boot_ms']
            if t is None:
                continue  # No independent clock prior to first SYSTEM_TIME; not a measured zero.
            if not isinstance(t, int) or t < last:
                raise ValueError(f'{path.name}: non-integer or regressing boot timestamp')
            last = t
            data[r['kind']].append((t/1000,r))
    return data


def log_evidence(run):
    p = run/'telemetry.tlog'
    stream = mavutil.mavlink_connection(str(p),robust_parsing=True)
    series = defaultdict(list)
    acks = Counter()
    errors = 0
    t = None
    ack_items = []
    echoes = []
    writes = []
    try:
        while m := stream.recv_match():
            k = m.get_type()
            if k == 'BAD_DATA':
                errors += 1
                continue
            if k == 'PARAM_SET' and m.get_srcSystem() == 252:
                writes.append(dict(boot_s=t, param=str(m.param_id).rstrip('\0'), value=m.param_value, type=m.param_type))
            if (m.get_srcSystem(),m.get_srcComponent()) != (1,1):
                continue
            if k == 'SYSTEM_TIME':
                t = m.time_boot_ms/1000
            if t is not None and k in TIMED:
                series[k].append(t)
            if k == 'COMMAND_ACK':
                acks[f'{m.command}/{m.result}']+=1
                ack_items.append(dict(boot_s=t, command=m.command, result=m.result))
            if k == 'PARAM_VALUE' and str(m.param_id).rstrip('\0') in {x[0] for x in INPUTS.values()}:
                echoes.append(dict(boot_s=t,param=str(m.param_id).rstrip('\0'),value=m.param_value,type=m.param_type))
    finally:
        stream.close()
    return {'bytes':p.stat().st_size,'bad_data_frames':errors,'acks':dict(acks),'ack_events':ack_items,
            'fault_parameter_writes':writes,'fault_parameter_echoes':echoes}, series


def read_bin(run):
    bins = sorted((run/'logs').glob('*.BIN'))
    if not bins:
        return {}
    if len(bins) != 1:
        raise ValueError('Expected one DataFlash per clean run directory')
    reader = DFReader_binary(str(bins[0]),zero_time_base=True)
    data = defaultdict(list)
    while msg := reader.recv_match(type=DF):
        k = msg.get_type()
        data[k].append((msg.TimeUS/1e6,msg.to_dict()))
    return data


def between(rows, start, end):
    return [(t,x) for t,x in rows if start <= t <= end]


def changes(rows, value):
    out = []
    for t,x in rows:
        y = value(x)
        if not out or out[-1][1] != y:
            out.append([t,y])
    return out


def quality(times, start, end):
    t = [i for i in times if start <= i <= end]
    return dict(samples=len(t), average_hz=len(t)/(end-start),
                max_internal_gap_s=round(max(y-x for x,y in zip(t,t[1:])), 6) if len(t)>1 else None,
                uncovered_edges_s=[round(t[0]-start,6),round(end-t[-1],6)] if t else None)


def measures(values, target=None):
    if not values:
        return None
    if not all(map(math.isfinite,values)):
        raise ValueError('Non-finite analysis input')
    return dict(samples=len(values), min=min(values), max=max(values), mean=stats.fmean(values),
                rmse=math.sqrt(stats.fmean([(v-target)**2 for v in values])) if target is not None else None)


def valid_estimate_flags(s, when, field):
    # Latest source sample, not nearest/future; invalidate position across gaps.
    i=0
    candidates=s.get('EKF_STATUS_REPORT',[])
    for t,x in s.get(field,[]):
        while i+1<len(candidates) and candidates[i+1][0] <= t:
            i+=1
        if when[0] <= t <= when[1] and candidates:
            h,y=candidates[i]
            v=y['flags']
            if 0 <= t-h <= 1 and v & POSITION_OK == POSITION_OK and not v & M.EKF_CONST_POS_MODE:
                yield t,x


def stats_for_window(s, start, end, hover=False):
    when=(start,end)
    truth=between(s.get('SIM_STATE',[]),*when)
    valid=list(valid_estimate_flags(s,when,'GLOBAL_POSITION_INT'))
    attitude=between(s.get('ATTITUDE',[]),*when)
    ta={t:x for t,x in truth}
    deltas=[x['relative_alt']/1000-ta[t]['rel_alt_m'] for t,x in valid if t in ta]
    horiz=[]
    for t,x in valid:
        if t in ta:
            y=ta[t]
            horiz.append(6371000*math.hypot(math.radians(x['lat']*1e-7-y['lat_deg']),
                         math.radians(x['lon']*1e-7-y['lon_deg'])*math.cos(math.radians(10))))
    angular={}
    for axis in ('roll','pitch','yaw'):
        angular[axis+'_deg']={'truth':measures([math.degrees(x[axis+'_rad']) for t,x in truth]),
            'estimate':measures([math.degrees(x[axis]) for t,x in attitude]),
            'estimate_minus_truth':measures([math.degrees(math.remainder(x[axis]-ta[t][axis+'_rad'],2*math.pi))
                                              for t,x in attitude if t in ta],0)}
    return {'window_s':[start,end],'hover_target_m':10 if hover else None,
            'truth_alt_m':measures([x['rel_alt_m'] for t,x in truth], 10 if hover else None),
            'truth_radius_m':measures([x['radius_m'] for t,x in truth]),
            'estimate_alt_m_valid_horiz_flags':measures([x['relative_alt']/1000 for t,x in valid], 10 if hover else None),
            'estimate_position_samples_excluded':len(between(s.get('GLOBAL_POSITION_INT',[]),start,end))-len(valid),
            'cohort_alt_est_minus_truth_m':measures(deltas,0),'cohort_horiz_est_minus_truth_m':measures(horiz,0),
            'euler':angular}


def run_analysis(lab, path, case, *, batt_land=False):
    events=csv_data(path/'e04-events.csv')
    t=timeline(events)
    s=read_state(path/'e04-state.jsonl')
    d=read_bin(path)
    radio=(lab/'evidence'/f'{path.name}.log').read_text(encoding='utf-8')
    process=json.loads((path/'process-summary.json').read_text())
    completed='observed Online observations complete' in radio
    m,times=log_evidence(path)
    legacy={x['event']:x for x in csv_data(path/'events.csv')}
    raw={'boot_events':t,'case':case,'run':path.name,'process':process,'completed':completed}
    raw['errors']=[x['detail'] for k,x in legacy.items() if k in ('error','fallback_error')]
    mode_seq=[[x,r['ModeNum'],r['Rsn']] for x,r in d.get('MODE',[])]
    errors=[[x,r['Subsys'],r['ECode']] for x,r in d.get('ERR',[])]
    arm_seq=[[x,r['ArmState'],r['Forced'],r['Method']] for x,r in d.get('ARM',[])]
    raw.update(dataflash_modes=mode_seq,dataflash_errors=errors,dataflash_arm=arm_seq,
               dataflash_events=[[x,r['Id']] for x,r in d.get('EV',[])])
    ld=[x for x,r in d.get('EV',[]) if r['Id']==18 and abs(t.get('T_land',math.inf)-x)<=1.5]
    dis=[x for x,arm,forced,reason in arm_seq if not arm and not forced and reason in (13, 17, 28)
         and abs(t.get('T_disarm',math.inf)-x)<=1.5]
    terminal=bool(len(ld)==1 and len(dis)==1 and ld[0]<=dis[0] and 'T_stop' in t)
    raw['terminal_df_boot_s']={'land':ld[0] if len(ld)==1 else None,'auto_disarm':dis[0] if len(dis)==1 else None}
    scopes=[x for x in ('takeoff','hover_start','hover_end') if x in legacy and legacy[x]['last_position_boot_ms']]
    if len(scopes)==3:
        take,lo,hi=[int(legacy[x]['last_position_boot_ms'])/1000 for x in scopes]
        raw['hover']=stats_for_window(s,lo,hi,True)
        pos=[r['RelHomeAlt'] for x,r in between(d.get('POS',[]),lo,hi)]
        raw['hover']['dataflash_pos_alt_m']=measures(pos,10)
        raw['hover']['reach_time_boot_s']=lag(take,lo)
        raw['hover']['coverage_s']=lag(lo,hi)
        raw['telemetry']=m | {'bytes_per_wall_s':m['bytes']/process['duration_s'],
             'flight_streams':{k:quality(times[k],take,t.get('T_disarm',hi)) for k in sorted(TIMED)}}
        if not (hi-lo>=30.999 and 0<lo-take<=60 and pos and all(9<=v<=11 for v in pos)):
            raise ValueError(f'{path.name}: offline nominal flight gate failed')
    else:
        raw['telemetry']=m
    raw['tlog_link_survived_to_shutdown']=bool(times['SYSTEM_TIME'] and 'T_stop' in t and
                                              abs(times['SYSTEM_TIME'][-1]-t['T_stop'])<2)
    auto=None
    if 'T_action' in t:
        observed_mode=next(int(e['detail']) for e in events if e['event']=='T_action')
        match=[(x,reason) for x,mode,reason in mode_seq if mode==observed_mode and abs(x-t['T_action'])<1.5]
        if len(match)==1:
            raw['action_df_boot_s'],auto=match[0]
    protect={ 'F01':{5}, 'F02':{17,31}, 'F03':{6} }
    detect_match=[(x,sub) for x,sub,code in errors if sub in protect.get(case,set()) and code==1
                  and 'T_detect' in t and abs(x-t['T_detect'])<=1.5]
    raw['dataflash_detect']=[list(z) for z in detect_match]
    text=next((e['detail'] for e in events if e['event']=='T_detect'),None)
    raw['detection_text']=text
    raw['auto_mode_reason']=auto
    if detect_match and auto is not None:
        raw['detect_to_action_dataflash_s']=lag(detect_match[0][0],raw['action_df_boot_s'])
    confirmed=all(k in t for k in ('T_req','T_req_echo','T_input'))
    evidence=None
    if confirmed:
        lo,hi=t['T_req'],t.get('T_disarm',t['T_stop'])
        raw['fault_window']=stats_for_window(s,lo,hi)
        raw['event_intervals_s']={'request_to_echo':lag(t['T_req'],t['T_req_echo']),
             'request_to_input':lag(t['T_req'],t['T_input']),
             'input_to_detect':lag(t['T_input'],t.get('T_detect')),
             # T_action is the receive-side mode observation. DF mode time is separate.
             'detect_to_action_observed':lag(t.get('T_detect'),t.get('T_action')) if t.get('T_action',math.inf)>=t.get('T_detect',math.inf) else None,
             'action_to_land':lag(t.get('T_action'),t.get('T_land')),
             'land_to_disarm':lag(t.get('T_land'),t.get('T_disarm')),
             'disarm_to_stop':lag(t.get('T_disarm'),t.get('T_stop'))}
        raw['ekf_flag_transitions']=changes(between(s['EKF_STATUS_REPORT'],lo,hi),lambda r:r['flags'])
        flags_before=[x['flags'] for tm,x in s['EKF_STATUS_REPORT'] if lo-1<=tm<=lo]
        raw['ekf_pre_injection_flags']=flags_before[-1] if flags_before else None
        if not flags_before or flags_before[-1] & POSITION_OK != POSITION_OK or flags_before[-1] & M.EKF_CONST_POS_MODE:
            raise ValueError(f'{path.name}: no valid horizontal EKF flags at injection')
        raw['gps_fix_transitions']=changes(between(s['GPS_RAW_INT'],lo,hi),lambda r:r['fix_type'])
        if case=='F01':
            rows=between(s['RC_UDP_STATE'],t['T_input'],min(hi,t['T_input']+1))
            evidence={'samples':len(rows),'frame_times_ms':sorted({r['last_frame_ms'] for _,r in rows})}
            confirmed=(len(rows)>=2 and len(evidence['frame_times_ms'])==1 and
                       t['T_input']-evidence['frame_times_ms'][0]/1000>=0.2-1e-6)
        elif case=='F02':
            evidence={'dataflash_first_no_3d_fix_s':next((x for x,r in d.get('GPS',[]) if x>=lo and r['I']==0 and r['Status']<3),None),
                      'dataflash_xkf4_logged_test_ratios':{k:measures([r[k] for x,r in between(d.get('XKF4',[]),lo,hi)])
                                          for k in ('SP','SV','SM')},
                      'mavlink_ekf_report_fields':{k:measures([r[k] for x,r in between(s['EKF_STATUS_REPORT'],lo,hi)])
                              for k in ('velocity_variance','pos_horiz_variance','pos_vert_variance','compass_variance')},
                      'dead_reckoning_text':[e['detail'] for e in events if e['event']=='dead_reckoning']}
            confirmed=any(r['fix_type']<3 for _,r in between(s['GPS_RAW_INT'],lo,hi))
        elif case=='F03':
            b=[(x,r) for x,r in between(d.get('BAT',[]),lo,hi) if r['Inst']==0]
            first=next((x for x,r in b if r['Volt']<10.5),None)
            bd=[(x,r) for x,r in b if first is not None and first<=x<=t.get('T_detect',hi)]
            evidence={'first_dataflash_below_10p5_s':first,'monitored_v':measures([r['Volt'] for _,r in b]),
                      'monitored_amp':measures([r['Curr'] for _,r in b]),'used_mah':measures([r['CurrTot'] for _,r in b]),
                      'remaining_pct':measures([r['RemPct'] for _,r in b if r['RemPct']>=0]),
                      'all_logged_low_through_alert':bool(bd) and all(r['Volt']<10.5 for _,r in bd)}
            evidence['dataflash_low_alert_s']=next((x for x,r in d.get('MSG',[]) if x>=lo
                                  and r['Message'].startswith('Battery 1 is low')),None)
            low=evidence['dataflash_low_alert_s']
            evidence['dataflash_first_low_sample_to_alert_s']=lag(first,low)
            confirmed=first is not None and evidence['all_logged_low_through_alert']
    if confirmed:
        name,initial,value,kind=INPUTS[case]
        expected=[(name,value,kind),(name,initial,kind)] if 'clear_echo' in t else [(name,value,kind)]
        actual=[(x['param'],round(x['value'],5),x['type']) for x in m['fault_parameter_writes']]
        raw['fault_writes_match_registered_sequence']=actual==expected
        if actual and actual!=expected:
            raise ValueError(f'{path.name}: unexpected tlog input writes: {actual}')
    raw['input_evidence']=evidence
    raw['input_confirmed']=confirmed
    manual='manual_land' in t
    detected=text is not None and (bool(detect_match) or (case=='F03' and not batt_land))
    if batt_land:
        # DataFlash raw pack monitor must span the configured 10 s, allowing one logged sample step.
        low_interval=(evidence or {}).get('dataflash_first_low_sample_to_alert_s')
        recorded_low_samples=[x for x,r in d.get('BAT',[]) if r['Inst']==0 and
                              (evidence or {}).get('first_dataflash_below_10p5_s',math.inf) is not None and
                              (evidence or {}).get('first_dataflash_below_10p5_s',math.inf)<=x<=t.get('T_detect',-math.inf)]
        detected=detected and bool(low_interval is not None and 9.8<=low_interval<=10.5 and
                                   len(recorded_low_samples)>=2 and max(b-a for a,b in zip(recorded_low_samples,recorded_low_samples[1:]))<=.25)
        # Also rule out unlabelled/manual LAND sent via the experiment's one control link.
        manual = manual or any((x['boot_s'] is not None and x['boot_s']>=t.get('T_req',-math.inf)
                                 and x['command'] in (176,21)) for x in m['ack_events'])
    if confirmed and detected and lag(t['T_input'],t['T_detect'])>WINDOW[case]:
        detected=False
    raw['manual_land']=manual
    raw['verdict']=classify(case,completed,confirmed,detected,auto,manual,terminal,batt_land=batt_land)
    raw['terminal_valid']=terminal
    net=json.loads((path/'network.json').read_text())
    raw['network_isolated']= [y['ifname'] for y in net['links']]==['lo'] and not net['routes']
    return raw,events,s,d


def save_svg(fig, path):
    fig.savefig(path,metadata={'Date':None})
    # Strip generator trailing blanks; newlines still separate SVG path tokens.
    lines=path.read_text(encoding='utf-8').splitlines()
    path.write_text('\n'.join(line.rstrip() for line in lines)+'\n',encoding='utf-8')


def plot(out, runs):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    matplotlib.rcParams['svg.hashsalt']='p02-e04'
    faults=[(r,s) for r,_,s,_ in runs if r['case'].startswith('F') and 'T_input' in r['boot_events']]
    if faults:
        fig,axs=plt.subplots(len(faults),2,figsize=(12,3*len(faults)), squeeze=False,layout='constrained')
        for (r,s),(a,b) in zip(faults,axs):
            c=r['case'];t=r['boot_events'];base=t['T_input'];end=t.get('T_disarm',t['T_stop'])
            values=[(x-base,y['rel_alt_m']) for x,y in between(s['SIM_STATE'],base-4,end)]
            if values:
                a.plot(*zip(*values),label='SITL truth');a.axhline(10,color='0.7',ls=':',label='Hover target only')
            values=[(x-base,y['relative_alt']/1000) for x,y in valid_estimate_flags(s,(base-4,end),'GLOBAL_POSITION_INT')]
            # Scatter does not bridge invalid estimated intervals.
            if values:
                a.scatter(*zip(*values),s=4,label='Estimate (valid EKF position flags)')
            a.set(ylabel='Relative altitude (m)',title=f"{r['run']} / {r['verdict']}")
            k,field,ylabel={'F01':('RC_UDP_STATE','last_frame_ms','RC frame age (s)'),
              'F02':('GPS_RAW_INT','fix_type','Raw GNSS fix type'), 'F03':('BATTERY_STATUS','mv','Pack voltage (V)')}[c]
            rows=between(s[k],base-4,end)
            if rows:
                b.plot([x-base for x,y in rows],[x-y[field]/1000 if c=='F01' else y[field]/1000 if c=='F03' else y[field] for x,y in rows])
            if c=='F03':
                b.axhline(10.5,ls=':',color='0.5')
            b.set(ylabel=ylabel)
            for ax in (a,b):
                for tag,color in [('T_input','black'),('T_detect','tab:orange'),('T_action','tab:green'),('manual_land','tab:red')]:
                    if tag in t: ax.axvline(t[tag]-base,ls='--',lw=.8,color=color,label=tag)
                ax.set(xlabel='Independent boot time relative to observed input (s)')
                ax.legend(fontsize=7,loc='best')
        save_svg(fig,out/'fault-timelines.svg');plt.close(fig)
    fig, ax=plt.subplots(figsize=(9,4),layout='constrained')
    for r,_,s,_ in runs:
        if r['case'].startswith('F') or 'hover' not in r:
            continue
        lo,hi=r['hover']['window_s']
        series=between(s['SIM_STATE'],lo,hi)
        if series:
            ax.plot([x-lo for x,y in series],[y['rel_alt_m'] for x,y in series],label=r['run'])
    ax.axhline(10,color='0.5',ls=':',label='Target 10 m');ax.legend(fontsize=8)
    ax.set(xlabel='Time since hover window start (s)',ylabel='SITL truth relative altitude (m)')
    save_svg(fig,out/'clean-recovery.svg');plt.close(fig)


def timeline_csv(out, runs):
    with (out/'event-timeline.csv').open('x',encoding='utf-8',newline='') as f:
        keys=['run','event','boot_ms','wall_since_start_s','clock_age_ms','detail']
        w=csv.DictWriter(f,fieldnames=keys,lineterminator='\n');w.writeheader()
        for r,events,_,d in runs:
            rows=[dict(e) for e in events]
            for key,fmt in {
                'MODE': lambda x: f"mode={x['ModeNum']}; reason={x['Rsn']}",
                'ERR': lambda x: f"subsystem={x['Subsys']}; code={x['ECode']}",
                'ARM': lambda x: f"armed={x['ArmState']}; forced={x['Forced']}; method={x['Method']}",
                'EV': lambda x: f"id={x['Id']}" if x['Id'] in (11,17,18) else None,
            }.items():
                for x,val in d.get(key,[]):
                    if (detail:=fmt(val)) is not None:
                        rows.append(dict(event='DF_'+key,boot_ms=round(x*1000,3),detail=detail))
            for e in sorted(rows,key=lambda e:float(e['boot_ms'] or -1)):
                w.writerow({'run':r['run'],**e})

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('lab',type=Path);p.add_argument('out',type=Path);p.add_argument('runs',nargs='+')
    p.add_argument('--no-plot',action='store_true')
    a=p.parse_args()
    if a.out.resolve().is_relative_to((a.lab/'runs').resolve()):
        p.error('analysis cannot write under raw runs')
    a.out.mkdir(parents=True,exist_ok=False)
    runs=[]
    for name in a.runs:
        k=name.split('-')[2]
        if k not in CASES or not name.startswith(f'P02-E04-{k}-') or Path(name).name!=name:
            p.error(f'invalid run id: {name}')
        runs.append(run_analysis(a.lab,a.lab/'runs'/name,k))
    for index,(r,_,_,_) in enumerate(runs):
        if r['case'].startswith('R'):
            prior=next((x for x,_,_,_ in reversed(runs[:index]) if x['case']=='F'+r['case'][1:]),None)
            r['after_fault_run']=prior['run'] if prior else None
            r['paired_fault_confirmed']=prior['input_confirmed'] if prior else False
            # All runs use /usr/bin/time; this is elapsed start-of-next-run through readiness,
            # not a subtraction between boot clocks of different SITL instances.
            r['restart_to_ready_boot_s']=r['boot_events'].get('T_ready')
    write_json(a.out/'summary.json',{'runs':[x for x,_,_,_ in runs]})
    timeline_csv(a.out, runs)
    if not a.no_plot: plot(a.out,runs)


if __name__=='__main__':
    main()
