"""Fail closed on E03 data or parameter mismatches, without SITL dependencies."""
import importlib.util
from pathlib import Path
import tempfile
import unittest


EXPERIMENTS = Path(__file__).resolve().parents[1] / 'prototypes/p02-flight-sim/experiments'


def load(name):
    spec=importlib.util.spec_from_file_location(name,EXPERIMENTS/f'{name}.py')
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


wind=load('e03_wind')
analysis=load('analyze_e03')


class WindParameterTests(unittest.TestCase):
    def setUp(self):
        self.e02={f'P{i}':0. for i in range(wind.E02_COUNT-3)}
        self.e02.update(SIM_WIND_SPD=0., SIM_WIND_T=0., ARMING_SKIPCHK=0.)
        self.e03=self.e02 | {'SIM_WIND_T':1.,'SIM_WIND_SPD':2.}

    def test_only_declared_profile_and_wind_change_allowed(self):
        changes=wind.check_snapshot(self.e02,self.e03,2)
        self.assertEqual(changes,{'SIM_WIND_T':[0.,1.],'SIM_WIND_SPD':[0.,2.]})
        for delta in ({'SIM_WIND_SPD':4.},{'SIM_WIND_T':0.},{'ARMING_SKIPCHK':1.}):
            with self.subTest(delta=delta), self.assertRaisesRegex(ValueError,'mismatch'):
                wind.check_snapshot(self.e02,self.e03|delta,2)

    def test_missing_snapshot_entry_is_not_okay(self):
        del self.e03['ARMING_SKIPCHK']
        with self.assertRaisesRegex(ValueError,'parameter set'):
            wind.check_snapshot(self.e02,self.e03,2)

    def test_nonfinite_or_duplicate_params_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'sample.parm'
            for content in ('SIM_WIND_SPD nan\n','SIM_WIND_T 1\nSIM_WIND_T 1\n'):
                p.write_text(content)
                with self.subTest(content=content), self.assertRaises(ValueError):
                    wind.read_params(p)


class WindAnalysisTests(unittest.TestCase):
    def test_missing_nonfinite_and_out_of_order(self):
        for rows,msg in (([(0.,0.)],'missing'), ([(0.,0.),(.5,float('nan'))],'non-finite'),
                         ([(0.,0.),(.8,1.),(.4,1.)],'duplicate'), ([(0.,0.),(2.,0.)],'not covered')):
            with self.subTest(rows=rows), self.assertRaisesRegex(ValueError,msg):
                analysis.coverage(rows,(0,2))

    def test_excursion_keeps_original_window(self):
        data=[(0,9.5),(.5,8.8),(1,8.7),(1.5,9.2),(2,9.3),(2.5,11.1),(3,11.2)]
        out=analysis.band_changes(data,(0,3))
        self.assertEqual(out[0],dict(exit_boot_s=.5,reenter_boot_s=1.5,min_m=8.7,max_m=8.8,observed_duration_s=1))
        self.assertIsNone(out[1]['reenter_boot_s'])
        self.assertEqual(out[1]['observed_duration_s'],.5)

    def test_interpolation_never_extrapolates_or_bridges_gap(self):
        s=[(0,10),(.25,12),(.75,9)]
        self.assertEqual(analysis.interpolate(s,.125),11)
        self.assertIsNone(analysis.interpolate(s,.4))
        self.assertIsNone(analysis.interpolate(s,1))
        self.assertEqual(analysis.as_signed_angle(359-1),-2)


if __name__=='__main__':
    unittest.main()
