"""E05 physical units and scope regression tests (no SITL or control dependency)."""
import math
from pathlib import Path
import sys
import unittest

E=Path(__file__).resolve().parents[1]/'prototypes/p02-flight-sim/experiments'
if str(E) not in sys.path: sys.path.insert(0,str(E))
from e05_probe import agl, compare_environment_params
from standard_atmosphere import atmosphere,pressure_rk4,R


class AtmosphereTests(unittest.TestCase):
    def test_standard_points_units_and_independent_integration(self):
        points=(atmosphere(0),atmosphere(2500),atmosphere(5000))
        self.assertEqual(points[0]['pressure_pa'],101325)
        self.assertEqual(points[0]['temperature_k'],288.15)
        self.assertAlmostEqual(points[1]['temperature_k'],271.90,places=6)
        self.assertAlmostEqual(points[2]['temperature_k'],255.65,places=6)
        for row,target in zip(points,(1.2250,.9569,.7361)):
            self.assertAlmostEqual(row['density_kg_m3'],target,delta=.0002)
            self.assertAlmostEqual(row['pressure_pa']/1000,row['pressure_kpa'],places=9)
            self.assertAlmostEqual(row['density_kg_m3']*R*row['temperature_k'],row['pressure_pa'],places=6)
            self.assertAlmostEqual(row['pressure_pa'],pressure_rk4(row['msl_m']),places=6)
        for key in ('pressure_pa','temperature_k','density_kg_m3'):
            self.assertGreater(points[0][key],points[1][key]);self.assertGreater(points[1][key],points[2][key])

    def test_bad_height_and_msl_agl_are_distinct(self):
        for h in (-1,11000.001,math.nan,math.inf,'1'):
            with self.subTest(h=h), self.assertRaises(ValueError): atmosphere(h)
        self.assertEqual(agl(5010,5000),10)
        self.assertEqual(agl(2500,2500),0)
        self.assertEqual(agl(10,0),10)
        self.assertLess(atmosphere(5010)['density_kg_m3'],atmosphere(5000)['density_kg_m3'])

    def test_e05_allows_measured_baro_calibration_only(self):
        ref={f'PARAM{i}':i for i in range(1366)} | {'BATT_FS_LOW_ACT':0,'SIM_WIND_T':0,
             'BARO1_GND_PRESS':101143,'BARO2_GND_PRESS':101145}
        measured=ref | {'BARO1_GND_PRESS':54047,'BARO2_GND_PRESS':54048}
        self.assertEqual(set(compare_environment_params(measured,ref,5000)),{'BARO1_GND_PRESS','BARO2_GND_PRESS'})
        for change in ({'BATT_FS_LOW_ACT':1},{'SIM_WIND_T':1},{'BARO2_GND_PRESS':100000}):
            with self.subTest(changed=change),self.assertRaises(ValueError):
                compare_environment_params(measured|change,ref,5000)
