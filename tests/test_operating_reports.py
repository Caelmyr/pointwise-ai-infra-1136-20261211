import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from gaugewire.calibration.contracts import CalibrationError
from gaugewire.intake.contracts import InputError
from gaugewire.journal.contracts import JournalError
from gaugewire.journal.service import Journal, archive_status, save_issue
from gaugewire.receiver.contracts import PacketError
from gaugewire.receiver.service import encode, report
from gaugewire.transport.service import execute


class TestOperatingReports(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)
        self.log=Journal(self.root/'survey.json')
        self.send('load',batch='center',shard='large',bins=[[-2,1],[6,8],[9,1]])
        self.send('load',batch='center',shard='small',bins=[[3,1],[6,2],[8,1]])
        self.send('calibrate',batch='center')
        self.send('queue',run='route',segments={
            'morning':[['pump',10,'fine'],['case',-2,'survey'],['empty',None,'fine']],
            'evening':[['reading',12,'fine'],['far',306,'survey']],
            'last':[],
        })
        self.first={'run':'route','segment':'morning'}

    def send(self,action,**data):
        return execute(self.log,action,data)

    def test_frequency_tracks_all_shards_without_double_counted_coordinates(self):
        output=self.send('frequency',batch='center',point=6)
        self.assertEqual(output['found'],[{'shard':'large','frequency':8},{'shard':'small','frequency':2}])
        self.assertEqual(output['population_at_coordinate'],10)
        self.assertEqual(output['inventory']['readings'],14)
        self.assertEqual(output['inventory']['shards'],2)
        self.assertEqual(output['inventory']['sources'][0]['low'],-2)
        none=self.send('frequency',batch='center',point=7)
        self.assertEqual(none['population_at_coordinate'],0)
        self.assertEqual(none['found'],[])
        with self.assertRaises(InputError):
            self.send('frequency',batch='center',point=True)

    def test_histogram_is_half_open_and_counts_outer_tails(self):
        wide=self.send('histogram',batch='center',edges=[0,6,8,9])
        self.assertEqual(wide['total'],14)
        self.assertEqual(wide['below'],1)
        self.assertEqual(wide['above_or_equal'],1)
        self.assertEqual(wide['bins'],[
            {'lower':0,'upper':6,'frequency':1},
            {'lower':6,'upper':8,'frequency':10},
            {'lower':8,'upper':9,'frequency':1},
        ])
        for edges in ([0,0], [2,1], [0,2,1], ['0',3], [-1], True):
            with self.subTest(edges=edges), self.assertRaises(CalibrationError):
                self.send('histogram',batch='center',edges=edges)

    def test_rank_report_and_candidate_median_use_weighted_population(self):
        facts=self.send('ranks',batch='center',fractions=[[1,2],[0,1],[1,1],[1,10]])
        self.assertEqual(facts['population'],14)
        self.assertEqual([row['value'] for row in facts['positions']],[6,-2,9,3])
        for point,expected in [(6,True),(8,False),(-2,False)]:
            record=self.send('median-check',batch='center',point=point)
            self.assertEqual(record['owns_median'],expected)
            self.assertEqual(record['index'],6)
            self.assertEqual(record['below']+record['equal']+record['above'],14)
        for example in ([[2,1]], [[0,0]], [[True,1]], [[1]], []):
            with self.subTest(example=example),self.assertRaises(CalibrationError):
                self.send('ranks',batch='center',fractions=example)

    def test_closed_coverage_reports_sources_and_shared_total(self):
        rows=self.send('coverage-detail',batch='center',band=[3,8])
        self.assertEqual(rows['bounds'],[3,8])
        self.assertEqual(rows['totals'],{'below':1,'inside':12,'above':1})
        self.assertEqual(rows['sources'][0],{'below':1,'inside':8,'above':1,'source':'large','population':10})
        self.assertEqual(rows['sources'][1],{'below':0,'inside':4,'above':0,'source':'small','population':4})
        profile=self.send('profile',batch='center',step=2)
        self.assertEqual(profile['spread']['input_range'],[-2,9])
        self.assertEqual(profile['spread']['fine']['inside'],14)
        self.assertEqual(profile['per_shard_midpoint'],{'large':6,'small':6})

    def test_operator_grade_views_retain_missing_records_and_original_readings(self):
        result=self.send('itinerary',run='route',grades=['fine'])
        earliest=next(row for row in result['planned'] if row['segment']=='morning')
        self.assertEqual(earliest['counts'],{'fine':2,'survey':0})
        self.assertEqual(earliest['extents']['fine'],{'count':2,'missing':1,'lowest':10,'highest':10})
        self.assertEqual(earliest['extents']['survey'],{'count':0,'missing':0,'lowest':None,'highest':None})
        self.assertEqual(result['waiting'],['evening','last','morning'])
        with self.assertRaises(InputError):
            self.send('itinerary',run='route',grades=['special'])
        item=self.send('reading',run='route',reading='reading',step=4)
        self.assertFalse(item['valid'])
        self.assertEqual(item['grid'],{'reading':12,'lower_grid':10,'upper_grid':14,'rounded_code':2})
        self.assertEqual(item['nominal']['error'],2)
        self.assertEqual(self.send('reading',run='route',reading='empty',step=4)['state'],'missing')

    def test_grid_intervals_exclude_odd_tie_and_preserve_fine_gaps(self):
        fine=self.send('grid',grade='fine',step=4)
        survey=self.send('grid',grade='survey',step=4)
        self.assertEqual(fine['header'],[6,4])
        self.assertEqual((fine['accepted'],fine['gaps']),(765,254))
        self.assertEqual(survey['gaps'],0)
        center=survey['intervals'][127]
        self.assertEqual(center,{'code':0,'coordinate':6,'first':4,'last':8})
        self.assertEqual(survey['intervals'][128],{'code':1,'coordinate':10,'first':9,'last':11})

    def test_recommendation_scope_drops_issued_segments_from_review(self):
        first=self.send('round-review',run='route')
        self.assertEqual(set(first['segments']),{'morning','evening','last'})
        self.assertEqual(first['options'][0]['counts']['eligible'],3)
        self.send('issue',**self.first)
        pending=self.send('round-review',run='route')
        self.assertEqual(pending['segments'],['evening','last'])
        self.assertEqual(pending['options'][0]['ready_by_grade'],{'fine':1,'survey':0})
        self.assertEqual(pending['options'][1]['ready_by_grade'],{'fine':0,'survey':1})
        itinerary=self.send('itinerary',run='route')
        self.assertEqual(itinerary['states'],{'ready':2,'missing':1,'review':0})
        self.assertNotIn('morning',itinerary['waiting'])

    def test_signed_packet_reports_compare_source_and_copy_digest(self):
        issued=self.send('issue',**self.first)
        digest=hashlib.sha256(base64.b64decode(issued['packet'])).hexdigest()
        compared=self.send('audit',**self.first)
        self.assertEqual(compared['unplanned'],[])
        self.assertEqual(compared['receipt']['sha256'],digest)
        self.assertEqual(compared['header'],[6,2])
        items={row['id']:row for row in compared['rows']}
        self.assertEqual(items['case']['error'],0)
        self.assertIsNone(items['empty']['recovered'])
        self.assertIsNone(items['empty']['error'])
        self.assertEqual(items['pump']['reading'],items['pump']['recovered'])
        copy_status=self.send('verify-copy',**self.first)
        self.assertTrue(copy_status['verified'])
        self.assertEqual(copy_status['expected'],digest)
        self.assertEqual(copy_status['observed']['sha256'],digest)

    def test_inspector_can_recover_one_address_or_an_inclusive_band(self):
        self.send('issue',**self.first)
        row=self.send('packet-row',reading='pump',**self.first)
        self.assertEqual(row,{'id':'pump','code':2,'state':'ready','value':10,'header':[6,2]})
        with self.assertRaisesRegex(PacketError,'does not contain'):
            self.send('packet-row',reading='outside',**self.first)
        band=self.send('receiver-band',lower=-2,upper=-2,**self.first)
        self.assertEqual([row['id'] for row in band['rows']],['case'])
        self.assertEqual(band['skipped'],{'outside':1,'missing':1,'review':0})
        extents=self.send('packet-range',**self.first)
        self.assertEqual(extents['low']['id'],'case')
        self.assertEqual(extents['high']['id'],'pump')
        self.assertEqual(extents['span'],12)
        self.assertEqual(extents['ready'],2)
        for lower,upper in [(8,2),(False,10),(6,7.0)]:
            with self.subTest(lower=lower,upper=upper),self.assertRaises(PacketError):
                self.send('receiver-band',lower=lower,upper=upper,**self.first)

    def test_revision_reports_retain_both_fixture_batches_after_reopen(self):
        self.send('issue',**self.first)
        self.send('load',batch='after',shard='new',bins=[[20,4]])
        second_reference=self.send('calibrate',batch='after')
        self.send('queue',run='new',segments={'entry':[['new',22,'fine']]})
        self.send('issue',run='new',segment='entry')
        restarted=Journal(self.log.path)
        revisions=execute(restarted,'revisions',{})
        self.assertEqual(revisions['active'],second_reference)
        self.assertEqual(revisions['revisions'],[
            {'revision':3,'packets':['route/morning'],'batches':['center']},
            {'revision':5,'packets':['new/entry'],'batches':['after']},
        ])
        older=execute(restarted,'calibration-use',{'batch':'center'})
        self.assertEqual(older['formats'],[{'header':[6,2],'packets':['route/morning']}])
        self.assertEqual(self.send('calibration-use',batch='after')['formats'],[{'header':[20,2],'packets':['new/entry']}])
        self.assertTrue(archive_status(restarted)['exists'])
        self.assertGreater(archive_status(restarted)['size'],0)

    def test_index_rejects_unknown_schedule_and_wrong_packet_identity(self):
        original=self.log.path.read_bytes()
        scenarios=[('outside/new',{'revision':3,'run':'outside','segment':'new'},'schedule'),
                   ('route/morning',{'revision':100,'run':'route','segment':'morning'},'revision'),
                   ('route/morning',{'revision':3,'run':'wrong','segment':'morning'},'identity')]
        for key, receipt, expected in scenarios:
            with self.subTest(key=key, receipt=receipt),self.assertRaisesRegex(JournalError,expected):
                with self.log.edit() as snapshot:
                    save_issue(snapshot,key,'not-relevant-to-index-check',receipt)
            self.assertEqual(self.log.path.read_bytes(),original)

    def test_issued_only_reports_do_not_confuse_empty_ready_sets(self):
        self.send('issue',run='route',segment='last')
        plain=self.send('packet-range',run='route',segment='last')
        self.assertEqual(plain,{'header':[6,2],'low':None,'high':None,'ready':0,'span':None})
        audited=self.send('audit',run='route',segment='last')
        self.assertEqual(audited['states'],{'ready':0,'missing':0,'review':0})
        self.assertEqual(audited['rows'],[])
        self.assertEqual(self.send('itinerary',run='route')['waiting'],['evening','morning'])

    def test_reference_readback_detects_missing_and_unplanned_identities(self):
        draft={'run':'r','batch':'ref','segment':'near','center':6,'step':2,'rows':[
            {'id':'expected','state':'review','code':None}, {'id':'extra','state':'ready','code':3},
        ]}
        review=report(encode(draft),[['expected',900,'survey'],['absent',40,'fine']])
        self.assertEqual(review['unplanned'],['extra'])
        self.assertEqual(review['rows'],[
            {'id':'expected','status':'review','reading':900,'grade':'survey','recovered':None,'error':None},
            {'id':'absent','status':'not_in_packet'},
        ])

    def test_reviewed_archive_metadata_stays_distinct_from_visible_json(self):
        previous=self.send('issue',**self.first)
        preview=json.loads(base64.b64decode(previous['packet']))
        snapshot=self.log.read()
        self.assertEqual(snapshot['headers']['route/morning']['header'],[6,2])
        self.assertEqual(snapshot['headers']['route/morning']['bytes'],len(base64.b64decode(previous['packet'])))
        self.assertEqual(preview['batch'],'center')
        preview['center']=0
        self.assertEqual(self.send('read',**self.first),previous)
        self.assertEqual(self.send('verify-copy',**self.first)['header'],[6,2])
