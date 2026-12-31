"""E05 owned-child read-only environment/physical-model observer for the pinned SITL."""
import json
import math
import os
from pathlib import Path
import shlex
import struct
import subprocess
import tempfile

from e03_wind import BIN_SHA, SOURCE, sha
from e04_fault import FaultCase, compare_parameters
from e03_wind import read_params
from standard_atmosphere import atmosphere

SITES={'H00':0,'H25':2500,'H50':5000}
CONFIG='P02-E05-ATM-v01'

CAL_FIELDS=frozenset(('BARO1_GND_PRESS','BARO2_GND_PRESS'))


def agl(alt_msl,ground_msl):
    if not all(map(math.isfinite,(alt_msl,ground_msl))): raise ValueError('non-finite MSL reference')
    return alt_msl-ground_msl


def compare_environment_params(observed, reference, h):
    """No config delta. Only AP_Baro's two measured boot-calibration results can differ."""
    expected=atmosphere(h)['pressure_pa']
    if any(k not in observed or k not in reference or not math.isfinite(observed[k])
           or abs(observed[k]-expected)>250 for k in CAL_FIELDS):
        raise ValueError('E05 boot barometer calibration not compatible with declared environment')
    checked=observed|{k:reference[k] for k in CAL_FIELDS}
    compare_parameters(checked,reference)
    return {k:[reference[k],observed[k]] for k in sorted(CAL_FIELDS) if reference[k]!=observed[k]}


def resolve(src,dest):
    fw=src/'build/sitl/bin/arducopter'
    if sha(fw)!=BIN_SHA or subprocess.check_output(['git','-C',src,'rev-parse','HEAD'],text=True).strip()!=SOURCE:
        raise ValueError('Not the pinned E05 build')
    entry=next(c for c in json.loads((src/'build/sitl/compile_commands.json').read_text())
               if c['file'].endswith('/libraries/AP_HAL_SITL/SITL_State.cpp'))
    args=entry.get('arguments') or shlex.split(entry['command'])
    flags=[args[0]];it=iter(args[1:])
    for x in it:
        if x in ('-o','-MF','-MT','-MQ'): next(it)
        elif x not in ('-c','-MMD','-MD','-MP') and not x.endswith('/SITL_State.cpp'): flags.append(x)
    with tempfile.TemporaryDirectory(prefix='p02-e05-model-layout-') as t:
        p=Path(t);code=p/'offsets.cpp';exe=p/'offsets'
        code.write_text(r'''#include <cstddef>
#include <cstdio>
#include <AP_HAL_SITL/SITL_State.h>
#include <SITL/SIM_Aircraft.h>
#include <SITL/SITL.h>
int main() {
 printf("%zu %zu %zu %zu %zu %zu %zu %zu %zu\n",
 offsetof(HALSITL::SITL_State, sitl_model), offsetof(SITL::Aircraft, air_density),
 offsetof(SITL::Aircraft, ground_level), offsetof(SITL::Aircraft, frame_height),
 offsetof(SITL::SIM,state), offsetof(SITL::sitl_fdm,timestamp_us),
 offsetof(SITL::sitl_fdm,altitude), offsetof(SITL::sitl_fdm,height_agl),sizeof(void*));
}''')
        subprocess.run([*flags,'-fno-access-control','-Wno-invalid-offsetof',str(code),'-o',str(exe)],cwd=entry['directory'],check=True)
        offsets=list(map(int,subprocess.check_output([exe],text=True).split()))
    if offsets[-1]!=8 or offsets[5]!=0: raise ValueError('Unexpected pinned memory layout')
    sym=subprocess.check_output(['nm','--defined-only','-C',fw],text=True).splitlines()
    def addr(symbol):
        h,=[int(x.split()[0],16) for x in sym if x.split(maxsplit=2)[-1]==symbol]
        return h
    keys=('aircraft_ptr','density','ground','frame_height','state','time','msl','native_agl','pointer_size')
    with dest.open('x') as f:
        json.dump(dict(zip(keys,offsets,strict=True))|dict(firmware_sha256=BIN_SHA,source_commit=SOURCE,
                   hal=addr('sitlState'),sim=addr('SITL::SIM::_singleton')),f,indent=2);f.write('\n')


