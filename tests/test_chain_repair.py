"""Regression coverage for the GaugeWire calibration / policy / ticket-lock
chain described in the shift handover brief.

Run with the standard library entry point::

    PYTHONPATH=src python3 -m unittest discover -s tests -v
"""

import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gaugewire.calibration.service import calibrate
from gaugewire.journal.service import Journal
from gaugewire.quantize.service import choose, encode
from gaugewire.receiver.service import open_packet
from gaugewire.transport.service import execute


REF_BINS = [[0, 3], [6, 4], [12, 1]]


def packet_of(blob):
    return json.loads(base64.b64decode(blob))


class TestWholeBatchLowerMedian(unittest.TestCase):
    def test_exact_sample_is_six_on_whole_and_every_cut(self):
        cuts = {
            'whole': {'all': REF_BINS},
            'two_shards': {'a': [[0, 3], [6, 2]], 'b': [[6, 2], [12, 1]]},
            'three_shards': {'x': [[0, 3]], 'y': [[6, 4]], 'z': [[12, 1]]},
            'reversed_rows': {'mix': [[12, 1], [6, 4], [0, 3]]},
            'merged_duplicate_rows': {'mix': [[12, 1], [6, 2], [0, 3], [6, 2]]},
        }
        for name, shards in cuts.items():
            with self.subTest(cut=name):
                self.assertEqual(calibrate(shards), 6)

    def test_ledger_chain_is_order_and_retransmit_invariant(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Journal(Path(folder) / 'chain.json')
            send = lambda action, **payload: execute(log, action, payload)
            send('load', batch='ref', shard='d0', bins=[[0, 3], [6, 2]])
            send('load', batch='ref', shard='d1', bins=[[12, 1], [6, 2]])
            self.assertEqual(send('calibrate', batch='ref')['center'], 6)
            # Legal identical retransmission (row order swapped) is a no-op.
            again = send('load', batch='ref', shard='d0', bins=[[6, 2], [0, 3]])
            self.assertFalse(again['changed'])
            # Conflicting same-shard input is rejected and the original stays.
            with self.assertRaisesRegex(ValueError, 'does not match'):
                send('load', batch='ref', shard='d0', bins=[[0, 3], [6, 3]])
            mass = send('frequency', batch='ref', point=6)
            self.assertEqual(mass['population_at_coordinate'], 4)
            self.assertEqual(send('status')['revision'], 3)


class TestDeterministicIssuancePolicy(unittest.TestCase):
    def test_example_tradeoff_picks_finer_step_on_tie(self):
        rows = [['fine12', 12, 'fine'], ['survey306', 306, 'survey'],
                ['lost', None, 'survey']]
        # step 2: only fine 12 is compliant (306 needs code 150 > 127)
        self.assertEqual(choose(rows, 6), 2)
        packet_rows = encode(rows, 6, 2)
        self.assertEqual(packet_rows, [
            {'id': 'fine12', 'code': 3, 'state': 'ready'},
            {'id': 'survey306', 'code': None, 'state': 'review'},
            {'id': 'lost', 'code': -128, 'state': 'missing'},
        ])

    def test_over_tolerance_fine_round_is_not_delivered(self):
        # center 6 / step 4 turns fine reading 12 into code 2 -> 14, error 2
        # which exceeds the fine allowance of 1.
        self.assertEqual(encode([['fine12', 12, 'fine']], 6, 4),
                         [{'id': 'fine12', 'code': None, 'state': 'review'}])
        # The same reading is exact on step 2 (code 3 -> 12).
        self.assertEqual(encode([['fine12', 12, 'fine']], 6, 2),
                         [{'id': 'fine12', 'code': 3, 'state': 'ready'}])

    def test_out_of_range_is_review_not_clipped_ready(self):
        rows = encode([['hot', 306, 'survey']], 6, 2)
        self.assertEqual(rows, [{'id': 'hot', 'code': None, 'state': 'review'}])
        # The legitimate negative endpoint still issues code -127.
        endpoint = encode([['cold', -248, 'fine']], 6, 2)
        self.assertEqual(endpoint, [{'id': 'cold', 'code': -127, 'state': 'ready'}])

    def test_service_issue_and_receive_route_records_correctly(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Journal(Path(folder) / 'desk.json')
            send = lambda action, **payload: execute(log, action, payload)
            send('load', batch='ref', shard='a', bins=REF_BINS)
            send('calibrate', batch='ref')
            send('queue', run='shift', segments={'pair': [
                ['fine12', 12, 'fine'], ['survey306', 306, 'survey'],
                ['lost', None, 'survey']]})
            issued = send('issue', run='shift', segment='pair')
            packet = packet_of(issued['packet'])
            self.assertEqual([packet['center'], packet['step']], [6, 2])
            received = send('receive', run='shift', segment='pair', header=[6, 2])
            by_id = {row['id']: row for row in received['rows']}
            self.assertEqual(by_id['fine12']['value'], 12)
            self.assertEqual(by_id['survey306']['state'], 'review')
            self.assertIsNone(by_id['survey306']['value'])
            self.assertEqual(by_id['lost']['code'], -128)
            # A wrong header is refused at reception.
            with self.assertRaisesRegex(ValueError, 'does not match'):
                send('receive', run='shift', segment='pair', header=[20, 2])


class TestTicketDialPinnedAcrossRecalibration(unittest.TestCase):
    def test_same_run_keeps_first_header_new_run_uses_active(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Journal(Path(folder) / 'shift.json')
            send = lambda action, **payload: execute(log, action, payload)
            send('load', batch='ref', shard='a', bins=[[0, 3], [6, 4], [12, 1]])
            self.assertEqual(send('calibrate', batch='ref')['center'], 6)
            send('queue', run='same-ticket', segments={
                'first': [['g1', 12, 'fine']],
                'second': [['g2', 28, 'survey']]})
            first = send('issue', run='same-ticket', segment='first')
            self.assertEqual(packet_of(first['packet'])['center'], 6)

            # Mid-shift fixture change: a new calibration legally becomes active.
            send('load', batch='fixture20', shard='rig', bins=[[20, 5]])
            self.assertEqual(send('calibrate', batch='fixture20')['center'], 20)

            # The unissued second segment of the OLD ticket keeps [6, 2].
            second = send('issue', run='same-ticket', segment='second')
            p2 = packet_of(second['packet'])
            self.assertEqual([p2['center'], p2['step']], [6, 2])
            got = send('receive', run='same-ticket', segment='second', header=[6, 2])
            self.assertEqual(got['rows'][0]['value'], 28)

            # Re-issuing the signed first segment returns the original bytes.
            self.assertEqual(send('issue', run='same-ticket', segment='first'), first)
            first_back = send('receive', run='same-ticket', segment='first', header=[6, 2])
            self.assertEqual(first_back['rows'][0]['value'], 12)

            # A brand-new ticket uses the freshly active [20, 2].
            send('queue', run='new-ticket', segments={'entry': [['n1', 22, 'fine']]})
            new = send('issue', run='new-ticket', segment='entry')
            p3 = packet_of(new['packet'])
            self.assertEqual([p3['center'], p3['step']], [20, 2])
            new_back = send('receive', run='new-ticket', segment='entry', header=[20, 2])
            self.assertEqual(new_back['rows'][0]['value'], 22)

            itinerary = send('itinerary', run='same-ticket')
            self.assertEqual(itinerary['formats'], [[6, 2]])


class TestCliReadOutAndPlay(unittest.TestCase):
    def test_cli_entries_export_and_offline_play(self):
        src = Path(__file__).resolve().parents[1] / 'src'
        env = dict(os.environ, PYTHONPATH=str(src), PYTHONDONTWRITEBYTECODE='1')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            log = root / 'crew.json'
            artifact = root / 'first.gwr'
            command = [sys.executable, '-m', 'gaugewire', '--log', str(log)]

            def cli(action, payload, *extra):
                proc = subprocess.run(command + [action, json.dumps(payload)] + list(extra),
                                      env=env, capture_output=True, text=True, check=True)
                return json.loads(proc.stdout)

            cli('load', {'batch': 'ref', 'shard': 'd0', 'bins': [[0, 3], [6, 2]]})
            cli('load', {'batch': 'ref', 'shard': 'd1', 'bins': [[6, 2], [12, 1]]})
            self.assertEqual(cli('calibrate', {'batch': 'ref'})['center'], 6)
            cli('queue', {'run': 'shift', 'segments': {'first': [
                ['fine12', 12, 'fine'], ['hot', 306, 'survey']]}})
            cli('issue', {'run': 'shift', 'segment': 'first'})
            cli('read', {'run': 'shift', 'segment': 'first'}, '--out', str(artifact))

            # The exported file is the decoded packet bytes and play verifies
            # the header without any ledger present.
            played = open_packet(artifact, [6, 2])
            by_id = {row['id']: row for row in played['rows']}
            self.assertEqual(played['header'], [6, 2])
            self.assertEqual(by_id['fine12'],
                             {'id': 'fine12', 'code': 3, 'state': 'ready', 'value': 12})
            self.assertEqual(by_id['hot']['state'], 'review')
            self.assertIsNone(by_id['hot']['value'])

            # The same offline entry rejects a wrong header.
            with self.assertRaisesRegex(ValueError, 'does not match'):
                open_packet(artifact, [20, 2])

            # Full subprocess `play` entry works too (offline, no ledger).
            proc = subprocess.run(
                [sys.executable, '-m', 'gaugewire', 'play', str(artifact),
                 '--header', '6', '2'],
                env=env, capture_output=True, text=True, check=True)
            cli_play = json.loads(proc.stdout)
            self.assertEqual(cli_play['rows'][0]['value'], 12)


if __name__ == '__main__':
    unittest.main()
