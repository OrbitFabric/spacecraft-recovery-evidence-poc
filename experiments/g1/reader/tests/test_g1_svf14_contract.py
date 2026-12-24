"""Synthetic negative admission tests, not SIL evidence."""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from g1_svf14_contract import (OLD_SVF, SVF, OBSW, SIM, PROFILE_VERSION,
    check_link_counters, check_recorded_health, check_tc_syncs, profile_delta)


class DeltaAdmissionTests(unittest.TestCase):
    def test_exact_profile_delta(self):
        original = ('profile:\n  version: 0.2.0\ncompatibility:\n  opensvf_commit: ' + OLD_SVF + '\n  openobsw_commit: ' + OBSW + '\n').encode()
        expected = ('profile:\n  version: ' + PROFILE_VERSION + '\ncompatibility:\n  opensvf_commit: ' + SVF + '\n  openobsw_commit: ' + OBSW + '\n').encode()
        self.assertEqual(profile_delta(original), expected)
        with self.assertRaises(ValueError):
            profile_delta(expected)
        with self.assertRaises(ValueError):
            profile_delta(original + original)

    def test_missing_nonzero_wrong_type_or_unhealthy_counter_rejected(self):
        check_tc_syncs({'tc_syncs_missed': 0, 'healthy': True})
        for value in (1, -1, False, '0', 0.0, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                check_tc_syncs({'tc_syncs_missed': value, 'healthy': True})
        for health in ({'healthy': True}, {'tc_syncs_missed': 0, 'healthy': False}, None):
            with self.subTest(health=health), self.assertRaises(ValueError):
                check_tc_syncs(health)

    def test_frozen_admission_still_called(self):
        ev = Mock()
        health = {'tc_syncs_missed': 0, 'healthy': True}
        check_link_counters(ev, health, 12)
        ev.check_link_counters.assert_called_once_with(health, 12)
        ev.check_link_counters.side_effect = ValueError('old admission rejected')
        with self.assertRaisesRegex(ValueError, 'old admission rejected'):
            check_link_counters(ev, health, 12)

    def test_all_recorded_checkpoints(self):
        full = {'source_revisions': {'openobsw': OBSW, 'opensvf': SVF}, 'simulator_sha256': SIM,
                'windows': {'first': {'original_packet_indices': [1, 2]}, 'second': {'original_packet_indices': [4]}},
                'observation_request_interval': {'original_packet_indices': [3]}, 'observations': [{}]*5}
        keys = ('link_health_at_first_assessment', 'link_health_before_request',
                'link_health_after_request', 'link_health_at_second_assessment')
        for key, n in zip(keys, (3, 3, 4, 5)):
            full[key] = {'tc_syncs_missed': 0, 'healthy': True, 'tm_parsed': n}
        self.assertEqual(set(check_recorded_health(full)['tc_syncs_missed']), set(keys))
        for key in keys:
            for change in ({'tc_syncs_missed': 1}, {'tc_syncs_missed': False}, {'tm_parsed': 0}, {'healthy': False}):
                bad = copy.deepcopy(full)
                bad[key].update(change)
                with self.assertRaises(ValueError):
                    check_recorded_health(bad)
            bad = copy.deepcopy(full)
            del bad[key]['tc_syncs_missed']
            with self.assertRaises(ValueError):
                check_recorded_health(bad)
        bad = copy.deepcopy(full)
        bad['simulator_sha256'] = '0'*64
        with self.assertRaises(ValueError):
            check_recorded_health(bad)
        bad = copy.deepcopy(full)
        bad['source_revisions']['opensvf'] = OLD_SVF
        with self.assertRaises(ValueError):
            check_recorded_health(bad)


if __name__ == '__main__':
    unittest.main()
