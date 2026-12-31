#!/usr/bin/env python3
"""P02-E03: pinned local wind profile, parameter audit, read-only FDM observation."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import shlex
import struct
import subprocess
import tempfile

BIN_SHA = '9d606d8a3a1f70edee357304a22afb1449ccd4a26229f4b0f53abb0ccac3da02'
DEFAULTS_SHA = '5e01345b45d1c6190b28bece5638bbdd4cf1cce35e05bbbf480ab24d2b51aa0e'
SOURCE = 'fb773567896014da007bca58358704d4a0d8516f'
PROFILE = {'SIM_WIND_T': 1, 'SIM_WIND_DIR': 180, 'SIM_WIND_DIR_Z': 0, 'SIM_WIND_TURB': 0,
           'SIM_WIND_TC': 5, 'SIM_WIND_T_ALT': 60, 'SIM_WIND_T_COEF': .01}
SPEEDS = (0, 2, 4)
TOLERANCE = 0.08  # m/s per axis, planned exposure-verification tolerance, not a flight criterion
E02_COUNT = 1370


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read_params(path):
    out = {}
    for line in path.read_text().splitlines():
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        name, raw = line.replace(',', ' ').split()
        value = float(raw)
        if not math.isfinite(value) or name in out:
            raise ValueError(f'invalid or duplicate parameter: {name}')
        out[name] = value
    return out


def check_snapshot(reference, observed, speed):
    if len(reference) != E02_COUNT or reference.keys() != observed.keys():
        raise ValueError('full snapshot parameter set differs from pinned E02 reference')
    expected = reference | {'SIM_WIND_T': 1, 'SIM_WIND_SPD': speed}
    bad = {k: (v, observed[k]) for k, v in expected.items() if observed[k] != v}
    if bad:
        raise ValueError(f'unexpected mismatch in full prearm snapshot: {bad}')
    return {k: [reference[k], observed[k]] for k in reference if reference[k] != observed[k]}


def resolve_layout(src, out):
    """Compute offsets from the existing build's headers/flags; never rebuild firmware."""
    src = src.resolve(strict=True)
    fw = src/'build/sitl/bin/arducopter'
    if sha(fw) != BIN_SHA or sha(src/'Tools/autotest/default_params/copter.parm') != DEFAULTS_SHA:
        raise RuntimeError('binary/defaults do not match E02')
    head = subprocess.check_output(['git','-C',src,'rev-parse','HEAD'], text=True).strip()
    if head != SOURCE:
        raise RuntimeError('source does not match pinned E02 revision')
    entry = next(c for c in json.loads((src/'build/sitl/compile_commands.json').read_text())
                 if c['file'].endswith('/libraries/SITL/SIM_Aircraft.cpp'))
    command = entry.get('arguments') or shlex.split(entry['command'])
    # Keep exactly the compile flags (including generated configuration and architecture),
    # but replace source/output for a standalone offsetof helper.
    flags = [command[0]]
    it = iter(command[1:])
    for arg in it:
        if arg in ('-o', '-MF', '-MT', '-MQ'):
            next(it)
        elif arg not in ('-c','-MMD','-MD','-MP') and not arg.endswith('/SIM_Aircraft.cpp'):
            flags.append(arg)
    cpp = '''#include <cstddef>
#include <cstdio>
#include <SITL/SITL.h>
int main() {
  printf("%zu %zu %zu %zu %zu %zu\\n", offsetof(SITL::SIM,state),
         offsetof(SITL::sitl_fdm,timestamp_us), offsetof(SITL::sitl_fdm,wind_ef),
         offsetof(SITL::sitl_fdm,height_agl), sizeof(void*), sizeof(Vector3f));
}
'''
    with tempfile.TemporaryDirectory(prefix='p02-layout-') as t:
        helper = Path(t)/'layout.cpp'; helper.write_text(cpp)
        exe = Path(t)/'layout'
        subprocess.run([*flags,'-Wno-invalid-offsetof',str(helper),'-o',str(exe)],
                       cwd=entry['directory'],check=True)
        state, ts, wind, agl, ptr, vec = map(int,subprocess.check_output([exe],text=True).split())
    if (ptr,vec) != (8,12) or ts != 0 or agl != wind+12:
        raise RuntimeError('unexpected FDM layout')
    nm = subprocess.check_output(['nm','--defined-only','-C',fw], text=True)
    symbol = next(x.split()[0] for x in nm.splitlines() if x.endswith(' B SITL::SIM::_singleton'))
    layout = dict(binary_sha256=BIN_SHA, source_commit=SOURCE, singleton_offset=int(symbol,16),
                  state_offset=state, timestamp_offset=ts, wind_offset=wind, agl_offset=agl,
                  pointer_bytes=ptr, wind_vector_bytes=vec)
    with out.open('x') as f:
        json.dump(layout,f,indent=2); f.write('\n')


