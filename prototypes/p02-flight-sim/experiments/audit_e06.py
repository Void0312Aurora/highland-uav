#!/usr/bin/env python3
"""Audit isolated E06 replay and known immutable HEI evidence; publish derived files only."""
import argparse
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

OUTPUTS=('summary.json','comparison.csv','convergence.csv','trajectories-native.csv')
HISTORY=('e00-e02','e03','e04','e04-batt-land','e05')
CORE=('plan.md','e06_model.py','e06_integrators.py','run_e06.py')


def read(p): return json.loads(p.read_text(encoding='utf-8'))


def write(p,value): p.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def record(p):
    with p.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
    return {'bytes':p.stat().st_size,'sha256':digest}


def verify(root, entries):
    for name, expected in entries.items():
        p=(root/name).resolve(strict=True)
        if not p.is_relative_to(root) or record(p)!=expected:
            raise ValueError(f'original differs from manifest: {name}')


def elapsed(s):
    seconds=0.
    for part in s.split(':'): seconds=seconds*60+float(part)
    return seconds


def resources(path):
    text=path.read_text(encoding='utf-8')
    def field(label): return re.search(r'^\s*'+re.escape(label)+r':\s*(\S+)',text,re.M)[1]
    if field('Exit status')!='0': raise ValueError(f'unsuccessful timed action: {path.name}')
    return {'wall_s':elapsed(field('Elapsed (wall clock) time (h:mm:ss or m:ss)')),
            'user_s':float(field('User time (seconds)')),'system_s':float(field('System time (seconds)')),
            'max_rss_kib':int(field('Maximum resident set size (kbytes)'))}


def isolated(links,routes,v6):
    if len(links)!=1 or links[0]['ifname']!='lo' or 'UP' in links[0]['flags'] or routes or v6:
        raise ValueError('expected only inactive loopback and no routes')


def timed(dest,label,*args):
    with (dest/f'{label}.log').open('w',encoding='utf-8') as f:
        subprocess.run(['/usr/bin/time','-v','-o',str(dest/f'{label}.time'),sys.executable,*map(str,args)],
                       check=True,stdout=f,stderr=subprocess.STDOUT,env={**os.environ,'LC_ALL':'C'})


def main():
    a=argparse.ArgumentParser(description=__doc__)
    for name in ('lab','run','code'): a.add_argument(name,type=Path)
    a=a.parse_args(); lab=a.lab.resolve(strict=True); run=a.run.resolve(strict=True); code=a.code.resolve(strict=True)
    if not run.is_relative_to(lab) or not code.is_relative_to(lab): raise ValueError('expected lab-owned inputs')
    manifests={name:read(lab/'project/data/prototypes/p02-flight-sim'/name/'raw-manifest.json') for name in HISTORY}
    for m in manifests.values(): verify(lab,m)
    nsnames=('network-links.json','network-routes.json','network-routes-v6.json')
    isolated(*(read(run/n) for n in nsnames))
    live=[json.loads(subprocess.check_output(cmd)) for cmd in (('ip','-j','link'),('ip','-j','route'),('ip','-j','-6','route'))]
    isolated(*live)
    core={n:record(code/n) for n in CORE}
    registered={Path(name).name:sha for sha,name in (line.split(maxsplit=1) for line in (run/'inputs.sha256').read_text().splitlines())}
    if any(registered.get(n)!=r['sha256'] for n,r in core.items()): raise ValueError('changed preregistered inputs')
    before={f'compute/{n}':record(run/'compute'/n) for n in OUTPUTS}
    summary=read(run/'compute/summary.json')
    if not summary['passed']: raise ValueError('initial execution did not pass the registered checks')
    audit=run/'audit'; audit.mkdir(); public=run/'public'
    write(audit/'network.json',dict(zip(nsnames,live)))
    timed(audit,'replay',code/'run_e06.py',audit/'replay')
    if any(record(audit/'replay'/n)!=before[f'compute/{n}'] for n in OUTPUTS):
        raise ValueError('replay differs for JSON or CSV')
    timed(audit,'tests','-m','unittest','discover','-v','-s',code,'-p','test_p02_e06.py')
    log=(audit/'tests.log').read_text(encoding='utf-8')
    count=int(re.search(r'^Ran (\d+) tests? in ',log,re.M)[1])
    if count!=13: raise ValueError('expected 13 standalone E06 regression tests')
    timed(audit,'plot',code/'plot_e06.py',run/'compute',public)
    for n in OUTPUTS[:-1]: shutil.copyfile(run/'compute'/n,public/n)
    verify(run,before); verify(code,core)
    for m in manifests.values(): verify(lab,m)
    raw={run.relative_to(lab).as_posix()+'/'+n:r for n,r in before.items()}
    for p in [*(run/n for n in (*nsnames,'inputs.sha256','compute.time','compute.log')),
              *(code/n for n in (*CORE,'plot_e06.py','audit_e06.py','test_p02_e06.py')),
              *(p for d in (audit,run/'audit-v1-failed') for p in d.rglob('*') if p.is_file())]:
        raw[p.relative_to(lab).as_posix()]=record(p)
    write(public/'raw-manifest.json',dict(sorted(raw.items())))
    write(public/'analysis-audit.json',{
        'id':'P02-E06-1DOF-v01','host':'HEI','python':platform.python_version(),'matplotlib':version('matplotlib'),
        'registered_inputs':core,'audit_sources':{n:record(code/n) for n in ('plot_e06.py','audit_e06.py','test_p02_e06.py')},
        'first_run_and_replay_isolated':{'loopback':'down','ipv4_routes':0,'ipv6_routes':0},
        'history_manifest_entries_before_and_after':{n:len(m) for n,m in manifests.items()},
        'originals_unchanged':True,'independent_process_byte_identical':{n:before[f'compute/{n}'] for n in OUTPUTS},
        'test_count':count,'tests':'pass (including sign inversion and corrupted analytic reference)',
        'resources':{'compute':resources(run/'compute.time'),**{n:resources(audit/f'{n}.time') for n in ('replay','tests','plot')}}})
    print(f'E06 deterministic replay and {count} tests passed; {sum(map(len,manifests.values()))} historical indexed files verified twice')


if __name__=='__main__': main()
