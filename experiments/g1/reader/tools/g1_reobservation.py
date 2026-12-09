"""Pinned native G1 read-only request and supplemental evidence checks.

This is PoC-local evidence logic. S20 carries a parameter ID and raw 32-bit
value, not an S1 request ID; correlate by the single isolated request interval
and parameter ID. S1 replies are matched against the complete TC identity.
"""
from __future__ import annotations

import struct
from r105_binding_consumer import require

TC_PACKET_ID = 0x1810  # PUS TC, secondary header present, harness APID 0x010


def correlate_read_only(rows: list[dict], seq: int, parameter_id: int,
                        expected_raw: int) -> dict:
    require(type(seq) is int and 0 <= seq < 16384, 'invalid TC sequence count')
    expected_id = struct.pack('>HH', TC_PACKET_ID, 0xC000 | seq)
    s1 = [p for p in rows if p['service'] == 1]
    require(len(s1) == 2, 'expected exactly two S1 replies in isolated request interval')
    require([p['subservice'] for p in s1] == [1, 7], 'read-only request not accepted and completed')
    require(all(bytes.fromhex(p['app_data_hex']) == expected_id for p in s1),
            'S1 request packet identity mismatch')
    s20 = [p for p in rows if p['service'] == 20]
    require(len(s20) == 1 and s20[0]['subservice'] == 2, 'expected one native TM(20,2)')
    data = bytes.fromhex(s20[0]['app_data_hex'])
    require(len(data) == 6, 'invalid native TM(20,2) length')
    param, raw = struct.unpack('>Hi', data)
    require(param == parameter_id and raw == expected_raw, 'native parameter response mismatch')
    require(s1[0]['index'] < s20[0]['index'] < s1[1]['index'], 'request reply ordering mismatch')
    return {'tc': {'service': 20, 'subservice': 3, 'apid': 0x010,
                   'sequence_count': seq, 'packet_id': TC_PACKET_ID,
                   'parameter_id': parameter_id},
            'acceptance_packet_index': s1[0]['index'], 'report_packet_index': s20[0]['index'],
            'completion_packet_index': s1[1]['index'], 'raw_value_held': raw,
            'correlation_basis': 'S1 exact request ID; S20 parameter ID in isolated single-request interval',
            'limitations': 'Stored onboard parameter, not independent fresh sensor measurement; no mode change requested.'}


def check_post_clear_events(rows: list[dict], hard_event_id: int) -> dict:
    events = []
    for p in rows:
        if p['service'] != 5:
            continue
        blob = bytes.fromhex(p['app_data_hex'])
        require(len(blob) >= 2, 'truncated S5 event')
        event_id = int.from_bytes(blob[:2], 'big')
        require(event_id not in (hard_event_id, 0x0004, 0x0005),
                f'contradictory post-clear event {event_id:#06x}')
        events.append({'packet_index': p['index'], 'event_id': event_id,
                       'sim_time_s': p['sim_time_s']})
    return {'observed_events': events, 'scope': 'full parsed S5 from fault clear through final window',
            'limitations': 'No contradictory observed event; not raw-wire completeness or spacecraft readiness.'}


def check_stimulus(rows: list[dict], start: float, end: float, nominal: int, dt: float) -> dict:
    """Validate the pinned Equipment.on_tick/write_port two-write contract.

    Capture starts before the first tick at t=0. Each thermal OUT port is
    written at tick start by write_port, then mirrored at tick end by on_tick.
    Adjacent ticks share a timestamp; preserve and pair the ordered writes
    rather than filtering or deduplicating by timestamp at fault clearance.
    """
    from math import isclose, isfinite
    require(dt == 0.1 and isfinite(start) and isfinite(end) and
            0 <= start < end, 'unsupported stimulus tick basis')
    start_tick, end_tick = round(start / dt), round(end / dt)
    require(isclose(start, start_tick * dt, rel_tol=0, abs_tol=1e-6) and
            isclose(end, end_tick * dt, rel_tol=0, abs_tol=1e-6),
            'non-aligned stimulus interval')
    for key, value in [('dhs.obc_thermal.temperature_raw', nominal), ('dhs.obc_thermal.status', 1.0)]:
        selected = [r for r in rows if r['parameter'] == key]
        expected_count = 2 * end_tick
        require(len(selected) == expected_count,
                f'stimulus write count mismatch: {key}: observed={len(selected)}, expected={expected_count}')
        for tick in range(end_tick):
            first, mirror = selected[2 * tick:2 * tick + 2]
            for write, stamp in ((first, tick * dt), (mirror, (tick + 1) * dt)):
                require(write.get('model_id') == 'obc_thermal' and
                        isclose(write['sim_time_s'], stamp, rel_tol=0, abs_tol=1e-6) and
                        type(write['value']) in (int, float) and isfinite(write['value']),
                        f'stimulus writer, timestamp or value mismatch: {key}, tick={tick}, expected_time={stamp}')
            require(first['value'] == mirror['value'],
                    f'stimulus start/mirror disagreement: {key}, tick={tick}')
            if tick >= start_tick:
                require(first['value'] == value,
                        f'post-clear stimulus value mismatch: {key}, tick={tick}')
    return {'interval_s': [start, end], 'ticks': end_tick - start_tick,
            'thermal_raw': nominal, 'validity': 1,
            'writes_per_parameter_per_tick': 2,
            'timestamp_basis': 'ordered tick-start write and tick-end mirror from t=0',
            'source': 'simulator ParameterStore writes; not raw-wire capture'}


def admit_release_guard(receipt_path, result_path, artifact_path):
    """Consume only a successful guard receipt linked to the published wheel and exact output.

    This is equality checking, not independent authentication of a local receipt.
    """
    from r105_binding_consumer import read_json, sha256
    r = read_json(receipt_path)
    require(r.get('decision') == 'GUARDED_EXECUTION_PASS' and r.get('returncode') == 0 and
            r.get('operation') == 'existing_target_bindings' and
            (r.get('supported_lane') == 'g1' or r.get('poc_lane') == 'g1-svf14-delta') and
            r.get('oracle_archive_sha256') == '5b0361cea7b850655fb86955f840bc9f58c7ab3ffe1422be1bf4e8159eae421e' and
            r.get('guard_sha256') == 'b37141f691b296d6771a85774ac7ef07bbef6b54f68bed568af357c92ff6cc0b',
            'missing current successful G1 guarded operation')
    require(r.get('wheel_sha256') == '020149135c96bc0eb063095dd128d7378cb301b8e1bc7fee81ef76a4af5c0695' and
            r.get('descriptor_sha256') == '254d2a7dbc85178f8e6c64da113bf2a5c14f5a96bea1234f72a26a8b3754a7af',
            'guard receipt is not for the published v0.1.2 product identity')
    require(r.get('binding_sha256') == sha256(artifact_path) and r.get('result_sha256') == sha256(result_path),
            'guard output bytes differ from reader input')
    if r.get('poc_lane') is not None:
        from g1_svf14_contract import check_delta_receipt
        check_delta_receipt(r, artifact_path, result_path)
    return r
