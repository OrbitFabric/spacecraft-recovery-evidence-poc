"""Bounded parsed-TM continuity for the pinned G1 host-SIL S3 context.

This is evidence metadata, not an independent recovery verdict or proof of
wire completeness. Call separately for each intentionally selected interval.
"""
from __future__ import annotations

from r105_binding_consumer import require

MODULUS = 1 << 14
G1_APID = 0x103


def inspect_s3(observations: list[dict]) -> dict:
    """Report interior count gaps in acquisition order, not across excluded windows.

    On this pinned host sim TM(3,25) shares one S3 counter. Other PUS services
    sharing the APID have independent counters. A zero delta or a half-range
    or larger jump is ambiguous, not a count of lost packets. No inference is
    possible before the first or after the last observed packet.
    """
    counts = []
    previous_index = -1
    for p in observations:
        idx = p.get('index')
        require(type(idx) is int and idx > previous_index,
                'S3 input packet indices must be strictly ordered')
        previous_index = idx
        if (p.get('service'), p.get('subservice')) != (3, 25):
            continue
        require(p.get('apid') == G1_APID, 'unexpected G1 S3 APID')
        seq = p.get('sequence_count')
        require(type(seq) is int and 0 <= seq < MODULUS, 'invalid S3 sequence count')
        counts.append((idx, seq))
    gaps, ambiguous = [], []
    for (left, a), (right, b) in zip(counts, counts[1:]):
        delta = (b - a) % MODULUS
        if delta == 1:
            continue
        record = {'previous_packet_index': left, 'next_packet_index': right,
                  'previous_count': a, 'next_count': b}
        if 1 < delta < MODULUS // 2:
            gaps.append({**record, 'missing_counts': [(a + i) % MODULUS for i in range(1, delta)]})
        else:
            ambiguous.append(record)
    status = ('AMBIGUOUS' if ambiguous else 'GAPS_OBSERVED' if gaps else
              'CONTIGUOUS_OBSERVED_SPAN' if len(counts) >= 2 else 'INSUFFICIENT')
    return {'context': 'pinned G1 host-SIL TM(3,25) APID 0x103',
            'status': status, 'observed_count': len(counts),
            'first_count': counts[0][1] if counts else None,
            'last_count': counts[-1][1] if counts else None,
            'gaps': gaps, 'ambiguous_transitions': ambiguous,
            'missing_counts': [x for gap in gaps for x in gap['missing_counts']],
            'limitations': 'Interior parsed-TM continuity only; assumes one counter context and no unseen full wrap/reset. No cause or boundary completeness inferred.'}
