from pathlib import Path
import sys
import unittest

E = Path(__file__).resolve().parents[1]/'prototypes/p02-flight-sim/experiments'
if str(E) not in sys.path:
    sys.path.insert(0,str(E))
from e04_checks import classify, lag, validate_clock
from e04_fault import FaultCase, match_echo, compare_parameters, BATT_ACTION
from types import SimpleNamespace


class FaultRegression(unittest.TestCase):
    def test_only_registered_inputs_and_full_baseline(self):
        with self.assertRaisesRegex(ValueError,'Unregistered'):
            FaultCase('not-planned',None)
        ref={f'PARAM{i}':i for i in range(1370)}
        compare_parameters(ref.copy(),ref)
        with self.assertRaisesRegex(ValueError,'parameter change'):
            compare_parameters(ref|{'PARAM3':-1},ref)

    def test_parameter_echo_not_just_a_command_ack(self):
        expected=('SIM_RC_FAIL',1,2)
        self.assertFalse(match_echo(*expected,None))
        frame=SimpleNamespace(get_type=lambda:'PARAM_VALUE',param_id='SIM_RC_FAIL',param_type=2,param_value=1)
        self.assertTrue(match_echo(*expected,frame))
        for key,value in [('param_id','SIM_GPS1_ENABLE'),('param_type',9),('param_value',float('nan'))]:
            with self.subTest(key=key):
                params=vars(frame)|{key:value}
                self.assertFalse(match_echo(*expected,SimpleNamespace(**params)))

    def test_incomplete_evidence_does_not_pass_fault(self):
        self.assertEqual(classify('F01',True,False,True,3,False,True),'input_unconfirmed')
        self.assertEqual(classify('F02',True,True,False,6,False,True),'protection_unobserved')
        self.assertEqual(classify('F01',True,True,True,None,False,True),'automatic_protection_unverified')
        self.assertEqual(classify('F01',True,True,True,3,False,True),'automatic_protection')

    def test_manual_land_and_recovery_not_automatic_protection(self):
        self.assertEqual(classify('F02',True,True,True,2,True,True),'automatic_protection_unverified')
        self.assertEqual(classify('F03',True,True,True,None,True,True),'alert_only')
        self.assertEqual(classify('R02',True,False,False,None,False,True),'nominal_pass')
        self.assertEqual(classify('F02',True,True,False,None,True,True),'protection_unobserved')

    def test_clock_independent_of_frozen_gps_and_no_zero_for_missing(self):
        rows=[dict(event='T_input',boot_ms='4000',clock_age_ms='20',gps_time_usec='1000'),
              dict(event='T_detect',boot_ms='4500',clock_age_ms='30',gps_time_usec='0')]
        validate_clock(rows)
        self.assertEqual(lag(4,4.5),.5)
        self.assertIsNone(lag(4,None))
        with self.assertRaisesRegex(ValueError,'decreasing'):
            validate_clock(rows[::-1])
        with self.assertRaisesRegex(ValueError,'stale'):
            validate_clock([rows[0]|{'clock_age_ms':'1001'}])

    def test_battery_candidate_single_preapproved_change(self):
        ref = {f'PARAM{i}':i for i in range(1369)} | {BATT_ACTION:0}
        changed = ref | {BATT_ACTION:1}
        compare_parameters(changed,ref,batt_land=True)
        compare_parameters(ref,ref) # Default recovery keeps warning only.
        for shot,allowed in ((changed,False),(ref,True),(changed|{'PARAM9':0},True)):
            with self.subTest(allowed=allowed), self.assertRaises(ValueError):
                compare_parameters(shot,ref,batt_land=allowed)

    def test_battery_auto_reason_and_no_manual_command(self):
        self.assertEqual(classify('F03',True,True,True,4,False,True,batt_land=True),'automatic_protection')
        for reason,manual in ((None,False),(2,False),(4,True)):
            self.assertEqual(classify('F03',True,True,True,reason,manual,True,batt_land=True),
                             'automatic_protection_unverified')
        self.assertEqual(classify('F03',True,True,True,None,True,True),'alert_only')
