"""Fixed-grid two-state Euler/RK4 integration; equation is an injected callable."""
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable

from e06_model import State, finite, state

Derivative = Callable[[float, State], State]
METHODS=('euler','rk4')


@dataclass(frozen=True)
class Grid:
    step: Fraction
    count: int

    @classmethod
    def of(cls,duration: float,h: float):
        t=finite(duration,'duration');dt=finite(h,'step')
        if t<=0 or dt<=0:
            raise ValueError('duration and step must be positive')
        step=Fraction(str(h)); n=Fraction(str(duration))/step
        if n.denominator!=1 or not 1<=n<=100_000:
            raise ValueError('inconsistent or excessive time grid (expected 1..100000 integer steps)')
        return cls(step,int(n))

    def __post_init__(self):
        if not isinstance(self.step,Fraction) or self.step<=0 or type(self.count) is not int or not 1<=self.count<=100_000:
            raise ValueError('invalid grid')

    def time(self,i: int) -> float:
        if type(i) is not int or not 0<=i<=self.count:
            raise ValueError('time index outside grid')
        return finite(float(self.step*i),'grid time')

    def stride_for(self,common_h: float) -> int:
        common=Grid.of(self.time(self.count),common_h)
        stride=common.step/self.step
        if stride.denominator!=1 or self.count!=common.count*stride:
            raise ValueError('inconsistent common and native time grids')
        return int(stride)


def plus(x,k,h):
    return state((x[0]+h*k[0],x[1]+h*k[1]),'computed state')


def solve(fun: Derivative,initial: State,grid: Grid,method: str) -> list[State]:
    if method not in METHODS:
        raise ValueError(f'unsupported solver: {method!r}')
    x=state(initial,'initial state'); out=[x];h=finite(float(grid.step),'integration step')
    if h<=0:
        raise ValueError('integration step underflowed')
    for i in range(grid.count):
        t=grid.time(i)
        if method=='euler':
            x=plus(x,state(fun(t,x),'Euler slope'),h)
        else:
            mid=finite(float((i+Fraction(1,2))*grid.step),'midpoint time')
            k1=state(fun(t,x),'RK4 slope k1')
            k2=state(fun(mid,plus(x,k1,h/2)),'RK4 slope k2')
            k3=state(fun(mid,plus(x,k2,h/2)),'RK4 slope k3')
            k4=state(fun(grid.time(i+1),plus(x,k3,h)),'RK4 slope k4')
            slope=state(tuple((a+2*b+2*c+d)/6 for a,b,c,d in zip(k1,k2,k3,k4)),'RK4 combined slope')
            x=plus(x,slope,h)
        out.append(x)
    return out
