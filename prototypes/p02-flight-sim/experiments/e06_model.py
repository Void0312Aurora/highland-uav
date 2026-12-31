"""Pure fixed-axis rigid-body dynamics and optional synthetic PD torque."""
from dataclasses import dataclass
from math import isfinite
from typing import Callable

State = tuple[float, float]
Torque = Callable[[float, State], float]


def finite(value, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value,(int,float)):
        raise ValueError(f'{label}: expected finite real number')
    try:
        x=float(value)
    except OverflowError as exc:
        raise ValueError(f'{label}: expected finite real number') from exc
    if not isfinite(x):
        raise ValueError(f'{label}: expected finite real number')
    return x


def state(x, label='state') -> State:
    if not isinstance(x,(tuple,list)) or len(x)!=2:
        raise ValueError(f'{label}: expected (theta, omega)')
    return finite(x[0],f'{label}.theta'),finite(x[1],f'{label}.omega')


@dataclass(frozen=True)
class RigidAxis:
    inertia: float

    def __post_init__(self):
        if finite(self.inertia,'J')<=0:
            raise ValueError('J must be positive')

    def derivative(self,x: State,u: float,d: float) -> State:
        theta,omega=state(x)
        total=finite(finite(u,'u')+finite(d,'d'),'net torque')
        return omega,finite(total/self.inertia,'angular acceleration')

    def momentum(self,x: State) -> float:
        return finite(self.inertia*state(x)[1],'angular momentum')

    def kinetic_energy(self,x: State) -> float:
        omega=state(x)[1]
        return finite(.5*self.inertia*omega*omega,'kinetic energy')


@dataclass(frozen=True)
class PD:
    target: float
    kp: float
    kd: float

    def __post_init__(self):
        finite(self.target,'target')
        if finite(self.kp,'kp')<=0 or finite(self.kd,'kd')<0:
            raise ValueError('PD needs positive kp and nonnegative kd')

    def __call__(self,t: float,x: State) -> float:
        theta,omega=state(x)
        return finite(self.kp*(self.target-theta)-self.kd*omega,'PD torque')

    def equilibrium(self,d: float) -> float:
        return finite(self.target+finite(d,'d')/self.kp,'equilibrium')

    def energy(self,plant: RigidAxis,x: State,d: float) -> float:
        e=state(x)[0]-self.equilibrium(d)
        return finite(plant.kinetic_energy(x)+.5*self.kp*e*e,'closed-loop energy')


def constant(value: float) -> Torque:
    value=finite(value,'constant torque')
    return lambda _t,_x:value


@dataclass(frozen=True)
class Equation:
    plant: RigidAxis
    command: Torque
    disturbance: Torque

    def loads(self,t: float,x: State) -> tuple[float,float]:
        t=finite(t,'time'); x=state(x)
        return finite(self.command(t,x),'input torque u'),finite(self.disturbance(t,x),'disturbance d')

    def __call__(self,t: float,x: State) -> State:
        return self.plant.derivative(x,*self.loads(t,x))
