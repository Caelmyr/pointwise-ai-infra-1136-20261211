import unittest

from gaugewire.calibration.contracts import CalibrationError
from gaugewire.calibration.service import calibrate, characterize, coverage, middle, overlap, ranks


class TestCalibration(unittest.TestCase):
    def test_empty_support_cannot_calibrate(self):
        for batch in ({},{'blank':[]}):
            with self.subTest(batch=batch),self.assertRaises(CalibrationError):
                calibrate(batch)
        self.assertIsNone(characterize({'blank':[]})['profile'])

    def test_integer_weighted_rank_no_expansion(self):
        rows=[(-4,10**12),(1,1),(19,10**12)]
        self.assertEqual(ranks(rows,[(0,1),(1,2),(1,1)]),[-4,1,19])
        self.assertEqual(middle(reversed(rows)),1)

    def test_even_population_selects_lower_middle(self):
        self.assertEqual(middle([(-8,2),(2,2)]),-8)
        self.assertEqual(calibrate({'rig':[[2,2],[-8,2]],'unused':[]}),-8)

    def test_station_profile_merges_frequency_mass(self):
        report=characterize({'x':[[6,4],[0,3]], 'y':[[6,1],[12,3]]})
        self.assertEqual(report['weight_by_shard'],{'x':7,'y':4})
        self.assertEqual(report['profile'],{'low':0,'middle':6,'high':12,'max':12,'distinct_bins':3,'population':11})

    def test_range_counts_include_endpoints(self):
        sample={'rig':[[-3,1],[0,2],[5,7],[6,10]]}
        self.assertEqual(coverage(sample,[0,5]),{'below':1,'inside':9,'above':10})
        for invalid in ([4,0], [True,0],[-1], 'bad'):
            with self.subTest(invalid=invalid),self.assertRaises(CalibrationError):
                coverage(sample,invalid)

    def test_bandwidth_diagnostics_distinguish_grade_tolerances(self):
        report=overlap({'r':[[-256,1],[-255,4],[255,2],[256,8]]},0,2)
        self.assertEqual(report['fine'],{'below':1,'inside':6,'above':8,'window':[-255,255]})
        self.assertEqual(report['survey']['inside'],15)
