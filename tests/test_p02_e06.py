"""E06 numerical and interface regression; no simulator dependencies."""
import math
from pathlib import Path
import sys
import unittest

E=Path(__file__).resolve().parents[1]/'prototypes/p02-flight-sim/experiments'
if E.is_dir() and str(E) not in sys.path: sys.path.insert(0,str(E))
from e06_integrators import Grid, solve
from e06_model import Equation, PD, RigidAxis, constant
from run_e06 import STEPS, fine_reference_pass, sample, summarize, trials


class E06Tests(unittest.TestCase):
    def test_nonpositive_and_nonfinite_inertia(self):
        for j in (0,-1,math.nan,math.inf,True):
            with self.subTest(j=j),self.assertRaises(ValueError): RigidAxis(j)

    def test_illegal_step_or_duration(self):
        for t,h in ((1,0),(1,-1),(1,math.nan),(1,math.inf),(1,'0.1'),(math.inf,.1),(0,.1)):
            with self.subTest(t=t,h=h),self.assertRaises(ValueError): Grid.of(t,h)

    def test_grid_endpoint_and_noninteger_grid(self):
        for h in STEPS:
            g=Grid.of(4,h);self.assertEqual(g.time(g.count),4.)
            self.assertEqual(g.count//g.stride_for(.1),40)
        with self.assertRaisesRegex(ValueError,'time grid'): Grid.of(1,.3)
        with self.assertRaisesRegex(ValueError,'grid'): Grid.of(1,.05).stride_for(.03)
        with self.assertRaisesRegex(ValueError,'outside grid'): Grid.of(4,.1).time(41)

    def test_initial_state_nonfinite(self):
        for x in ((math.nan,0.),(0.,math.inf),(0.,)):
            with self.subTest(x=x),self.assertRaisesRegex(ValueError,'initial state'):
                solve(lambda _t,_x:(0.,0.),x,Grid.of(1,.1),'rk4')

    def test_input_nonfinite_is_rejected_in_rk4_stage(self):
        eq=Equation(RigidAxis(1),lambda t,_x:math.inf if t==.05 else 0.,constant(0.))
        with self.assertRaisesRegex(ValueError,'input torque'):
            solve(eq,(0.,0.),Grid.of(1,.1),'rk4')

    def test_net_torque_overflow(self):
        eq=Equation(RigidAxis(1),constant(1e308),constant(1e308))
        with self.assertRaisesRegex(ValueError,'net torque'):
            solve(eq,(0.,0.),Grid.of(1,.1),'euler')

    def test_invalid_solver(self):
        with self.assertRaisesRegex(ValueError,'unsupported solver'):
            solve(lambda _t,_x:(0.,0.),(0.,0.),Grid.of(1,.1),'unknown')

    def test_nonfinite_computed_state(self):
        with self.assertRaisesRegex(ValueError,'computed state'):
            solve(lambda _t,_x:(1e308,1e308),(1e308,1e308),Grid.of(10,10),'euler')

    def test_euler_constant_torque_signed_error(self):
        tr=next(t for t in trials() if t.case=='R01')
        e=solve(tr.equation,tr.initial,Grid.of(4,.1),'euler')[-1]
        a=tr.exact(4.)
        self.assertAlmostEqual(e[0]-a[0],-.1,places=12)
        self.assertAlmostEqual(e[1],a[1],places=12)

    def test_feedback_sign_and_continuous_energy_identity(self):
        p=PD(.3,4.,2.8);m=RigidAxis(1.)
        self.assertGreater(p(0,(-.1,0.)),0)
        self.assertLess(p(0,(.7,0.)),0)
        for d in (0.,.2):
            q=p.equilibrium(d);self.assertAlmostEqual(m.derivative((q,0.),p(0,(q,0.)),d)[1],0.)
            x=(.15,-.6);thetad,omegad=m.derivative(x,p(0,x),d)
            gradient_dot_f=p.kp*(x[0]-q)*thetad+m.inertia*x[1]*omegad
            self.assertAlmostEqual(gradient_dot_f,-p.kd*x[1]**2)

    def test_reference_guard_catches_reversed_feedback_and_bad_reference(self):
        from dataclasses import replace
        tr=next(t for t in trials() if t.key==('C00','pd'));g=Grid.of(8,STEPS[-1]);h=float(g.step)
        good=solve(tr.equation,tr.initial,g,'rk4')
        bad_eq=Equation(tr.equation.plant,lambda t,x:-tr.equation.command(t,x),tr.equation.disturbance)
        bad=solve(bad_eq,tr.initial,g,'rk4')
        biased=replace(tr,exact=lambda t:(tr.exact(t)[0]+.01,tr.exact(t)[1]))
        def compare(trial,values):
            rows=[sample(trial,'rk4',h,g.time(i),x) for i,x in enumerate(values)]
            return fine_reference_pass(summarize(trial,rows,g.stride_for(.1)))
        self.assertTrue(compare(tr,good))
        self.assertFalse(compare(tr,bad))
        self.assertFalse(compare(biased,good))

    def test_closed_form_initial_conditions(self):
        for tr in trials():
            x=tr.exact(0.)
            self.assertAlmostEqual(x[0],tr.initial[0]);self.assertAlmostEqual(x[1],tr.initial[1])

    def test_repeat_identical_states_with_same_contract(self):
        tr=next(t for t in trials() if t.case=='R02');g=Grid.of(4,.025)
        for method in ('euler','rk4'):
            self.assertEqual(solve(tr.equation,tr.initial,g,method),solve(tr.equation,tr.initial,g,method))
