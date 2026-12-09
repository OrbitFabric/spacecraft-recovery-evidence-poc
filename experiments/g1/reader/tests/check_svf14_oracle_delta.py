#!/usr/bin/env python3
"""Exercise the delta comparator against the admitted reference, without a native run.

The candidate wheel/installed identity call is mocked ONLY in these synthetic
comparator tests. The production guard uses the real original identity check.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from g1_svf14_contract import ORACLE_SHA, OLD_SVF, SVF, PROFILE_VERSION, WHEEL_SHA, profile_delta
from g1_svf14_guard import compare, load_oracle

ARCHIVE = None


class OracleDeltaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='g1-svf14-oracle-test-')
        cls.root = Path(cls.tmp.name)
        raw = ARCHIVE.read_bytes()
        if hashlib.sha256(raw).hexdigest() != ORACLE_SHA:
            raise ValueError('wrong public oracle ZIP identity')
        with zipfile.ZipFile(ARCHIVE) as z:
            z.extractall(cls.root)
        cls.oracle = load_oracle(cls.root / 'R108C31B_SEMANTIC_ORACLE')
        cls.oracle.verify_reference()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        o = self.oracle
        self.work = tempfile.TemporaryDirectory(dir=self.root)
        self.path = Path(self.work.name)
        self.profile = self.path / 'profile.yaml'
        self.output = self.path / 'out'; self.output.mkdir()
        self.core = o.REF / 'g1/core'
        self.old_profile = (o.REF / 'g1/profile-v03.yaml').read_bytes()
        # Independent construction of the permitted two-line profile change.
        text = self.old_profile.decode().replace('opensvf_commit: ' + OLD_SVF, 'opensvf_commit: ' + SVF)
        text = text.replace('  version: 0.2.0\n', '  version: ' + PROFILE_VERSION + '\n')
        self.profile.write_text(text, encoding='utf-8')
        self.assertEqual(self.profile.read_bytes(), profile_delta(self.old_profile))
        self.psha = o.sha(self.profile.read_bytes())
        self.ssha = o.sha((o.REF / 'schema-v03.json').read_bytes())
        self.op, self.res = '1'*64, '2'*64  # synthetic only, production guard checks actual wheel
        b = o.load(o.REF / 'g1/baseline/existing_target_bindings.json')
        b['version'] = 'r1.08-candidate'
        b['profile']['version'] = PROFILE_VERSION
        b['sources'].update(adapter_candidate_version='0.1.2', opensvf_commit=SVF,
                            profile_sha256=self.psha, profile_schema_sha256=self.ssha,
                            adapter_operation_sha256=self.op, adapter_resolver_sha256=self.res)
        del b['sources']['adapter_source_baseline_commit']
        r = o.load(o.REF / 'g1/baseline/integration_result.json')
        r['adapter']['version'] = '0.1.2'
        r['inputs']['profile'].update(profile_version='0.3-existing-target-candidate',
                                      version=PROFILE_VERSION, sha256=self.psha)
        r['evidence'][0]['native_source_commits']['opensvf'] = SVF
        self.binding, self.result = b, r
        self.write_pair()

    def tearDown(self):
        self.work.cleanup()

    def write_pair(self):
        b = (json.dumps(self.binding, indent=2, sort_keys=True, allow_nan=False)+'\n').encode()
        (self.output / self.oracle.BIND).write_bytes(b)
        self.result['artifacts'][0]['sha256'] = self.oracle.sha(b)
        (self.output / self.oracle.RESULT).write_text(json.dumps(self.result, indent=2, sort_keys=True, allow_nan=False)+'\n', encoding='utf-8')

    def run_compare(self):
        with patch.object(self.oracle, 'candidate_identity', return_value=(self.op, self.res)):
            return compare(self.oracle, profile=self.profile, core=self.core,
                           wheel=self.path/'synthetic.whl', wheel_sha=WHEEL_SHA,
                           installed=self.path/'synthetic-installed', output=self.output)

    def test_exact_delta_and_frozen_historical_decoder(self):
        report = self.run_compare()
        self.assertEqual(report['decision'], 'SEMANTIC_ORACLE_PASS')
        self.assertEqual(report['binding_count'], 4)
        self.assertEqual(report['behavioral'], 'HISTORICAL_OFFLINE_REPLAY_ONLY')
        self.assertEqual(report['native_source_commits']['opensvf'], SVF)

    def test_profile_semantic_drift_rejected(self):
        self.profile.write_text(self.profile.read_text().replace('hard_high', 'soft_high'), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'profile differs outside'):
            self.run_compare()

    def test_binding_drift_even_with_recomputed_result_digest_rejected(self):
        self.binding['bindings'][0]['target']['id'] = 999
        self.write_pair()
        with self.assertRaisesRegex(ValueError, 'binding.*value differs'):
            self.run_compare()

    def test_wrong_native_provenance_rejected(self):
        self.result['evidence'][0]['native_source_commits']['opensvf'] = OLD_SVF
        self.write_pair()
        with self.assertRaisesRegex(ValueError, 'result.*value differs'):
            self.run_compare()

    def test_old_profile_rejected(self):
        self.profile.write_bytes(self.old_profile)
        with self.assertRaisesRegex(ValueError, 'profile differs outside'):
            self.run_compare()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--oracle-archive', type=Path, required=True)
    args = parser.parse_args()
    ARCHIVE = args.oracle_archive.resolve()
    unittest.main(argv=[sys.argv[0]], verbosity=2)
