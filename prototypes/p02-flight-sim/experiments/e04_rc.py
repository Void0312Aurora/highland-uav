"""Pinned read-only RC observation (only the owned SITL child)."""
import json
import os
from pathlib import Path
import shlex
import struct
import subprocess
import tempfile

from e03_wind import BIN_SHA, SOURCE, sha


def resolve(source, destination):
    firmware = source/'build/sitl/bin/arducopter'
    if sha(firmware) != BIN_SHA:
        raise ValueError('Unexpected firmware for RC layout')
    entry = next(c for c in json.loads((source/'build/sitl/compile_commands.json').read_text())
                 if c['file'].endswith('/libraries/SITL/SIM_Aircraft.cpp'))
    command = entry.get('arguments') or shlex.split(entry['command'])
    flags = [command[0]]
    it = iter(command[1:])
    for arg in it:
        if arg in ('-o','-MF','-MT','-MQ'):
            next(it)
        elif arg not in ('-c','-MMD','-MD','-MP') and not arg.endswith('/SIM_Aircraft.cpp'):
            flags.append(arg)
    with tempfile.TemporaryDirectory(prefix='p02-e04-rc-layout-') as t:
        t = Path(t)
        cpp, binary = t/'layout.cpp', t/'layout'
        cpp.write_text(r'''#include <cstddef>
#include <cstdio>
#include <AP_RCProtocol/AP_RCProtocol.h>
#include <AP_RCProtocol/AP_RCProtocol_UDP.h>
int main() {
  printf("%zu %zu %zu %zu %d %zu\n", offsetof(AP_RCProtocol, backend),
         offsetof(AP_RCProtocol, _detected_protocol), sizeof(AP_RCProtocol::rcprotocol_t),
         offsetof(AP_RCProtocol_UDP, last_input_ms), AP_RCProtocol::UDP, sizeof(void*));
}''')
        subprocess.run([*flags,'-fno-access-control','-Wno-invalid-offsetof',str(cpp),'-o',str(binary)],
                       cwd=entry['directory'],check=True)
        array, detected, size, last, slot, pointer = map(int,subprocess.check_output([binary],text=True).split())
    symbols = subprocess.check_output(['nm','--defined-only','-C',firmware],text=True)
    symbol, = [int(line.split()[0],16) for line in symbols.splitlines() if line.endswith(' b AP::RC()::rcprot')]
    if slot != 17 or size not in (1, 2, 4) or pointer != 8:
        raise ValueError('Unexpected RC layout')
    with destination.open('x') as f:
        json.dump(dict(firmware_sha256=BIN_SHA, commit=SOURCE, singleton=symbol,
                       slot=slot, array=array, detected=detected, size=size, last=last), f, indent=2)
        f.write('\n')


class RCFrameClock:
    def __init__(self, firmware, proc, path):
        l = self.layout = json.loads(path.read_text())
        if l['firmware_sha256'] != BIN_SHA or l['commit'] != SOURCE or sha(firmware) != BIN_SHA:
            raise ValueError('RC layout not pinned to this build')
        root = Path('/proc')/str(proc.pid)
        if proc.poll() is not None or not os.path.samefile(root/'exe', firmware) or os.getpid() != int(
                (root/'status').read_text().split('PPid:',1)[1].split()[0]):
            raise ValueError('RC observer restricted to its running SITL child')
        self.base, = [int(parts[0].split('-')[0],16) for line in (root/'maps').read_text().splitlines()
                      if len(parts := line.split(maxsplit=5)) == 6 and int(parts[2],16) == 0
                      and parts[5] == str(firmware)]
        self.fd = os.open(root/'mem', os.O_RDONLY | os.O_CLOEXEC)
        self.address = self.base + l['singleton']
        self.selected = None

    def read(self):
        l = self.layout
        self.selected = int.from_bytes(os.pread(self.fd,l['size'],self.address+l['detected']), 'little')
        ptr, = struct.unpack('<Q', os.pread(self.fd,8,self.address+l['array']+8*l['slot']))
        return None if ptr == 0 else struct.unpack('<I', os.pread(self.fd,4,ptr+l['last']))[0]

    def close(self):
        os.close(self.fd)


if __name__ == '__main__':
    import sys
    resolve(Path(sys.argv[1]).resolve(strict=True), Path(sys.argv[2]))
