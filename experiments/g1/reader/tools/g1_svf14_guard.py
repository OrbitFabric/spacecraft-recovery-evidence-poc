#!/usr/bin/env python3
"""PoC-local G1 SVF14 admission using the unchanged released host guard.

This is not the adapter's supported_runner lane or new product qualification.
The original oracle archive is admitted and remains byte-identical. The only
allowed reference delta is the profile's OpenSVF pin and its version; all
binding semantics, source digests, result fields and old replay checks remain.
"""
from __future__ import annotations

import argparse
from functools import partial
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

from g1_svf14_contract import (ADAPTER, DESC_SHA, GUARD_SHA, LANE, OBSW,
    ORACLE_SHA, PROFILE_VERSION, SVF, WHEEL_SHA, need, profile_delta, sha_file)


def load_oracle(root):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('_g1_svf14_base_oracle', root / 'oracle.py')
    need(spec is not None and spec.loader is not None, 'cannot load admitted oracle')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def expected_outputs(oracle, profile_sha, schema_sha, op_sha, resolver_sha, binding_sha):
    binding = oracle.expected_binding('g1', profile_sha, schema_sha, op_sha, resolver_sha)
    binding['sources']['opensvf_commit'] = SVF
    binding['profile']['version'] = PROFILE_VERSION
    result = oracle.expected_result('g1', profile_sha, binding_sha)
    result['inputs']['profile']['version'] = PROFILE_VERSION
    result['evidence'][0]['native_source_commits']['opensvf'] = SVF
    return binding, result


def compare(oracle, *, profile, core, wheel, wheel_sha, installed, output):
    count = oracle.verify_reference()
    reference_profile = oracle.REF / 'g1/profile-v03.yaml'
    def inputs():
        _, schema_sha = oracle.input_identity('g1', reference_profile, core)
        raw = oracle.read(profile)
        need(raw == profile_delta(oracle.read(reference_profile)), 'profile differs outside allowed G1 SVF14 delta')
        return oracle.sha(raw), schema_sha
    p, s = inputs()
    need(wheel_sha == WHEEL_SHA, 'unexpected released wheel identity')
    op, res = oracle.candidate_identity(wheel, wheel_sha, installed)
    output = Path(output).absolute()
    need(output.is_dir() and output.resolve() == output, 'unsafe output root')
    need({x.name for x in output.iterdir()} == {oracle.BIND, oracle.RESULT}, 'unexpected output inventory')
    b = oracle.read(output / oracle.BIND)
    r = oracle.read(output / oracle.RESULT)
    expected_b, expected_r = expected_outputs(oracle, p, s, op, res, oracle.sha(b))
    oracle.same(oracle.exact(b), expected_b, '$binding')
    oracle.same(oracle.exact(r), expected_r, '$result')
    actual = oracle.parse(b)
    replay = oracle.behavioral(actual, output / oracle.BIND)
    need({x.name for x in output.iterdir()} == {oracle.BIND, oracle.RESULT}, 'output inventory changed')
    need(oracle.read(output / oracle.BIND) == b and oracle.read(output / oracle.RESULT) == r,
         'output changed during delta comparison')
    need(inputs() == (p, s), 'input drift during delta comparison')
    need(oracle.candidate_identity(wheel, wheel_sha, installed) == (op, res), 'candidate drift')
    oracle.verify_reference()
    return {'decision': 'SEMANTIC_ORACLE_PASS', 'lane': LANE,
            'reference_files': count, 'reference_seal_sha256': oracle.SEAL_SHA,
            'wheel_sha256': wheel_sha, 'profile_sha256': p, 'schema_sha256': s,
            'operation_sha256': op, 'resolver_sha256': res,
            'binding_sha256': oracle.sha(b), 'result_sha256': oracle.sha(r),
            'binding_count': len(actual['bindings']), 'behavioral': replay,
            'native_source_commits': {'openobsw': OBSW, 'opensvf': SVF},
            'scope': 'PoC-specific source-pin delta; not a new supported product qualification or native execution claim'}


def verify_adapter_source(root):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()
    need(git('rev-parse', 'HEAD') == ADAPTER and
         not git('status', '--porcelain=v1', '--untracked-files=no'), 'released adapter host source drift')
    guard_dir = root / 'tools/guarded_execution'
    need(sha_file(guard_dir / 'guarded_execution.py') == GUARD_SHA, 'released host guard bytes changed')
    return guard_dir


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instance', required=True)
    for name in ('adapter-source', 'state-root', 'workspace', 'output', 'core-manifest', 'profile',
                 'wheel', 'oracle-archive', 'oracle-root'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--wheel-sha', required=True)
    parser.add_argument('--descriptor-sha', required=True)
    args = vars(parser.parse_args())
    try:
        root = args.pop('adapter_source').resolve()
        guard_dir = verify_adapter_source(root)
        own_sha = sha_file(__file__)
        contract_path = Path(__file__).with_name('g1_svf14_contract.py')
        contract_sha = sha_file(contract_path)
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(guard_dir))
        from orbitfabric.adapter_manager.manager import AdapterManager
        from guarded_execution import execute_guarded, canonical
        from supported_runner import admit_oracle
        archive = args.pop('oracle_archive')
        oracle_root = args.pop('oracle_root')
        admit_oracle(archive, oracle_root)
        oracle = load_oracle(canonical(oracle_root))
        oracle.verify_reference()
        need(args['wheel_sha'] == WHEEL_SHA and args['descriptor_sha'] == DESC_SHA,
             'official release identity differs')
        state = canonical(args.pop('state_root'))
        need(state.is_dir(), 'existing Manager state root required')
        instance = args.pop('instance')
        receipt = execute_guarded(AdapterManager(state), instance,
                                  semantic_oracle=partial(compare, oracle),
                                  protected_paths=(archive, oracle_root, root, Path(__file__).resolve(), contract_path.resolve()),
                                  **args)
        need(receipt.get('decision') == 'GUARDED_EXECUTION_PASS' and
             receipt.get('semantic_oracle', {}).get('lane') == LANE, 'delta acceptance absent')
        admit_oracle(archive, oracle_root)
        verify_adapter_source(root)
        need(sha_file(__file__) == own_sha and sha_file(contract_path) == contract_sha,
             'PoC delta source changed during execution')
        receipt.update(poc_lane=LANE, guard_sha256=GUARD_SHA, oracle_archive_sha256=ORACLE_SHA,
                       delta_oracle_sha256=own_sha, delta_contract_sha256=contract_sha,
                       scope='PoC-local guarded delta using released adapter v0.1.2; not supported G1 product lane')
        print(json.dumps(receipt, indent=2, sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps({'decision': 'G1_SVF14_DELTA_REJECTED',
                          'stage': getattr(exc, 'stage', 'PREFLIGHT_OR_INTEGRITY'),
                          'reason': f'{type(exc).__name__}: {exc}'}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
