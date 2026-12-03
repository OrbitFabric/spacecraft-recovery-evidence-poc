import json
from pathlib import Path
import sys
import unittest

READER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(READER / 'tools'))
from g1_s3_coverage import inspect_s3
from r105_binding_consumer import AdmissionError


def records(*counts):
    return [dict(index=i, service=3, subservice=25, apid=0x103, sequence_count=c)
            for i, c in enumerate(counts)]


class S3CoverageTests(unittest.TestCase):
    def test_historical_abc(self):
        for case, missing in [('a', []), ('b', []), ('c', [45, 51, 57])]:
            with self.subTest(case=case):
                d = json.loads((READER.parent / 'fixtures' / f'g1-thermal-{case}.json').read_text())
                r = inspect_s3(d['observations'])
                self.assertEqual(r['missing_counts'], missing)
                self.assertEqual(r['status'], 'GAPS_OBSERVED' if missing else 'CONTIGUOUS_OBSERVED_SPAN')

    def test_wrap(self):
        self.assertEqual(inspect_s3(records(16382, 16383, 0, 1))['status'], 'CONTIGUOUS_OBSERVED_SPAN')
        self.assertEqual(inspect_s3(records(16382, 1))['missing_counts'], [16383, 0])

    def test_duplicate_and_reverse_ambiguous(self):
        for counts in [(7, 7), (7, 6), (0, 8192)]:
            r = inspect_s3(records(*counts))
            self.assertEqual(r['status'], 'AMBIGUOUS')
            self.assertEqual(r['missing_counts'], [])

    def test_other_services_ignored(self):
        rows = records(9, 4000, 10)
        rows[1]['service'] = 5
        self.assertEqual(inspect_s3(rows)['status'], 'CONTIGUOUS_OBSERVED_SPAN')

    def test_insufficient(self):
        for rows in [[], records(1)]:
            self.assertEqual(inspect_s3(rows)['status'], 'INSUFFICIENT')

    def test_malformed(self):
        for c in [-1, 16384, True, '1']:
            with self.assertRaises(AdmissionError):
                inspect_s3(records(c))
        rows = records(1, 2)
        rows[1]['index'] = 0
        with self.assertRaises(AdmissionError):
            inspect_s3(rows)
        rows = records(1, 2)
        rows[1]['apid'] = 1
        with self.assertRaises(AdmissionError):
            inspect_s3(rows)
