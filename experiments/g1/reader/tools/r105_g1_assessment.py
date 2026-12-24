#!/usr/bin/env python3
"""G1-specific acceptance of adapter-driven native TM decoding (not a new verdict).

Read the installed adapter result and real host-SIL captured parsed TM. Decode
G1-relevant HK/event values from resolved adapter offsets, formats, SIDs and
IDs. Compare with the frozen v0.4 PoC assessments without replacing its policy.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from r105_binding_consumer import (AdmissionError, decode_tm, encoded_json, read_json,
                                   require, sha256, verify_adapter_receipt)

G1 = {('telemetry', 'obc.temperature_raw'), ('telemetry', 'obc.mode'),
      ('events', 'obc.thermal_hard_limit'), ('events', 'obc.safe_entry')}


def by_ref(rows: list[dict], ref: tuple[str, str], representation: str) -> list[dict]:
    return [r for r in rows if (r['source']['domain'], r['source']['id']) == ref
            and r['representation'] == representation]


def accept_g1_binding(document: dict) -> dict:
    """G1 application invariants remain here, NOT in generic adapter resolver."""
    bindings = document['bindings']
    refs = {(b['source']['domain'], b['source']['id']) for b in bindings}
    require(refs == G1 and len(bindings) == 4, 'expected exactly the four G1 Core entities')
    source_map = {(b['source']['domain'], b['source']['id']): b for b in bindings}
    temp = source_map[('telemetry', 'obc.temperature_raw')]
    mode = source_map[('telemetry', 'obc.mode')]
    fault = source_map[('events', 'obc.thermal_hard_limit')]
    safe = source_map[('events', 'obc.safe_entry')]
    otemp, omode, ofault, osafe = [i['observation'] for i in (temp, mode, fault, safe)]
    require(otemp.get('raw_type') == 'int16' and otemp.get('source_unit') == 'raw_count' and
            otemp.get('native_engineering_unit') == 'degC', 'G1 thermal representation drift')
    require(otemp.get('limit_binding', {}).get('raw') == 1250,
            'G1 frozen assessment hard-limit threshold drift')
    require(omode.get('core_enum_to_native', {}).get('SAFE') == 1 and
            omode['core_enum_to_native'].get('NOMINAL') == 2, 'G1 SAFE/NOMINAL code drift')
    require(ofault.get('event_aux_types') == ['float32'] and
            ofault.get('severity') == 'HIGH' and ofault.get('safe_trigger') is True,
            'thermal high-limit S5 representation drift')
    require(osafe.get('event_aux_types') == [] and
            osafe.get('severity') == 'HIGH' and osafe.get('safe_trigger') is False,
            'SAFE entry S5 representation drift')
    require(otemp.get('service') == 3 and otemp.get('subservice') == 25 and
            omode.get('service') == 3 and omode.get('subservice') == 25,
            'G1 HK PUS service mismatch')
    require(ofault.get('service') == 5 and osafe.get('service') == 5,
            'G1 event PUS service mismatch')
    return {'temp': temp, 'mode': mode, 'thermal_event': fault, 'safe_event': safe}


def check_source_view(full: dict, view: dict, label: str) -> None:
    source = full.get('observations', [])
    require(source and all(p['index'] == i for i, p in enumerate(source)),
            'full capture has non-contiguous packet indices')
    expected_sha = __import__('hashlib').sha256(encoded_json(full)).hexdigest()
    require(view.get('source_sha256') == expected_sha, f'{label} source SHA mismatch')
    removed = view.get('omitted_source_indices')
    require(isinstance(removed, list) and all(type(x) is int for x in removed)
            and len(removed) == len(set(removed)), f'{label} invalid omissions')
    view_packets = view.get('observations')
    require(isinstance(view_packets, list), f'{label} missing view packets')
    actual_indices = [p['index'] for p in view_packets]
    require(actual_indices == sorted(actual_indices), f'{label} non-ordered indices')
    require(all(source[p['index']] == p for p in view_packets),
            f'{label} view contains modified source TM')
    request_indices = set(full.get('observation_request_interval', {}).get('original_packet_indices', []))
    if label == 'first':
        # The first assessment occurred before the second window was even acquired.
        w2 = set(full['windows']['second']['original_packet_indices'])
        expected = [p for p in source if p['index'] not in set(removed) | request_indices | w2]
    else:
        w1 = set(full['windows']['first']['original_packet_indices'])
        require(set(removed) == w1 | request_indices, 'second view must exclude original first and request intervals')
        w2 = set(full['windows']['second']['original_packet_indices'])
        pre = {p['index'] for p in source if p['index'] < min(w1)}
        expected = [p for p in source if p['index'] in pre | w2]
    require(view_packets == expected, f'{label} does not match exact declared source projection')


def verify_one_view(*, name: str, view: dict, result: dict, doc: dict,
                    bindings: dict) -> dict:
    decoded = decode_tm(view['observations'], doc)
    t = by_ref(decoded, ('telemetry', 'obc.temperature_raw'), 'scalar')
    m = by_ref(decoded, ('telemetry', 'obc.mode'), 'enum')
    te = by_ref(decoded, ('events', 'obc.thermal_hard_limit'), 'event')
    se = by_ref(decoded, ('events', 'obc.safe_entry'), 'event')
    tpost = [r for r in t if r['phase'] == 'post_fault_observation']
    mpost = [r for r in m if r['phase'] == 'post_fault_observation']
    expected = result['observed']
    require([r['raw_value'] for r in tpost] == expected['post_hk1_raw'],
            f'{name} thermal values disagree with frozen evaluator')
    require([r['native_code'] for r in mpost] == expected['post_hk3_modes'],
            f'{name} SAFE mode codes disagree with frozen evaluator')
    require(len(te) == expected['hard_limit_event_count'] and
            len(se) == expected['safe_entry_event_count'],
            f'{name} S5 event counts disagree with frozen evaluator')
    require(all(r['core_label'] == 'SAFE' for r in mpost), f'{name} SAFE confirmation drift')
    require(not any(r['phase'] == 'post_fault_observation' for r in te),
            f'{name} new thermal fault event present in observation interval')
    count = 2 if name == 'first' else 5
    require(len(tpost) == count and len(mpost) == 5, f'{name} G1 retained coverage mismatch')
    require(result['verdict'] == ('INDETERMINATE' if name == 'first' else 'ADMISSIBLE'),
            f'{name} frozen evaluator verdict drift')
    return {'window': name, 'verdict_from_frozen_evaluator': result['verdict'],
            'post_fault_temperature_raw': [r['raw_value'] for r in tpost],
            'post_fault_temperature_engineering': [r['native_engineering_value'] for r in tpost],
            'post_fault_native_mode_codes': [r['native_code'] for r in mpost],
            'post_fault_core_mode_labels': [r['core_label'] for r in mpost],
            'thermal_event_count': len(te), 'safe_entry_event_count': len(se),
            'decoded_records': decoded}


def analyze(*, result_path: Path, artifact_path: Path, profile_path: Path,
            core_manifest: Path, obsw: Path, svf: Path, run: Path,
            output: Path, check_only: bool = False) -> dict:
    doc = verify_adapter_receipt(result_path=result_path, artifact_path=artifact_path,
                                 core_manifest=core_manifest, profile_path=profile_path,
                                 obsw=obsw, svf=svf)
    bindings = accept_g1_binding(doc)
    # Check the checksum list from the unchanged G1 reader BEFORE interpreting data.
    checksums = (run / 'g1-cplus.sha256').read_text(encoding='utf-8').splitlines()
    require(len(checksums) == 5, 'G1 baseline output must contain five checksums')
    for line in checksums:
        digest, sep, filename = line.partition('  ')
        require(bool(sep) and filename and '/' not in filename and filename != '..',
                'invalid G1 checksum entry')
        require(sha256(run / filename) == digest, f'G1 evidence digest mismatch: {filename}')
    full = read_json(run / 'g1-cplus-full-capture.json')
    first = read_json(run / 'g1-cplus-first-retained.json')
    second = read_json(run / 'g1-cplus-second-fresh.json')
    results = read_json(run / 'g1-cplus-assessments.json')
    require(full.get('capture_kind') == 'PARSED_TM', 'input is not parsed producer-observed TM')
    require(full['run_id'] == first['run_id'] == second['run_id'] == results['run_id'],
            'G1 run identity mismatch')
    require(full['source_revisions'] == {'openobsw': doc['sources']['openobsw_commit'],
                                         'opensvf': doc['sources']['opensvf_commit']},
            'G1 capture source baseline mismatch')
    from g1_svf14_contract import SVF as SVF14_PIN, check_recorded_health
    if full['source_revisions']['opensvf'] == SVF14_PIN:
        check_recorded_health(full)
    require(results['core']['core_input_set_sha256'] == doc['sources']['core_input_set_sha256'],
            'G1 evaluated Core input does not match installed adapter artifact')
    check_source_view(full, first, 'first')
    check_source_view(full, second, 'second')
    # The first window omissions must be exactly three observed temperature HK
    # packets, not arbitrarily removed events, modes or other source telemetry.
    first_window = set(full['windows']['first']['original_packet_indices'])
    missing = set(first['omitted_source_indices'])
    require(len(missing) == 3 and missing <= first_window,
            'first-window omissions must be exactly three from that window')
    omitted = decode_tm([p for p in full['observations'] if p['index'] in missing], doc)
    require(len(omitted) == 3 and all(x['source'] == bindings['temp']['source']
            and x['representation'] == 'scalar' for x in omitted),
            'first-window projection omitted non-thermal or unbound TM')
    one = verify_one_view(name='first', view=first, result=results['first'], doc=doc,
                          bindings=bindings)
    two = verify_one_view(name='second', view=second, result=results['second'], doc=doc,
                          bindings=bindings)
    if 'observation_request_interval' in full:
        from g1_s3_coverage import inspect_s3
        from g1_reobservation import correlate_read_only, check_post_clear_events, check_stimulus
        rows = full['observations']
        w1 = set(full['windows']['first']['original_packet_indices'])
        w2 = set(full['windows']['second']['original_packet_indices'])
        wr = set(full['observation_request_interval']['original_packet_indices'])
        require(bool(w1 and w2 and wr) and max(w1) < min(wr) <= max(wr) < min(w2),
                'request interval ordering mismatch')
        post = [p for p in rows if p['index'] >= min(w1)]
        require({p['index'] for p in post} == w1 | wr | w2, 'post-clear partition is incomplete')
        request = results['observation_request']
        require(request['request_interval'] == full['observation_request_interval'], 'request interval receipt mismatch')
        rechecked = correlate_read_only([p for p in rows if p['index'] in wr],
                                       request['native_response']['tc']['sequence_count'],
                                       bindings['temp']['target']['id'], 650)
        require(rechecked == request['native_response'], 'native response receipt mismatch')
        coverage = {'first_source': inspect_s3([p for p in rows if p['index'] in w1]),
                    'first_retained': inspect_s3([p for p in first['observations'] if p['index'] in w1]),
                    'second_fresh': inspect_s3([p for p in second['observations'] if p['index'] in w2]),
                    'post_clear_source': inspect_s3(post)}
        require(coverage == results['s3_coverage'] and coverage['first_retained'] == request['s3_coverage'],
                'S3 coverage receipt mismatch')
        require(all(coverage[k]['status'] == 'CONTIGUOUS_OBSERVED_SPAN'
                    for k in ('first_source', 'second_fresh', 'post_clear_source')) and
                coverage['first_retained']['status'] == 'GAPS_OBSERVED' and
                coverage['first_retained']['missing_counts'] == [p['sequence_count'] for p in rows if p['index'] in missing],
                'S3 continuity/omission mismatch')
        require(check_post_clear_events(post, bindings['thermal_event']['target']['id']) == results['post_clear_s5'],
                'continuous S5 receipt mismatch')
        start = full['windows']['first']['start_sim_time_s']
        end = full['windows']['second']['end_sim_time_s']
        require(check_stimulus(full['stimulus_parameter_store_writes'], start, end, 650, .1) == full['stimulus_summary'],
                'stimulus receipt mismatch')
    # Independently inspect S5 auxiliary value via adapter-declared float32.
    injected = [r['raw'] for r in full['interventions']
                if r.get('action') == 'inject_stuck_thermal_fault']
    require(len(injected) == 1, 'fault injection record missing or repeated')
    source_events = by_ref(decode_tm(full['observations'], doc),
                           ('events', 'obc.thermal_hard_limit'), 'event')
    require(len(source_events) == 1 and source_events[0]['aux_values'] == [float(injected[0])],
            'S5 hard-limit auxiliary value differs from recorded fault injection')
    out = {'kind': 'orbitfabric.poc.adapter_driven_parsed_tm_observation',
           'version': 'r1.05a-candidate',
           'result': 'decoded_and_reconciled_with_frozen_v0.4',
           'run_id': full['run_id'], 'adapter_operation': 'existing_target_bindings',
           'adapter_artifact_sha256': sha256(artifact_path),
           'adapter_integration_result_sha256': sha256(result_path),
           'core_input_set_sha256': doc['sources']['core_input_set_sha256'],
           'g1_capture_sha256': sha256(run / 'g1-cplus-full-capture.json'),
           'g1_assessments_sha256': sha256(run / 'g1-cplus-assessments.json'),
           'source_revisions': full['source_revisions'],
           'bindings_used': [dict(source=b['source'], target=b['target'],
                                  observation=b['observation']) for b in doc['bindings']],
           'windows': [one, two],
           'assertions': {'actual_adapter_offsets_used_to_decode': True,
                          'actual_adapter_event_ids_used_to_decode': True,
                          'actual_adapter_mode_map_used_to_decode': True,
                          'frozen_v0.4_verdicts_unchanged': True,
                          'no_native_SRDB_allocations': True},
           'non_claims': ['not original wire TM custody', 'not authenticated producer evidence',
                          'not adapter-driven spacecraft commands or SIL campaign',
                          'not an independent recovery policy',
                          'not full spacecraft readiness or SAFE-exit authority']}
    if not check_only:
        require(not output.exists() or not any(output.iterdir()), 'refusing nonempty output directory')
        output.mkdir(parents=True, exist_ok=True)
        payload = encoded_json(out)
        (output / 'r105-adapter-decoded-observations.json').write_bytes(payload)
        report = '\n'.join([
            '# R1-05A | Adapter-driven parsed-TM observations', '',
            '**Status:** local host-SIL observation consumer; not independent greenfield acceptance.',
            f"Run: `{out['run_id']}`. Adapter artifact SHA256: `{out['adapter_artifact_sha256']}`.",
            f"Core Input Set SHA256: `{out['core_input_set_sha256']}`.", '',
            '| Window | Decoded HK1 raw | Decoded HK3 mode | Frozen verdict |',
            '|---|---|---|---|',
            f"| first | `{one['post_fault_temperature_raw']}` | `{one['post_fault_native_mode_codes']}` | `{one['verdict_from_frozen_evaluator']}` |",
            f"| second | `{two['post_fault_temperature_raw']}` | `{two['post_fault_native_mode_codes']}` | `{two['verdict_from_frozen_evaluator']}` |",
            '', 'PUS packet application-data fields were decoded using adapter-produced HK SID, offset,',
            'width, raw signedness, linear conversion, mode mapping and event ID/severity metadata.',
            'The simulator and original frozen v0.4 verdicts remain owned by the PoC/openSVF.',
            'This is parsed TM, not authenticated wire capture or spacecraft recovery authorization.',
            '',
        ])
        (output / 'R105_ADAPTER_DECODED_REPORT.md').write_text(report, encoding='utf-8')
        rows = [f'{sha256(output / name)}  {name}' for name in
                ('r105-adapter-decoded-observations.json', 'R105_ADAPTER_DECODED_REPORT.md')]
        (output / 'r105-decoding.sha256').write_text('\n'.join(rows)+'\n', encoding='utf-8')
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--integration-result', required=True, type=Path)
    p.add_argument('--bindings', required=True, type=Path)
    p.add_argument('--profile', required=True, type=Path)
    p.add_argument('--core-manifest', required=True, type=Path)
    p.add_argument('--openobsw', required=True, type=Path)
    p.add_argument('--opensvf', required=True, type=Path)
    p.add_argument('--run', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--check-only', action='store_true')
    args = p.parse_args()
    try:
        d = analyze(result_path=args.integration_result.resolve(),
                    artifact_path=args.bindings.resolve(), profile_path=args.profile.resolve(),
                    core_manifest=args.core_manifest.resolve(), obsw=args.openobsw.resolve(),
                    svf=args.opensvf.resolve(), run=args.run.resolve(), output=args.out.resolve(),
                    check_only=args.check_only)
    except (AdmissionError, ValueError, OSError, KeyError, TypeError,
            __import__('subprocess').CalledProcessError) as exc:
        print(f'R1-05A BLOCKED: {type(exc).__name__}: {exc}', file=sys.stderr)
        raise SystemExit(2) from exc
    first, second = d['windows']
    print('R1-05A ADAPTER-DRIVEN OBSERVATIONS: PASS')
    print(f"First {first['verdict_from_frozen_evaluator']}: HK1={len(first['post_fault_temperature_raw'])} HK3={len(first['post_fault_native_mode_codes'])}")
    print(f"Second {second['verdict_from_frozen_evaluator']}: HK1={len(second['post_fault_temperature_raw'])} HK3={len(second['post_fault_native_mode_codes'])}")
    if not args.check_only:
        print(f'R1-05A evidence: {args.out}')

if __name__ == '__main__':
    main()
