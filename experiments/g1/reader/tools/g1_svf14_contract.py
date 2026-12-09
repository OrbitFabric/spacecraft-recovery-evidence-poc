"""Bounded G1 PoC delta: OpenSVF 1.4.0, unchanged OpenOBSW and thermal policy."""
from pathlib import Path
import hashlib

OLD_SVF = '9bf3f3a29696f695a6406080ad4436cb4a5154fc'
SVF = '2379d071fd54e00a84397151f94fddbedb50d3a5'
OBSW = 'a4c56715cbf57e34d7812b71a4d5f32cf9285b18'
SIM = '4672bdc9473d6097b6a7dfba4085992b4013b6e99b84f4f1e97c628ef662ba7b'
LANE = 'g1-svf14-delta'
PROFILE_VERSION = '0.2.1'
ORACLE_SHA = '5b0361cea7b850655fb86955f840bc9f58c7ab3ffe1422be1bf4e8159eae421e'
GUARD_SHA = 'b37141f691b296d6771a85774ac7ef07bbef6b54f68bed568af357c92ff6cc0b'
ADAPTER = 'd6d9cdac7c8e9f37fee8336668b4c49b50e45151'
WHEEL_SHA = '020149135c96bc0eb063095dd128d7378cb301b8e1bc7fee81ef76a4af5c0695'
DESC_SHA = '254d2a7dbc85178f8e6c64da113bf2a5c14f5a96bea1234f72a26a8b3754a7af'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def profile_delta(original):
    old = ('  opensvf_commit: ' + OLD_SVF + '\n').encode()
    new = ('  opensvf_commit: ' + SVF + '\n').encode()
    version = b'  version: 0.2.0\n'
    need(original.count(old) == 1 and original.count(version) == 1,
         'unexpected sealed G1 profile')
    return original.replace(old, new).replace(version, ('  version: ' + PROFILE_VERSION + '\n').encode())


def check_tc_syncs(health):
    need(isinstance(health, dict), 'missing LinkHealth')
    count = health.get('tc_syncs_missed')
    need(type(count) is int and count == 0,
         'OpenSVF v1.4.0 requires explicit integer tc_syncs_missed == 0')
    need(health.get('healthy') is True, 'producer link not healthy')


def check_link_counters(ev, health, parsed_count):
    # The frozen evaluator remains byte-identical. New acquisition admission is here.
    ev.check_link_counters(health, parsed_count)
    check_tc_syncs(health)


def check_recorded_health(full):
    """Recheck the new cumulative counter at all four recorded checkpoints."""
    need(full.get('source_revisions') == {'openobsw': OBSW, 'opensvf': SVF},
         'unexpected G1 SVF14 run revisions')
    need(full.get('simulator_sha256') == SIM, 'OpenOBSW Release binary identity differs')
    first_end = max(full['windows']['first']['original_packet_indices']) + 1
    request_end = max(full['observation_request_interval']['original_packet_indices']) + 1
    counts = {
        'link_health_at_first_assessment': first_end,
        'link_health_before_request': first_end,
        'link_health_after_request': request_end,
        'link_health_at_second_assessment': len(full['observations']),
    }
    for key, n in counts.items():
        health = full.get(key)
        check_tc_syncs(health)
        need(type(health.get('tm_parsed')) is int and health['tm_parsed'] == n,
             f'{key}: parsed count differs from recorded source prefix')
    return {'tc_syncs_missed': {key: full[key]['tc_syncs_missed'] for key in counts},
            'scope': 'producer-reported cumulative LinkHealth; not raw-wire custody'}


def check_delta_receipt(receipt, binding_path, result_path):
    """Keep the new PoC lane visibly distinct from the original supported G1 lane."""
    import json
    need(receipt.get('poc_lane') == LANE and 'supported_lane' not in receipt,
         'wrong PoC-local delta lane')
    need(receipt.get('guard_sha256') == GUARD_SHA and
         receipt.get('oracle_archive_sha256') == ORACLE_SHA,
         'base guard/oracle identity mismatch')
    need(receipt.get('delta_oracle_sha256') == sha_file(Path(__file__).with_name('g1_svf14_guard.py')) and
         receipt.get('delta_contract_sha256') == sha_file(__file__),
         'PoC delta implementation identity mismatch')
    binding = json.loads(Path(binding_path).read_text(encoding='utf-8'))
    result = json.loads(Path(result_path).read_text(encoding='utf-8'))
    src = binding['sources']
    need(src['openobsw_commit'] == OBSW and src['opensvf_commit'] == SVF and
         binding['profile']['version'] == PROFILE_VERSION,
         'delta binding source/profile mismatch')
    need(result['inputs']['profile']['version'] == PROFILE_VERSION and
         result['inputs']['profile']['sha256'] == src['profile_sha256'],
         'delta Integration Result profile mismatch')
    semantic = receipt.get('semantic_oracle', {})
    need(semantic.get('decision') == 'SEMANTIC_ORACLE_PASS' and semantic.get('lane') == LANE and
         semantic.get('binding_count') == 4 and
         semantic.get('behavioral') == 'HISTORICAL_OFFLINE_REPLAY_ONLY' and
         semantic.get('wheel_sha256') == WHEEL_SHA and
         semantic.get('profile_sha256') == src['profile_sha256'] and
         semantic.get('binding_sha256') == sha_file(binding_path) and
         semantic.get('result_sha256') == sha_file(result_path),
         'PoC delta semantic receipt mismatch')
