import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

READER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(READER / 'tools'))
from g1_reobservation import (correlate_read_only, check_post_clear_events,
                              check_stimulus, admit_release_guard)
from r105_binding_consumer import AdmissionError, encoded_json, sha256
from r105_g1_assessment import check_source_view


def row(index, svc, sub, data):
    return dict(index=index, service=svc, subservice=sub, app_data_hex=data.hex(), sim_time_s=10.0)


def request_rows():
    ack = struct.pack('>HH', 0x1810, 0xC003)
    return [row(100, 1, 1, ack), row(101, 20, 2, struct.pack('>Hi', 1, 650)), row(102, 1, 7, ack)]


class ReadOnlyTests(unittest.TestCase):
    def test_native_response(self):
        r = correlate_read_only(request_rows(), 3, 1, 650)
        self.assertEqual(r['raw_value_held'], 650)
        self.assertEqual(r['report_packet_index'], 101)

    def test_missing_failed_duplicate_or_unrelated_ack(self):
        for mutate in [lambda r: r.pop(), lambda r: r[0].update(subservice=2),
                       lambda r: r.append(copy.deepcopy(r[0])),
                       lambda r: r[2].update(app_data_hex='1810c004'),
                       lambda r: r[0].update(app_data_hex='1811c003')]:
            r = request_rows()
            mutate(r)
            with self.assertRaises(AdmissionError):
                correlate_read_only(r, 3, 1, 650)

    def test_wrong_report(self):
        for mutate in [lambda r: r[1].update(subservice=4),
                       lambda r: r[1].update(app_data_hex=struct.pack('>Hi', 2, 650).hex()),
                       lambda r: r[1].update(app_data_hex=struct.pack('>Hi', 1, 1300).hex()),
                       lambda r: r[1].update(app_data_hex='0001'),
                       lambda r: r[1].update(index=103)]:
            r = request_rows()
            mutate(r)
            with self.assertRaises(AdmissionError):
                correlate_read_only(r, 3, 1, 650)

    def test_continuous_events(self):
        self.assertEqual(check_post_clear_events(request_rows(), 0x51)['observed_events'], [])
        for event in [0x51, 4, 5]:
            with self.assertRaises(AdmissionError):
                check_post_clear_events([row(10, 5, 1, struct.pack('>H', event))], 0x51)
        self.assertEqual(check_post_clear_events([row(11, 5, 1, b'\x00\x80')], 0x51)['observed_events'][0]['event_id'], 128)

    def test_request_interval_excluded_from_both_assessment_views(self):
        source = {'observations': [{'index': i} for i in range(10)],
                  'windows': {'first': {'original_packet_indices': [2,3,4]}, 'second': {'original_packet_indices': [7,8,9]}},
                  'observation_request_interval': {'original_packet_indices': [5,6]}}
        digest = hashlib.sha256(encoded_json(source)).hexdigest()
        first = {'source_sha256': digest, 'omitted_source_indices': [3], 'observations': [source['observations'][i] for i in [0,1,2,4]]}
        second = {'source_sha256': digest, 'omitted_source_indices': [2,3,4,5,6], 'observations': [source['observations'][i] for i in [0,1,7,8,9]]}
        check_source_view(source, first, 'first')
        check_source_view(source, second, 'second')
        first['observations'].append(source['observations'][5])
        with self.assertRaises(AdmissionError):
            check_source_view(source, first, 'first')
        second['observations'].insert(2, source['observations'][6])
        with self.assertRaises(AdmissionError):
            check_source_view(source, second, 'second')

    @staticmethod
    def stimulus_rows():
        # Equipment.write_port writes at t, Equipment.on_tick mirrors at t+DT.
        # The faulted tick ending at 5.0 and first cleared tick starting at 5.0
        # have the same timestamp but different values and must stay distinct.
        rows = []
        for tick in range(160):
            values = [('dhs.obc_thermal.temperature_raw', 1300 if 35 <= tick < 50 else 650),
                      ('dhs.obc_thermal.status', 1)]
            for stamp in (tick / 10, (tick + 1) / 10):
                rows.extend(dict(parameter=k, sim_time_s=stamp, value=v,
                                 model_id='obc_thermal') for k, v in values)
        return rows

    def test_stimulus_tick_evidence(self):
        rows = self.stimulus_rows()
        report = check_stimulus(rows, 5., 16., 650, .1)
        self.assertEqual(report['ticks'], 110)
        self.assertEqual(report['writes_per_parameter_per_tick'], 2)
        for mutate in [lambda r: r.pop(), lambda r: r[201].update(value=0),
                       lambda r: r[204].update(sim_time_s=5.0),
                       lambda r: r.insert(0, copy.deepcopy(r[0])),
                       lambda r: r[200].update(model_id='other'),
                       lambda r: r[202].update(value=1300)]:
            bad = copy.deepcopy(rows)
            mutate(bad)
            with self.assertRaises(AdmissionError):
                check_stimulus(bad, 5., 16., 650, .1)

    def test_stimulus_clearance_boundary_and_final_mirror(self):
        rows = self.stimulus_rows()
        at_clearance = [r['value'] for r in rows if r['parameter'].endswith('temperature_raw')
                        and r['sim_time_s'] == 5.0]
        self.assertEqual(at_clearance, [1300, 650])
        self.assertEqual(check_stimulus(rows, 5., 16., 650, .1)['ticks'], 110)
        # Reject the final mirror missing, even though its timestamp equals end.
        with self.assertRaises(AdmissionError):
            check_stimulus(rows[:-2], 5., 16., 650, .1)
        # Reject a single-write-per-tick trace on this exact pinned source.
        with self.assertRaises(AdmissionError):
            check_stimulus([r for i, r in enumerate(rows) if i % 4 < 2], 5., 16., 650, .1)

    def test_exact_published_guard_identity(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            binding, result, receipt = [root / n for n in ['binding.json','result.json','guard.json']]
            binding.write_text('{}'); result.write_text('{"result":"succeeded"}')
            r = dict(decision='GUARDED_EXECUTION_PASS', returncode=0, operation='existing_target_bindings',
                     supported_lane='g1',
                     oracle_archive_sha256='5b0361cea7b850655fb86955f840bc9f58c7ab3ffe1422be1bf4e8159eae421e',
                     guard_sha256='b37141f691b296d6771a85774ac7ef07bbef6b54f68bed568af357c92ff6cc0b',
                     wheel_sha256='020149135c96bc0eb063095dd128d7378cb301b8e1bc7fee81ef76a4af5c0695',
                     descriptor_sha256='254d2a7dbc85178f8e6c64da113bf2a5c14f5a96bea1234f72a26a8b3754a7af',
                     binding_sha256=sha256(binding), result_sha256=sha256(result))
            receipt.write_text(json.dumps(r))
            self.assertEqual(admit_release_guard(receipt,result,binding),r)
            for k,v in [('wheel_sha256','0'*64),('descriptor_sha256','0'*64),('decision','FAIL'),('binding_sha256','0'*64),('result_sha256','0'*64)]:
                receipt.write_text(json.dumps({**r,k:v}))
                with self.assertRaises(AdmissionError):
                    admit_release_guard(receipt,result,binding)


if __name__ == '__main__':
    unittest.main()
