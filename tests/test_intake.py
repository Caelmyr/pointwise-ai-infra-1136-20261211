import unittest

from gaugewire.intake.contracts import InputError
from gaugewire.intake.service import histogram, ingest, itinerary, overview, readings, segments, selected


class TestIntake(unittest.TestCase):
    def test_case_reorder_is_same_material(self):
        got={}
        self.assertTrue(ingest(got,'unit',[[4,2],[-1,1],[4,3]]))
        self.assertFalse(ingest(got,'unit',[[-1,1],[4,5]]))
        self.assertEqual(got,{'unit':[[-1,1],[4,5]]})

    def test_shard_conflict_preserves_original(self):
        got={'unit': [[1,9]]}
        with self.assertRaisesRegex(InputError,'does not match'):
            ingest(got,'unit',[[1,1]])
        self.assertEqual(got,{'unit':[[1,9]]})

    def test_histogram_disallows_bad_frequency_and_type(self):
        for value in ([[0,0]], [[0,-1]], [[True,1]], [[1,False]], [[1]], [[1_000_001,1]], {'a':3}):
            with self.subTest(value=value), self.assertRaises(InputError):
                histogram(value)

    def test_overview_contains_empty_shards_and_counted_population(self):
        out=overview({'second':[[4,9],[6,1]],'first':[]})
        self.assertEqual(out['shards'],2)
        self.assertEqual(out['readings'],10)
        self.assertEqual(out['sources'][0],{'shard':'first','bins':0,'weight':0,'low':None,'high':None})
        self.assertEqual(out['sources'][1]['high'],6)

    def test_single_reading_can_be_missing_and_bad_grade_rejected(self):
        self.assertEqual(readings([['press',None,'survey']]),[['press',None,'survey']])
        for rec in (['press',1,'normal'], ['a',1,['fine']],['a',1.5,'fine'],['/',1,'survey']):
            with self.subTest(rec=rec),self.assertRaises(InputError):
                readings([rec])

    def test_schedule_identity_is_global_across_segments(self):
        with self.assertRaisesRegex(InputError,'spans'):
            segments({'one':[['a',-3,'fine']],'two':[['a',-3,'fine']]})
        planned=segments({'one':[['a',0,'fine']],'two':[['b',None,'survey']]})
        self.assertEqual(itinerary(planned)[1],{'segment':'two','rows':1,'counts':{'fine':0,'survey':1},'missing':1,
                                                'extents':{'fine':{'count':0,'missing':0,'lowest':None,'highest':None},
                                                           'survey':{'count':1,'missing':1,'lowest':None,'highest':None}}})
        self.assertEqual(selected(planned,'b'),{'id':'b','segment':'two','reading':None,'grade':'survey'})
        with self.assertRaises(InputError):
            selected(planned,'unseen')
