#!/usr/bin/env python3
"""P02: index raw evidence and independently audit the E02 hover-error result."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile


def digest(path):
    with path.open('rb') as h:
        return hashlib.file_digest(h, 'sha256').hexdigest()


def index(lab):
    result = {}
    for run in sorted((lab / 'runs').glob('P02-*')):
        for f in sorted(run.rglob('*')):
            if not f.is_file() or 'home' in f.relative_to(run).parts:
                continue
            if f.name.endswith(('.BIN','.tlog','.raw')) or f.name in {
                'events.csv','network.json','mav.parm','observed-parameters.json',
                'listeners.txt','commands.json','process-summary.json','sitl-console.log','mavproxy-console.log',
            }:
                result[f.relative_to(lab).as_posix()] = {'bytes':f.stat().st_size,'sha256':digest(f)}
    return result


def compact_resources(r):
    with (r/'events.csv').open(newline='') as f:
        events = list(csv.DictReader(f))
    proc = json.loads((r/'process-summary.json').read_text())
    proc['first_heartbeat_and_position_wall_s'] = next(float(x['process_s']) for x in events if x['event']=='heartbeat_and_position')
    proc['prearm_ready_wall_s'] = next(float(x['process_s']) for x in events if x['event']=='prearm_ready')
    proc['parameter_lines'] = sum(1 for x in (r/'mav.parm').read_text().splitlines() if x.strip() and not x.lstrip().startswith('#'))
    net = json.loads((r/'network.json').read_text())
    proc['netns_interfaces'] = [x['ifname'] for x in net['links']]
    proc['netns_ipv4_routes'] = net['routes']
    text = (r/'mavproxy-console.log').read_text(errors='replace')
    proc['proxy_logger_drained'] = 'P02: MAVProxy log writer drained' in text
    return proc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lab', type=Path)
    parser.add_argument('--analysis', default='analysis')
    parser.add_argument('--e01', default='P02-E01-r03')
    parser.add_argument('runs', nargs='+')
    args = parser.parse_intermixed_args()
    lab = args.lab.resolve(strict=True)
    summary = lab / args.analysis / 'summary.json'
    out = lab / 'audit'
    out.mkdir(exist_ok=True)
    analyzer = Path(__file__).with_name('analyze_quad_smoke.py')
    runs = [lab/'runs'/r for r in args.runs]
    before = index(lab)
    actual = json.loads(summary.read_text())['independent_runs']
    by_name = {row['run']:row for row in actual}
    assert set(by_name) == set(args.runs)
    result = {'results': {}, 'resources': {r.name: compact_resources(r) for r in [lab/'runs'/args.e01, *runs]}}
    with tempfile.TemporaryDirectory(prefix='p02-repeat-', dir=lab) as tmp:
        d = Path(tmp)
        cmd = [sys.executable, str(analyzer), str(d/'replay'), '--target-m','10']
        subprocess.run(cmd+[str(r) for r in runs], check=True, stdout=subprocess.DEVNULL)
        result['identical_summary_and_csv_on_replay'] = all(digest(p)==digest(d/'replay'/p.name)
            for p in [summary, *(summary.parent/f'{r.name}-channels.csv' for r in runs)])
        assert result['identical_summary_and_csv_on_replay']
        broken = d/'without-hover-mark'; broken.mkdir()
        (broken/'logs').symlink_to(runs[0]/'logs', target_is_directory=True)
        text = (runs[0]/'events.csv').read_text().splitlines()
        (broken/'events.csv').write_text('\n'.join(x for x in text if not x.startswith('hover_start,'))+'\n')
        rejected = subprocess.run([sys.executable,str(analyzer),str(d/'broken-result'),'--target-m','10',str(broken)],
                                  capture_output=True, text=True)
        error = rejected.stderr.strip().splitlines()[-1] if rejected.stderr else ''
        assert rejected.returncode != 0 and "missing events {'hover_start'}" in error
        result['missing_hover_marker_test'] = {'exit':rejected.returncode,'reason':'missing hover_start in copied events'}

    for run in runs:
        x = by_name[run.name]
        phase = x['phase_boot_s_from_last_gpi']
        with (summary.parent/f'{run.name}-channels.csv').open(newline='') as f:
            values = [float(r['value']) for r in csv.DictReader(f)
                      if r['series']=='POS.RelHomeAlt' and phase['hover_start']<=float(r['time_boot_s'])<=phase['hover_end']]
        rmse = math.sqrt(math.fsum(pow(h-10.0,2) for h in values) / len(values))
        error = abs(rmse-x['est_pos_relhome_hover_m']['rmse'])
        assert error <= 1e-12 and len(values)==x['est_pos_relhome_hover_m']['samples']
        result['results'][run.name] = {'independent_sample_count':len(values),'independent_hover_rmse_m':rmse,'absolute_difference_m':error}
    after = index(lab)
    assert before == after
    result['original_files_unchanged'] = True
    (out/'analysis-audit.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    (out/'raw-manifest.json').write_text(json.dumps(before,indent=2)+'\n')
    print(f'Replay, missing-marker rejection, independent RMSE and {len(before)} unchanged original files verified')


if __name__ == '__main__':
    main()
