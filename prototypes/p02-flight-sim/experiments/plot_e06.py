"""Generate four deterministic E06 SVGs from the saved numerical outputs."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path


def make_graphs(data,out):
    import matplotlib
    matplotlib.use('Agg');matplotlib.rcParams['svg.hashsalt']='p02-e06-1dof-v01'
    import matplotlib.pyplot as plt
    plt.rcParams.update({'axes.spines.top':False,'axes.spines.right':False,'font.size':10})
    def save(fig,name):
        p=out/name;fig.savefig(p,metadata={'Date':None});plt.close(fig)
        p.write_text('\n'.join(line.rstrip() for line in p.read_text(encoding='utf-8').splitlines())+'\n',encoding='utf-8')
    data=Path(data);out=Path(out);out.mkdir(parents=True)
    rows=defaultdict(list)
    with (data/'comparison.csv').open(newline='') as f:
        for r in csv.DictReader(f): rows[(r['case'],r['variant'],r['solver'])].append(r)
    traces=[('theta_rad','ref_theta_rad','Angle (rad)'),('omega_rad_s','ref_omega_rad_s','Angular velocity (rad/s)')]
    color={'euler':'#bc582e','rk4':'#0f647b'}
    def xy(ax,values,k,label,**style):
        ax.plot([float(v['t_s']) for v in values],[float(v[k]) for v in values],label=label,**style)
    fig,ax=plt.subplots(2,3,figsize=(11.8,6.4),layout='constrained')
    for j,c in enumerate(('R00','R01','R02')):
        ax[0,j].set_title({'R00':'R00 · free rotation','R01':'R01 · constant torque','R02':'R02 · cosine torque'}[c])
        for i,(k,ref,label) in enumerate(traces):
            v=rows[c,'open','rk4']
            xy(ax[i,j],v,ref,'Analytic',color='#15181c',lw=2)
            for m in ('euler','rk4'):
                xy(ax[i,j],rows[c,'open',m],k,m.upper(),color=color[m],lw=1.4,ls='--' if m=='rk4' else ':')
            ax[i,j].set(ylabel=label,xlabel='Offline time (s)');ax[i,j].grid(alpha=.18)
    ax[0,0].legend(loc='best',fontsize=8);fig.suptitle('Fixed-axis model · analytic and numerical trajectories (h = 0.0125 s)')
    save(fig,'analytic-trajectories.svg')
    with (data/'convergence.csv').open(newline='') as f: co=list(csv.DictReader(f))
    fig,ax=plt.subplots(1,2,figsize=(9.5,4.1),layout='constrained')
    for i,(k,unit,title) in enumerate((('theta_rad','rad','Angle'),('omega_rad_s','rad/s','Angular velocity'))):
        for m in ('euler','rk4'):
            v=[r for r in co if (r['case'],r['solver'],r['quantity'])==('R02',m,k)]
            x=[float(r['step_s']) for r in v];y=[float(r['max_abs_common']) for r in v]
            p=float(v[-1]['p_from_previous_coarser_step']); ax[i].loglog(x,y,'o-',color=color[m],label=f'{m.upper()} · finest pair p={p:.2f}')
        ax[i].set(xlabel='Integrator step (s)',ylabel=f'Max absolute error ({unit})',title=title);ax[i].grid(which='both',alpha=.2);ax[i].legend(fontsize=8)
    fig.suptitle('R02 cosine torque · shared 0.1 s comparison grid')
    save(fig,'convergence.svg')
    for c,filename in [('C00','feedback-tracking.svg'),('C01','constant-disturbance.svg')]:
        a=rows[c,'pd','rk4'];b=rows[c,'no_feedback','rk4']
        fig,ax=plt.subplots(2,2,figsize=(10.4,6.7),layout='constrained')
        for i,(k,ref,label) in enumerate(traces):
            for j,series in enumerate((a,b)):
                ax[i,j].plot([float(v['t_s']) for v in series],[float(v[ref]) for v in series],
                             color='#15181c',lw=2,label='Analytic')
                xy(ax[i,j],series,k,'RK4',color=color['rk4' if j==0 else 'euler'],ls='--')
                ax[i,j].set(xlabel='Offline time (s)',ylabel=label);ax[i,j].grid(alpha=.2)
            if i==0:
                ax[i,0].axhline(float(a[0]['target_rad']),label='Target',color='#556b2f',ls=':')
                if c=='C01':ax[i,0].axhline(float(a[0]['equilibrium_rad']),label='Theoretical equilibrium',color='#a04a17',ls='-.')
        ax[0,0].set_title('PD feedback');ax[0,1].set_title('Same initial state · no feedback')
        for v in ax[0,:]:v.legend(fontsize=8)
        fig.suptitle('C00 · constant target, zero disturbance' if c=='C00' else 'C01 · constant 0.2 N·m synthetic disturbance')
        save(fig,filename)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('data',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    make_graphs(a.data,a.out)


if __name__=='__main__': main()