class WindCase:
    """Only reads this runner's own SITL child; no debugger attach or binary writes."""
    def __init__(self, speed, reference, layout):
        if speed not in SPEEDS:
            raise ValueError('E03 requires one of 0, 2, or 4 m/s')
        self.speed = speed
        self.ref = read_params(reference)
        self.values = PROFILE | {'SIM_WIND_SPD': speed}
        self.layout = json.loads(layout.read_text())
        self.wait_since = None
        self.bad_since = None
        self.verified = False
        self.latest = None
        self.fd = None
        self.stream = None

    def setup(self, firmware, output, defaults):
        if sha(firmware) != BIN_SHA or sha(defaults) != DEFAULTS_SHA or self.layout['binary_sha256'] != BIN_SHA:
            raise RuntimeError('E03 must reuse the pinned binary and defaults')
        self.firmware = firmware
        override = output/'e03-wind.parm'
        override.write_text(f'SIM_WIND_T 1\nSIM_WIND_SPD {self.speed}\n')
        return f'{defaults},{override}'

    def open_sample(self, proc, output):
        pid = proc.pid
        if not os.path.samefile(self.firmware, f'/proc/{pid}/exe') or proc.poll() is not None:
            raise RuntimeError('wind observer expected its own running SITL binary')
        mappings = Path(f'/proc/{pid}/maps').read_text().splitlines()
        base, = [int(parts[0].split('-')[0],16) for line in mappings
                 if len(parts := line.split(maxsplit=5)) == 6 and int(parts[2],16) == 0
                 and parts[5] == str(self.firmware)]
        self.fd = os.open(f'/proc/{pid}/mem',os.O_RDONLY|os.O_CLOEXEC)
        address = struct.unpack('<Q',os.pread(self.fd,8,base+self.layout['singleton_offset']))[0]
        if not address:
            raise RuntimeError('null SITL FDM singleton')
        self.address = address+self.layout['state_offset']
        self.stream = (output/'fdm-wind.csv').open('x',newline='',buffering=1)
        self.writer = csv.writer(self.stream)
        self.writer.writerow(('fdm_time_us','position_boot_ms','wind_n_mps','wind_e_mps','wind_d_mps','fdm_agl_m'))

    def observe(self, boot, armed):
        if self.fd is None:
            return
        taddr = self.address+self.layout['timestamp_offset']
        for _ in range(8):
            a = os.pread(self.fd,8,taddr)
            v = os.pread(self.fd,16,self.address+self.layout['wind_offset'])
            if a == os.pread(self.fd,8,taddr):
                break
        else:
            return  # not a sample; the offline coverage gate detects sustained gaps
        now, = struct.unpack('<Q',a)
        n,e,d,agl = struct.unpack('<4f',v)
        if not all(map(math.isfinite,(n,e,d,agl))) or agl>20:
            raise RuntimeError('invalid FDM truth or >20 m virtual limit')
        if self.latest is None or now>self.latest[0]:
            self.writer.writerow((now,boot,n,e,d,agl))
            self.latest = (now,n,e,d)
        if abs(n-self.speed)<=TOLERANCE and max(abs(e),abs(d))<=TOLERANCE:
            self.bad_since = None
            if self.wait_since is None:
                self.wait_since = now
        else:
            self.wait_since = None
            if self.bad_since is None:
                self.bad_since = now
            if armed and now-self.bad_since>1_000_000:
                raise RuntimeError('model wind departed planned exposure for >1 simulation second')

    def stable(self):
        return (self.latest is not None and self.wait_since is not None and
                self.latest[0]-self.wait_since>=2_000_000)

    def verify(self, output):
        observed = read_params(output/'mav.parm')
        changes = check_snapshot(self.ref, observed, self.speed)
        (output/'e03-config.json').write_text(json.dumps({'speed_mps':self.speed,'readback_count':len(observed),
            'changes_vs_E02':changes,'readback':{k:observed[k] for k in self.values},
            'snapshot_sha256':sha(output/'mav.parm'),'fdm_layout':self.layout},indent=2)+'\n')

    def close(self):
        if self.stream is not None:
            self.stream.close()
        if self.fd is not None:
            os.close(self.fd)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('layout', type=Path)
    args = p.parse_args()
    resolve_layout(args.source, args.layout)
