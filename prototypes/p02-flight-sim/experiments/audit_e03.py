#!/usr/bin/env python3
"""Re-run the E02/E03 analyses and verify immutable raw inputs and negative cases."""
import argparse
import csv
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from e03_wind import sha


def raw_hashes(lab):
    files={}
    for run in sorted((lab/'runs').glob('P02-E03-*')):
        for f in sorted(run.rglob('*')):
            if not f.is_file() or 'home' in f.relative_to(run).parts:
                continue
            key=f.relative_to(lab).as_posix()
            files[key]={'bytes':f.stat().st_size,'sha256':sha(f)}
    return files


def verify_record(lab, record):
    for k,v in record.items():
        f=lab/k
        if f.stat().st_size!=v['bytes'] or sha(f)!=v['sha256']:
            raise ValueError(f'raw file changed {k}')


def replay(script, args):
    subprocess.run([sys.executable,str(script),*map(str,args)],check=True,stdout=subprocess.DEVNULL)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('lab',type=Path)
    p.add_argument('results',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    lab=a.lab.resolve(strict=True)
    reference=lab/'project/data/prototypes/p02-flight-sim/e00-e02'
    raw_e02=[lab/'runs'/f'P02-E02-r{i:02}' for i in (3,4,5)]
    raw_orig=json.loads((reference/'raw-manifest.json').read_text())
    raw_e02_index={k:v for k,v in raw_orig.items() if k.split('/')[1] in [x.name for x in raw_e02]}
    if len(raw_e02_index)<30:
        raise RuntimeError('missing expected E02 manifest entries')
    verify_record(lab,raw_e02_index)
    before=raw_hashes(lab)
    if not before:
        raise RuntimeError('no E03 originals')
    summary=json.loads((a.results/'summary.json').read_text())
    run_names=[x['run'] for x in summary['run_results']]
    if len(run_names)!=10 or len(set(run_names))!=10:
        raise RuntimeError('expected exactly 3 historical and 7 matched runs')
    code=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix='e03-audit-',dir=lab) as tmp:
        tmp=Path(tmp)
        # Old analyzer must reproduce the already committed E02 numerical summary.
        replay(code/'analyze_quad_smoke.py',[tmp/'old','--target-m','10',*raw_e02])
        if sha(reference/'summary.json')!=sha(tmp/'old/summary.json'):
            raise RuntimeError('historical E02 summary no longer reproduces byte-for-byte')
        replay(code/'analyze_e03.py',[tmp/'new',*[lab/'runs'/n for n in run_names],'--no-plot'])
        for k in ('summary.json','comparison.csv'):
            if sha(a.results/k)!=sha(tmp/'new'/k):
                raise RuntimeError(f'E03 output differs on replay: {k}')
        real=lab/'runs'/'P02-E03-W00-r01'
        damaged=tmp/real.name; damaged.mkdir()
        for f in real.iterdir():
            if f.name!='fdm-wind.csv':
                (damaged/f.name).symlink_to(f,target_is_directory=f.is_dir())
        with (real/'fdm-wind.csv').open(newline='') as source:
            rows=list(csv.reader(source))
        rows[4][2]='nan'
        with (damaged/'fdm-wind.csv').open('w',newline='') as dest:
            csv.writer(dest).writerows(rows)
        ret=subprocess.run([sys.executable,str(code/'e03_gate.py'),str(damaged)],capture_output=True,text=True)
        if ret.returncode==0 or 'non-finite FDM samples' not in ret.stderr:
            raise RuntimeError('copied trace with NaN did not give the expected diagnostic')
    verify_record(lab,raw_e02_index)
    after=raw_hashes(lab)
    if before!=after:
        raise ValueError('E03 originals changed during analysis')

    # Independent arithmetic from published-summary evidence: directly reread POS for the fixed window.
    from pymavlink.DFReader import DFReader_binary
    recalc={}
    for run in summary['run_results']:
        r=lab/'runs'/run['run']; l,h=run['windows']['primary']['bounds_boot_s']
        reader=DFReader_binary(str(next((r/'logs').glob('*.BIN'))),zero_time_base=True)
        squared=[]
        while msg:=reader.recv_match(type='POS'):
            if l<=msg.TimeUS/1e6<=h:
                squared.append((msg.RelHomeAlt-10)**2)
        rmse=math.sqrt(math.fsum(squared)/len(squared))
        reported=run['windows']['primary']['estimate_alt_error_to_10_m']['rmse']
        if abs(rmse-reported)>1e-12:
            raise RuntimeError(f'{r.name} independent RMSE did not match')
        recalc[r.name]={'samples':len(squared),'rmse_m':rmse,'difference_m':abs(rmse-reported)}
    verify_record(lab,raw_e02_index)
    verify_record(lab,before)
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/'raw-manifest.json').write_text(json.dumps(before,indent=2)+'\n')
    (a.out/'analysis-audit.json').write_text(json.dumps({'e02_original_file_count':len(raw_e02_index),
        'e03_original_file_count':len(before),'original_hashes_unchanged':True,'historical_summary_identical':True,
        'e03_summary_and_csv_identical_on_replay':True,'nonfinite_fdm_copy_rejected':True,
        'independent_height_rmse':recalc},indent=2,allow_nan=False)+'\n')
    print(f'E02 unchanged ({len(raw_e02_index)} originals), E03 unchanged ({len(before)} originals), deterministic replay and NaN rejection confirmed')


if __name__=='__main__':
    main()
