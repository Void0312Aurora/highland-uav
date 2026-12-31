"""Read-only E02/E03/E04 input integrity and deterministic E04 replay."""
import argparse
import json
import math
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import time

from pymavlink.DFReader import DFReader_binary

from analyze_e04 import read_state, write_json
from audit_e03 import verify_record
from e03_wind import sha


def manifest(lab, names):
    paths=[]
    for name in names:
        run=lab/'runs'/name
        paths.extend(f for f in run.rglob('*') if f.is_file() and 'home' not in f.relative_to(run).parts)
        paths.extend((lab/'evidence').glob(name+'.*'))
    paths += [lab/'evidence'/n for n in ('e04-plan.md','e04-rc-layout.json','e04-n00.exit','e04-matrix.log',
                                        'e04-matrix.exit','e04-cleanup.log','e04-matrix-launch-error.log','e04-matrix-launch-error.exit')]
    return {f.relative_to(lab).as_posix():{'bytes':f.stat().st_size,'sha256':sha(f)} for f in sorted(set(paths)) if f.exists()}


def verify_older(lab):
    records={}
    public=lab/'project/data/prototypes/p02-flight-sim'
    for phase in ('e00-e02','e03'):
        records[phase]=json.loads((public/phase/'raw-manifest.json').read_text())
        verify_record(lab,records[phase])
    return records


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('lab',type=Path);p.add_argument('output',type=Path);p.add_argument('runs',nargs='+')
    a=p.parse_args();lab=a.lab.resolve(strict=True);out=a.output.resolve()
    before=manifest(lab,a.runs)
    older=verify_older(lab)
    wall=time.monotonic(); cpu=time.process_time()
    script=Path(__file__).with_name('analyze_e04.py')
    cmd=[sys.executable,str(script),str(lab)]
    subprocess.run([*cmd,str(out),*a.runs],check=True)
    with tempfile.TemporaryDirectory(prefix='p02-e04-replay-',dir=lab) as t:
        t=Path(t)
        subprocess.run([*cmd,str(t/'replay'),*a.runs,'--no-plot'],check=True)
        for name in ('summary.json','event-timeline.csv'):
            if sha(out/name)!=sha(t/'replay'/name):
                raise ValueError(f'E04 repeated output differs: {name}')
        # Also re-run the unmodified historical numerical analyzers.
        public=lab/'project/data/prototypes/p02-flight-sim'
        e02=[lab/'runs'/f'P02-E02-r0{i}' for i in (3,4,5)]
        e03=json.loads((public/'e03/summary.json').read_text())
        wind=[lab/'runs'/r['run'] for r in e03['run_results'] if r['run'].startswith('P02-E03-')]
        historical=(
            ('e00-e02','analyze_quad_smoke.py',[t/'nominal','--target-m','10',*e02],('summary.json',)),
            ('e03','analyze_e03.py',[t/'wind',*e02,*wind,'--no-plot'],('summary.json','comparison.csv')),
        )
        for phase,analyzer,args,files in historical:
            subprocess.run([sys.executable,str(script.with_name(analyzer)),*map(str,args)],check=True,stdout=subprocess.DEVNULL)
            for name in files:
                left=(public/phase/name).read_bytes()
                right=(args[0]/name).read_bytes()
                if name.endswith('.csv'):
                    # Git stores LF; the historical csv.writer emits CRLF. Only normalize CRLF.
                    left,right=(v.replace(b'\r\n',b'\n') for v in (left,right))
                if left!=right:
                    raise ValueError(f'Regressed historical analysis: {phase}/{name}')
        negative={}
        for name,rows in {
            'nonfinite': ['{"kind":"SIM_STATE","boot_ms":20,"rel_alt_m":NaN}'],
            'regression': ['{"kind":"SIM_STATE","boot_ms":20}', '{"kind":"SIM_STATE","boot_ms":10}'],
            'missing_clock': ['{"kind":"SIM_STATE"}'],
        }.items():
            q=t/(name+'.jsonl');q.write_text('\n'.join(rows)+'\n')
            try:
                read_state(q)
            except (KeyError,ValueError):
                negative[name]='rejected'
            else:
                raise ValueError(f'E04 corrupted input accepted: {name}')
    report=json.loads((out/'summary.json').read_text(encoding='utf-8'))
    independently={}
    for r in report['runs']:
        if 'hover' not in r:
            continue
        lo,hi=r['hover']['window_s']
        file=next((lab/'runs'/r['run']/'logs').glob('*.BIN'))
        reader=DFReader_binary(str(file),zero_time_base=True)
        square=[]
        while msg:=reader.recv_match(type='POS'):
            if math.ceil(lo*1e6-1e-4)<=msg.TimeUS<=math.floor(hi*1e6+1e-4):
                square.append((msg.RelHomeAlt-10)**2)
        rmse=math.sqrt(math.fsum(square)/len(square))
        v=r['hover']['dataflash_pos_alt_m']['rmse']
        independently[r['run']]={'samples':len(square),'pos_rms_to_10_m':rmse,'absolute_difference_m':abs(rmse-v)}
        if abs(rmse-v)>1e-12:
            raise ValueError('E04 independent DataFlash recomputation mismatch')
    for record in older.values():
        verify_record(lab,record)
    if before!=manifest(lab,a.runs):
        raise ValueError('E04 inputs modified or still changing during analysis')
    write_json(out/'raw-manifest.json',before)
    self_usage=resource.getrusage(resource.RUSAGE_SELF)
    child_usage=resource.getrusage(resource.RUSAGE_CHILDREN)
    write_json(out/'analysis-audit.json',{'source_files_verified':{k:len(v) for k,v in older.items()}|{'e04':len(before)},
               'historical_replay':{'e02_summary_byte_identical':True,'e03_summary_byte_identical':True,
                    'e03_comparison_csv_identical_with_crlf_normalized':True}, 'e04_raw_bytes':sum(x['bytes'] for x in before.values()), 'original_hashes_unchanged':True,
               'byte_identical':['summary.json','event-timeline.csv'], 'negative_state_streams':negative,
               'independent_dataflash_pos_rms':independently,'independent_rms_tolerance_m':1e-12,
               'resources':{'analysis_replay_and_checks_wall_s':time.monotonic()-wall,
                    'self_cpu_s':time.process_time()-cpu,'child_cpu_s':child_usage.ru_utime+child_usage.ru_stime,
                    'self_peak_rss_kib':self_usage.ru_maxrss,'largest_child_peak_rss_kib':child_usage.ru_maxrss}})


if __name__=='__main__':
    main()
