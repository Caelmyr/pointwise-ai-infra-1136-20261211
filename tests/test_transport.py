import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gaugewire.journal.service import Journal
from gaugewire.transport.service import bench, demo, dispatch, replay


class TestTransport(unittest.TestCase):
    def test_routes_and_health_discover_main_operations(self):
        log=Journal('absent.json')
        self.assertTrue(dispatch(log,'GET','/healthz').body['ready'])
        paths=dispatch(log,'GET','/routes').body['actions']
        self.assertIn('/records/issue',paths)
        self.assertIn('/records/receive',paths)
        self.assertEqual(dispatch(log,'GET','/records/issue').status,405)
        self.assertEqual(dispatch(log,'POST','/unknown').status,404)

    def test_bad_arguments_do_not_create_state(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'state.json'
            response=dispatch(Journal(path),'POST','/records/load',{'batch':'one'})
            self.assertEqual(response.status,422)
            self.assertFalse(path.exists())

    def test_bench_runs_real_frequencies_and_reports_metrics(self):
        report=bench(30)
        self.assertEqual(report['input_bins'],30)
        self.assertEqual(report['profile']['distinct_bins'],30)
        self.assertGreater(report['p95_ms'],0)
        self.assertGreater(report['peak_bytes'],0)
        self.assertGreater(report['bins_per_second'],0)

    def test_replay_is_reproducible(self):
        self.assertEqual(replay(4,51),replay(4,51))
        self.assertEqual(replay(3,31)['cases'],3)
        with self.assertRaises(ValueError):
            replay(0,51)

    def test_demo_results_are_actually_decoded(self):
        product=demo()
        self.assertEqual(product['calibration']['center'],22)
        self.assertEqual(product['received']['header'],[22,2])
        self.assertEqual(product['received']['rows'][0]['value'],28)
        self.assertEqual(product['ledger']['issued'],1)

    def test_cli_separate_process_retains_reloaded_calibration(self):
        src=Path(__file__).resolve().parents[1]/'src'
        env=dict(os.environ,PYTHONPATH=str(src),PYTHONDONTWRITEBYTECODE='1')
        with tempfile.TemporaryDirectory() as folder:
            log=Path(folder)/'crew.json'
            command=[sys.executable,'-m','gaugewire','--log',str(log)]
            subprocess.run(command+['load','{"batch":"rack","shard":"arm","bins":[[6,4]]}'],env=env,
                           capture_output=True,check=True)
            done=subprocess.run(command+['calibrate','{"batch":"rack"}'],env=env,capture_output=True,check=True)
            self.assertEqual(json.loads(done.stdout)['center'],6)
