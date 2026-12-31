"""Analyze only the authorized battery candidate matrix; never reclassify historical F03."""
import argparse
import json
from pathlib import Path
import resource
import tempfile
import time

from analyze_e04 import csv_data, plot, run_analysis, timeline_csv, write_json
from audit_e03 import verify_record
from e03_wind import read_params, sha
from e04_fault import BATT_ACTION, BATT_CONFIG, BASE_CONFIG, compare_parameters


def analyze(lab, names):
    ref = read_params(lab/'runs/P02-E02-r03/mav.parm')
    rows = []
    for case,name in zip(('N00','F03','R00'),names,strict=False):
        path=lab/'runs'/name
        candidate=case!='R00'
        config=json.loads((path/'e04-batt-config.json').read_text())
        obs=read_params(path/'mav.parm')
        compare_parameters(obs,ref,candidate)
        expected={BATT_ACTION:[0,1]} if candidate else {}
        if (config['snapshot_sha256']!=sha(path/'mav.parm') or config['differences_from_default']!=expected
                or config['configuration_id']!=(BATT_CONFIG if candidate else BASE_CONFIG)):
            raise ValueError('Independent battery configuration audit did not match')
        data=run_analysis(lab,path,case,batt_land=case=='F03')
        result=data[0]
        if result['verdict']=='nominal_pass':
            events={x['event']:x for x in csv_data(path/'events.csv')}
            land=int(events['land']['last_position_boot_ms'])/1000
            ds=result['boot_events']['T_disarm']-land
            h=result['hover']; lo,hi=h['window_s']; gap=result['telemetry']['flight_streams']['GLOBAL_POSITION_INT']['max_internal_gap_s']
            if not (hi-lo>=30.999 and 0<ds<=60 and gap is not None and gap<=1 and
                    h['dataflash_pos_alt_m']['samples']>=300 and not result['dataflash_errors'] and
                    result['network_isolated'] and result['tlog_link_survived_to_shutdown'] and
                    result['telemetry']['bad_data_frames']==0):
                raise ValueError('Candidate nominal precondition failed')
        result['configuration']=config
        rows.append(data)
    return rows


def snapshot(lab, names):
    paths=[]
    for name in names:
        base=lab/'runs'/name
        paths.extend(p for p in base.rglob('*') if p.is_file() and 'home' not in p.relative_to(base).parts)
        paths.extend((lab/'evidence').glob(name+'.*'))
    paths.extend((lab/'evidence').glob('e04-batt-land-plan.md'))
    return {p.relative_to(lab).as_posix():{'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(paths)}


def produce(lab, out, names, no_plot=False):
    rows=analyze(lab,names)
    out.mkdir()
    completed=len(rows)==3 and all(r['verdict']==v for (r,*_),v in zip(rows,('nominal_pass','automatic_protection','nominal_pass')))
    earlier=json.loads((lab/'project/data/prototypes/p02-flight-sim/e04/summary.json').read_text())
    old=next(r for r in earlier['runs'] if r['case']=='F03')
    write_json(out/'summary.json',dict(configuration_id=BATT_CONFIG,passed=completed,
               prior_default_f03={k:old[k] for k in ('run','verdict','input_evidence','boot_events','auto_mode_reason','manual_land')},
               runs=[r for r,*_ in rows]))
    timeline_csv(out,rows)
    if not no_plot: plot(out,rows)
    return completed


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('lab',type=Path);p.add_argument('out',type=Path);p.add_argument('revision')
    p.add_argument('--nominal-gate',action='store_true');a=p.parse_args()
    if len(a.revision)!=2 or not a.revision.isascii() or not a.revision.isdecimal(): p.error('use a two-digit revision')
    lab=a.lab.resolve(strict=True); out=a.out.resolve()
    if out.is_relative_to(lab/'runs'): p.error('refuse writing in raw tree')
    names=[f'P02-E04-BATT-LAND-{c}-r{a.revision}' for c in ('N00','F03','R00')]
    if a.nominal_gate:
        r=analyze(lab,names[:1])[0][0]
        if r['verdict']!='nominal_pass': raise RuntimeError('N00 did not clear candidate gate')
        write_json(out,r); return
    begin=time.monotonic(); before=snapshot(lab,names)
    older={k:json.loads((lab/'project/data/prototypes/p02-flight-sim'/k/'raw-manifest.json').read_text()) for k in ('e00-e02','e03','e04')}
    for record in older.values(): verify_record(lab,record)
    passed=produce(lab,out,names)
    with tempfile.TemporaryDirectory(dir=lab,prefix='batt-replay-') as t:
        dest=Path(t)/'replay'; produce(lab,dest,names,True)
        for f in ('summary.json','event-timeline.csv'):
            if sha(dest/f)!=sha(out/f): raise RuntimeError(f'Non-deterministic {f}')
    for record in older.values(): verify_record(lab,record)
    if snapshot(lab,names)!=before: raise RuntimeError('originals changed')
    write_json(out/'raw-manifest.json',before)
    u=resource.getrusage(resource.RUSAGE_SELF)
    write_json(out/'analysis-audit.json',dict(passed=passed,deterministic=['summary.json','event-timeline.csv'],
               source_count={k:len(v) for k,v in older.items()}|{'e04-batt-land':len(before)},
               candidate_raw_bytes=sum(x['bytes'] for x in before.values()), wall_s=time.monotonic()-begin,
               cpu_s=u.ru_utime+u.ru_stime,max_rss_kib=u.ru_maxrss))


if __name__=='__main__':main()
