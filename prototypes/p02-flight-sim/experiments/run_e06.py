"""Run the registered P02 E06 synthetic experiment matrix; no SITL or device IO."""
import argparse
import csv
from dataclasses import dataclass
import json
from math import cos, exp, fsum, log2, sin, sqrt, ulp
from pathlib import Path
from typing import Callable

from e06_integrators import METHODS, Grid, solve
from e06_model import Equation, PD, RigidAxis, State, constant, finite, state

CONFIG='P02-E06-1DOF-v01'
SCHEMA='p02-e06-results/1'
STEPS=(.1,.05,.025,.0125)
COMMON_STEP=.1
ATOL_EXACT=1e-12
ATOL_FINE=1e-6
ATOL_EQ=2e-5
ATOL_ENERGY=1e-10
PLANT=RigidAxis(1.)
FEEDBACK=PD(.3,4.,2.8)
FIELDS=('case','variant','solver','step_s','t_s','theta_rad','omega_rad_s',
        'command_nm','disturbance_nm','net_torque_nm','ref_theta_rad','ref_omega_rad_s',
        'theta_error_rad','omega_error_rad_s','target_rad','target_error_rad','equilibrium_rad',
        'kinetic_energy_j','closed_loop_energy_j','angular_momentum_kg_m2_s')
AXES=('theta_rad','omega_rad_s')


@dataclass(frozen=True)
class Trial:
    case: str
    variant: str
    initial: State
    duration: int
    equation: Equation
    exact: Callable[[float],State]
    target: float | None=None
    equilibrium: float | None=None
    feedback: PD | None=None
    dc_disturbance: float=0.

    @property
    def key(self): return self.case,self.variant


def constant_reference(x0,net,plant):
    theta,omega=x0; a=net/plant.inertia
    return lambda t:(theta+omega*t+a*t*t/2,omega+a*t)


def cosine_reference(x0,amplitude,frequency,plant):
    theta,omega=x0; a=amplitude/plant.inertia
    return lambda t:(theta+omega*t+a*(1-cos(frequency*t))/frequency**2,
                     omega+a*sin(frequency*t)/frequency)


def pd_reference(x0,d,plant,pd):
    q=pd.equilibrium(d); alpha=pd.kd/(2*plant.inertia)
    beta=sqrt(pd.kp/plant.inertia-alpha**2)
    a=x0[0]-q; b=(x0[1]+alpha*a)/beta
    def exact(t):
        c=cos(beta*t); s=sin(beta*t); g=exp(-alpha*t)
        z=a*c+b*s
        return q+g*z,g*(beta*(-a*s+b*c)-alpha*z)
    return exact


def trials():
    x=(.2,-.1)
    for case,u in [('R00',0.),('R01',.5)]:
        yield Trial(case,'open',x,4,Equation(PLANT,constant(u),constant(0.)),constant_reference(x,u,PLANT))
    yield Trial('R02','open',x,4,Equation(PLANT,lambda t,_x:.5*cos(1.3*t),constant(0.)),cosine_reference(x,.5,1.3,PLANT))
    x=(-.1,.15)
    for case,d in [('C00',0.),('C01',.2)]:
        yield Trial(case,'no_feedback',x,8,Equation(PLANT,constant(0.),constant(d)),
                    constant_reference(x,d,PLANT),target=FEEDBACK.target,dc_disturbance=d)
        yield Trial(case,'pd',x,8,Equation(PLANT,FEEDBACK,constant(d)),pd_reference(x,d,PLANT,FEEDBACK),
                    FEEDBACK.target,FEEDBACK.equilibrium(d),FEEDBACK,d)


def sample(trial,method,h,t,x):
    t=finite(t,'sample time'); theta,omega=state(x); ref=state(trial.exact(t),'analytic reference')
    u,d=trial.equation.loads(t,x);p=trial.equation.plant
    return (trial.case,trial.variant,method,h,t,theta,omega,u,d,finite(u+d,'net torque'),*ref,
            finite(theta-ref[0],'theta error'),finite(omega-ref[1],'omega error'),trial.target,
            None if trial.target is None else theta-trial.target,trial.equilibrium,
            p.kinetic_energy(x),None if trial.feedback is None else trial.feedback.energy(p,x,trial.dc_disturbance),
            p.momentum(x))