class ModelProbe:
    def __init__(self, fw, proc, layout):
        self.l=json.loads(layout.read_text());p=Path('/proc')/str(proc.pid)
        if (self.l['firmware_sha256']!=BIN_SHA or self.l['source_commit']!=SOURCE or sha(fw)!=BIN_SHA
                or proc.poll() is not None or not os.path.samefile(p/'exe',fw)
                or os.getpid()!=int((p/'status').read_text().split('PPid:',1)[1].split()[0])):
            raise ValueError('Probe restricted to directly owned pinned SITL child')
        self.base,=[int(parts[0].split('-')[0],16) for line in (p/'maps').read_text().splitlines()
                    if len(parts:=line.split(maxsplit=5))==6 and int(parts[2],16)==0 and parts[5]==str(fw)]
        self.fd=os.open(p/'mem',os.O_RDONLY|os.O_CLOEXEC)

    def get(self,fmt,addr):
        return struct.unpack(fmt,os.pread(self.fd,struct.calcsize(fmt),addr))[0]

    def read(self):
        l=self.l
        a=self.get('<Q',self.base+l['hal']+l['aircraft_ptr'])
        q=self.get('<Q',self.base+l['sim'])
        if not (a and q): return None
        st=q+l['state']; clock=st+l['time']
        for _ in range(8):
            start=self.get('<Q',clock)
            rho,g,f=(self.get('<f',a+l[k]) for k in ('density','ground','frame_height'))
            h=self.get('<d',st+l['msl']); native_agl=self.get('<f',st+l['native_agl'])
            if start!=self.get('<Q',clock): continue
            if not all(map(math.isfinite,(rho,g,f,h,native_agl))) or not .3<rho<1.5:
                raise ValueError('Invalid E05 FDM environment state')
            return dict(fdm_time_us=start,rho_dynamics_same_alt_kg_m3=rho,ground_msl_m=g,frame_height_m=f,
                        truth_msl_m=h,truth_above_model_ground_m=agl(h,g),native_agl_m=native_agl)
        return None

    def close(self): os.close(self.fd)


class EnvironmentCase(FaultCase):
    def __init__(self,site,reference,phase):
        super().__init__('N00',reference)
        self.site=site;self.case=site;self.phase=phase
        self.target_msl=SITES[site]
        self.ground_m=None
        self.home_arg=f'10,20,{self.target_msl},0'
        self.probe=None;self.latest_model=None;self.start_observing=None;self.model_count=0
        self.pressures=0
        if self.reference.get('BATT_FS_LOW_ACT')!=0 or any(self.reference.get(k)!=0 for k in ('SIM_WIND_T','SIM_WIND_SPD','SIM_RC_FAIL')):
            raise ValueError('E05 requires original zero-wind, no fault E02 baseline')

    def verify_baseline(self, source):
        super().verify_baseline(source)
        if self.phase=='e05-flight':
            lab=source.parent
            gate=json.loads((lab/'evidence/e05-ground-gate.json').read_text())
            sites={x['site']:x for x in gate['sites']}
            if gate['configuration_id']!=CONFIG or not gate['flight_gate_passed'] or sites.keys()!=SITES.keys():
                raise ValueError('All three disarmed E05 ground comparisons must pass first')
            for site, rec in sites.items():
                run=rec['run']
                if run!=f'P02-E05-{site}-GROUND-r{gate["revision"]}' or not rec['passed'] or sha(
                        lab/'runs'/run/'e04-state.jsonl')!=rec['state_sha256']:
                    raise ValueError('E05 ground-gate evidence no longer matches')

    def open(self,out):
        super().open(out)
        (out/'e05-config.json').write_text(json.dumps(dict(configuration_id=CONFIG,phase=self.phase,
                    site=self.site,declared_ground_msl_m=self.target_msl,battery_low_action=0),indent=2)+'\n')

    def check_parameters(self,output,wait):
        def done(_):
            try: obs=read_params(output/'mav.parm')
            except (OSError,ValueError): return False
            if len(obs)<len(self.reference): return False
            differences=compare_environment_params(obs,self.reference,self.target_msl)
            capsule=dict(parameters_checked=len(obs),snapshot_sha256=sha(output/'mav.parm'),
                         unchanged_config_overrides=[],barometer_boot_calibration_values_pa=differences)
            (output/'e05-parameter-audit.json').write_text(json.dumps(capsule,indent=2)+'\n')
            self.event('param_baseline_verified','only modeled airborne environment affects BARO ground pressure readback')
            return True
        wait(done,25,'E05 complete configuration and derived baro calibration')

    def open_model(self,fw,proc,layout):
        self.probe=ModelProbe(fw,proc,layout)

    def observe(self,msg,armed):
        kind=msg.get_type()
        if self.phase=='e05-ground' and armed: raise RuntimeError('E05 environment check must remain disarmed')
        if kind=='SIM_STATE' and self.ground_m is None:
            return  # truth datum must first be established from the real aircraft object
        super().observe(msg,armed)
        if kind=='SYSTEM_TIME':
            sample=self.probe.read()
            if sample is not None:
                ground=sample['ground_msl_m']
                if abs(ground-self.target_msl)>.05 or self.ground_m is not None and ground!=self.ground_m:
                    raise RuntimeError('E05 actual environment ground disagrees with declared site')
                self.ground_m=ground;self.latest_model=sample
                self.record('E05_MODEL',sample)
                self.model_count+=1
        elif kind=='SCALED_PRESSURE':
            self.record('E05_BARO',dict(pressure_pa=msg.press_abs*100,temperature_c=msg.temperature/100))
            self.pressures+=1

    def environment_observed(self):
        if not self.nominal_ready() or self.latest_model is None or self.pressures<20:
            self.start_observing=None;return False
        if self.start_observing is None:
            self.start_observing=self.boot
        return self.boot-self.start_observing>=6000

    def nominal_ready(self):
        return (self.ground_m is not None and self.model_count>=20 and
                super().nominal_ready() and self.fresh('SCALED_PRESSURE'))

    def close(self):
        if self.probe is not None: self.probe.close()
        super().close()


if __name__=='__main__':
    import sys
    resolve(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]))
