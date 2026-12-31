"""Dry standard troposphere calculations only: no simulator, control, or network."""
import argparse
import csv
import json
import math
from pathlib import Path
import time

T0=288.15        # K
P0=101325.0      # Pa
G=9.80665        # m s^-2
R=287.05         # J kg^-1 K^-1
L=.0065           # K m^-1
RHO0=P0/(R*T0)
SITES=(0,2500,5000)


def valid_height(h):
    if isinstance(h,bool) or not isinstance(h,(int,float)) or not math.isfinite(h) or not 0<=h<=11000:
        raise ValueError('height must be finite and in [0, 11000] m')
    return float(h)


def atmosphere(h):
    h=valid_height(h)
    t=T0-L*h
    p=P0*(t/T0)**(G/(R*L))
    rho=p/(R*t)
    return dict(msl_m=h,temperature_k=t,temperature_c=t-273.15,pressure_pa=p,pressure_kpa=p/1000,
                density_kg_m3=rho,relative_density=rho/RHO0)


def pressure_rk4(h):
    # Integrate dp/dh directly, independently of the pressure power law.
    h=valid_height(h)
    n=max(1,math.ceil(h/5))
    step=h/n
    def dp(z,p): return -G*p/(R*(T0-L*z))
    p=P0
    for i in range(n):
        z=i*step
        a=dp(z,p);b=dp(z+step/2,p+step*a/2)
        c=dp(z+step/2,p+step*b/2);d=dp(z+step,p+step*c)
        p+=step*(a+2*b+2*c+d)/6
    return p


def output(out, plot=True):
    import resource  # Used only on the Linux experiment host.
    begin=time.monotonic();from_cpu=time.process_time()
    out.mkdir()
    site_rows=[atmosphere(x) for x in SITES]
    grid=[atmosphere(x) for x in range(0,11001,50)]
    def jsonfile(name,value):
        with (out/name).open('x',encoding='utf-8',newline='\n') as f:
            f.write(json.dumps(value,indent=2,allow_nan=False)+'\n')
    jsonfile('atmosphere.json',dict(reference='U.S. Standard Atmosphere, 1976 (T10); project rounded constants',
        geopotential_approximation='Use geometric MSL as geopotential height for this independent troposphere model',
        constants=dict(T0_K=T0,p0_Pa=P0,g_m_s2=G,R_J_kg_K=R,L_K_m=L),rows=site_rows))
    with (out/'atmosphere.csv').open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(site_rows[0]),lineterminator='\n');w.writeheader();w.writerows(site_rows)
    checks={}
    for row in [*site_rows,grid[-1]]:
        h=row['msl_m'];p=row['pressure_pa'];t=row['temperature_k'];rho=row['density_kg_m3']
        calc=pressure_rk4(h)
        checks[str(int(h))]=dict(rk4_pa=calc,closed_minus_rk4_pa=p-calc,ideal_gas_error_pa=p-rho*R*t)
        if abs(calc-p)>1e-6 or abs(p-rho*R*t)>1e-9 or abs(row['pressure_kpa']*1000-p)>1e-9:
            raise RuntimeError('Independent hydrostatic or ideal gas cross-check diverged')
    if (site_rows[0]['pressure_pa']!=101325 or site_rows[0]['temperature_k']!=288.15 or
        abs(site_rows[0]['density_kg_m3']-1.225)>.0001): raise RuntimeError('sea-level reference failed')
    for k in ('temperature_k','pressure_pa','density_kg_m3'):
        if not all(x[k]>y[k] for x,y in zip(grid,grid[1:])): raise RuntimeError('monotonicity check failed')
    for bad in (math.nan,math.inf,-math.inf,-1,11000.01,'2500',True):
        try: atmosphere(bad)
        except ValueError: pass
        else: raise RuntimeError('accepted out-of-domain height')
    if site_rows != [atmosphere(x) for x in SITES]: raise RuntimeError('non-repeatable calculation')
    if plot:
        import matplotlib
        matplotlib.use('Agg')
        matplotlib.rcParams['svg.hashsalt']='p02-e05-std'
        import matplotlib.pyplot as plt
        fig, axes=plt.subplots(1,3,figsize=(10,3.7),layout='constrained',sharey=True)
        for ax,k,title in zip(axes,('temperature_k','pressure_kpa','density_kg_m3'),('Temperature (K)','Pressure (kPa)','Density (kg/m³)')):
            ax.plot([r[k] for r in grid],[r['msl_m']/1000 for r in grid],lw=2,color='#215d7d')
            ax.scatter([r[k] for r in site_rows],[r['msl_m']/1000 for r in site_rows],zorder=3,color='#b35f36')
            ax.set(xlabel=title);ax.grid(alpha=.2)
        axes[0].set(ylabel='Height above MSL (km)');fig.suptitle('Dry standard troposphere · independent calculation')
        target=out/'atmosphere.svg';fig.savefig(target,metadata={'Date':None});plt.close(fig)
        target.write_text('\n'.join(x.rstrip() for x in target.read_text(encoding='utf-8').splitlines())+'\n',encoding='utf-8')
    jsonfile('atmosphere-audit.json',dict(rk4_max_step_m=5,independent_checks=checks,monotone=True,
        invalid_heights_rejected=7,repeat_identical_in_process=True,output_bytes=sum(p.stat().st_size for p in out.iterdir()),
        wall_s=time.monotonic()-begin,cpu_s=time.process_time()-from_cpu,max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);p.add_argument('--no-plot',action='store_true');a=p.parse_args()
    output(a.output,not a.no_plot)


if __name__=='__main__':main()