def metric(xs):
    return {'max_abs':max(abs(x) for x in xs),'rmse':sqrt(fsum(x*x for x in xs)/len(xs)),
            'terminal_signed':xs[-1]}


def summarize(trial,rows,stride):
    col={k:i for i,k in enumerate(FIELDS)}
    def v(row,key): return row[col[key]]
    def err(series):
        return {axis:metric([v(r,field) for r in series]) for axis,field in zip(AXES,('theta_error_rad','omega_error_rad_s'))}
    def vals(key): return [v(r,key) for r in rows]
    part=rows[::stride]; end=rows[-1]
    e=vals('closed_loop_energy_j') if trial.feedback is not None else vals('kinetic_energy_j')
    changes=[b-a for a,b in zip(e,e[1:])]
    momentum=vals('angular_momentum_kg_m2_s')
    return dict(case=trial.case,variant=trial.variant,solver=end[col['solver']],step_s=end[col['step_s']],
        duration_s=end[col['t_s']],native_samples=len(rows),common_samples=len(part),common_errors=err(part),native_errors=err(rows),
        reference_roundoff_floor={k:128*ulp(max(1.,*(abs(x) for x in vals(field))))
                                  for k,field in zip(AXES,('ref_theta_rad','ref_omega_rad_s'))},
        terminal_theta_rad=v(end,'theta_rad'),terminal_omega_rad_s=v(end,'omega_rad_s'),
        target_rad=trial.target,terminal_target_error_rad=v(end,'target_error_rad'),equilibrium_rad=trial.equilibrium,
        terminal_equilibrium_error_rad=None if trial.equilibrium is None else v(end,'theta_rad')-trial.equilibrium,
        peak_abs_command_nm=max(map(abs,vals('command_nm'))),
        energy=dict(kind='closed_loop_lyapunov_j' if trial.feedback is not None else 'kinetic_j',
                    start_j=e[0],end_j=e[-1],max_upstep_j=max(0.,*changes),
                    upsteps_above_1e_10=sum(c>ATOL_ENERGY for c in changes),max_delta_from_initial_j=max(abs(c-e[0]) for c in e)),
        max_momentum_delta=max(abs(y-momentum[0]) for y in momentum),
        euler_constant_torque_bias_residual_rad=(max(abs(v(r,'theta_error_rad')+.25*v(r,'t_s')*v(r,'step_s')) for r in rows)
                                                 if trial.case=='R01' and end[col['solver']]=='euler' else None))


def convergence(metrics):
    groups={}
    for r in metrics: groups.setdefault((r['case'],r['variant'],r['solver']),[]).append(r)
    output=[]
    for group in groups.values():
        for i,r in enumerate(group):
            for axis in AXES:
                err=r['common_errors'][axis]['max_abs']; order=None
                reason='no coarser comparison'
                if i:
                    previous=group[i-1]
                    prior_error=previous['common_errors'][axis]['max_abs']
                    if err>r['reference_roundoff_floor'][axis] and prior_error>previous['reference_roundoff_floor'][axis]:
                        order=log2(prior_error/err);reason='estimated'
                    else: reason='roundoff dominated'
                output.append(dict(case=r['case'],variant=r['variant'],solver=r['solver'],step_s=r['step_s'],quantity=axis,
                                   max_abs_common=err,rmse_common=r['common_errors'][axis]['rmse'],
                                   terminal_signed_common=r['common_errors'][axis]['terminal_signed'],
                                   p_from_previous_coarser_step=order,order_status=reason))
    return output


def fine_reference_pass(metrics):
    return all(metrics['native_errors'][k]['max_abs']<=ATOL_FINE for k in AXES)


