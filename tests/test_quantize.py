import unittest

from gaugewire.quantize.contracts import EncodeError
from gaugewire.quantize.service import compare_steps, decode_code, eligible_ranges, encode, make_dial, round_grid


class TestQuantize(unittest.TestCase):
    def test_signed_ties_are_nearest_even(self):
        rounded=[round_grid(delta,2) for delta in range(-7,8,2)]
        self.assertEqual(rounded,[-4,-2,-2,0,0,2,2,4])

    def test_negative_endpoint_never_uses_missing_sentinel(self):
        rows=encode([['lower',-248,'fine'],['miss',None,'fine']],6,2)
        self.assertEqual(rows,[{'id':'lower','code':-127,'state':'ready'}, {'id':'miss','code':-128,'state':'missing'}])
        self.assertEqual(decode_code(make_dial(6,2),-127),-248)

    def test_reserved_and_outside_codes_are_rejected(self):
        for invalid in (128,-128,-129,True,0.0):
            with self.subTest(invalid=invalid),self.assertRaises(EncodeError):
                decode_code(make_dial(0,2),invalid)

    def test_dial_requires_compatible_center_and_step(self):
        for center,step in ((1,0),(1,3),(1,2.0), (True,4),(1_000_001,2)):
            with self.subTest(center=center,step=step),self.assertRaises(EncodeError):
                make_dial(center,step)

    def test_estimate_rounding_and_range_separate_failure_origins(self):
        reports=compare_steps([['a',12,'fine'],['b',306,'survey'],['c',None,'fine']],6)
        self.assertEqual(reports[0]['counts'],{'rounding':0,'range':1,'missing':1,'eligible':1})
        self.assertEqual(reports[1]['counts'],{'rounding':1,'range':0,'missing':1,'eligible':1})
        self.assertEqual(reports[0]['checks'][1]['unbounded_code'],150)
        self.assertEqual(reports[1]['checks'][0]['error'],2)

    def test_reconstruction_range_uses_signed_endpoint(self):
        self.assertEqual(eligible_ranges(20,4),{'lowest':-488,'highest':528,'step':4,'missing_code':-128})