def evaluate(matrix,co):
    def find(case,variant,method,h):
        return next(r for r in matrix if (r['case'],r['variant'],r['solver'],r['step_s'])==(case,variant,method,h))
    checks={}
    checks['R00_exact_and_conserved']=all(max(r['native_errors'][k]['max_abs'] for k in AXES)<=ATOL_EXACT
        and r['max_momentum_delta']<=ATOL_EXACT and r['energy']['max_delta_from_initial_j']<=ATOL_EXACT
        for r in matrix if r['case']=='R00')
    checks['R01_exact_states_and_euler_signed_bias']=all(r['native_errors']['omega_rad_s']['max_abs']<=ATOL_EXACT
        and (r['native_errors']['theta_rad']['max_abs']<=ATOL_EXACT if r['solver']=='rk4'
             else r['euler_constant_torque_bias_residual_rad']<=ATOL_EXACT)
        for r in matrix if r['case']=='R01')
    for name,bounds in (('euler',(.8,1.2)),('rk4',(3.5,4.5))):
        for axis in AXES:
            z=[r for r in co if (r['case'],r['solver'],r['quantity'])==('R02',name,axis)]
            order=[r['p_from_previous_coarser_step'] for r in z if r['p_from_previous_coarser_step'] is not None]
            checks[f'R02_{name}_{axis}_decreasing_and_order']=len(z)==4 and bool(order) and all(
                a['max_abs_common']>b['max_abs_common'] for a,b in zip(z,z[1:])) and all(bounds[0]<=p<=bounds[1] for p in order)
    checks['R02_rk4_fine_analytic']=fine_reference_pass(find('R02','open','rk4',STEPS[-1]))
    for case in ('C00','C01'):
        pd=find(case,'pd','rk4',STEPS[-1]);op=find(case,'no_feedback','rk4',STEPS[-1]);en=pd['energy']
        checks[f'{case}_rk4_fine_analytic_both_variants']=fine_reference_pass(pd) and fine_reference_pass(op)
        checks[f'{case}_terminal_equilibrium_and_speed']=abs(pd['terminal_equilibrium_error_rad'])<=ATOL_EQ and abs(pd['terminal_omega_rad_s'])<=ATOL_EQ
        checks[f'{case}_rk4_fine_energy_decay']=en['end_j']<en['start_j'] and en['upsteps_above_1e_10']==0
        checks[f'{case}_no_feedback_torque_and_separation']=op['peak_abs_command_nm']==0 and abs(op['terminal_theta_rad']-pd['terminal_theta_rad'])>.1
    checks['complete_matrix']=len(matrix)==len({(r['case'],r['variant'],r['solver'],r['step_s']) for r in matrix})==56
    return checks


def write_table(path,keys,rows):
    with path.open('x',encoding='utf-8',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(keys);w.writerows(rows)


def write_json(path,value):
    with path.open('x',encoding='utf-8',newline='\n') as f:
        json.dump(value,f,indent=2,allow_nan=False);f.write('\n')


def run(out: Path):
    out.mkdir()  # do not overwrite historical outputs
    metric_rows=[];native=[];public=[]
    for trial in trials():
        for method in METHODS:
            for h in STEPS:
                g=Grid.of(trial.duration,h);stride=g.stride_for(COMMON_STEP)
                values=solve(trial.equation,trial.initial,g,method)
                rows=[sample(trial,method,h,g.time(i),x) for i,x in enumerate(values)]
                native.extend(rows);metric_rows.append(summarize(trial,rows,stride))
                if h==STEPS[-1]: public.extend(rows[::stride])
    co=convergence(metric_rows); checks=evaluate(metric_rows,co)
    write_json(out/'summary.json',dict(configuration_id=CONFIG, schema=SCHEMA,model_inertia_kg_m2=PLANT.inertia,
        parameters={'target_rad':FEEDBACK.target,'kp_nm_rad':FEEDBACK.kp,'kd_nm_s_rad':FEEDBACK.kd},
        common_grid_step_s=COMMON_STEP,steps_s=STEPS,trajectory_count=len(metric_rows),native_rows=len(native),
        public_rows=len(public),screening=checks,passed=all(checks.values()),runs=metric_rows))
    write_table(out/'convergence.csv',tuple(co[0]),(tuple(r.values()) for r in co))
    write_table(out/'trajectories-native.csv',FIELDS,native)
    write_table(out/'comparison.csv',FIELDS,public)
    return all(checks.values())


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);a=p.parse_args()
    if not run(a.output): raise SystemExit('E06 numerical screening failed; outputs preserved')


if __name__=='__main__':main()
