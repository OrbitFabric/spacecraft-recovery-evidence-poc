"""Install the Catalog-acquired release once in the qualified Core 1.2 host."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
from pathlib import Path

from orbitfabric.adapter_manager import AdapterManager
from r105_binding_consumer import read_json, require, sha256


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, required=True)
    work = parser.parse_args().work.resolve()
    receipt = read_json(work / 'acquisition.json')
    require(importlib.metadata.version('orbitfabric') == '1.2.0', 'wrong guarded host Core version')
    desc, wheel = Path(receipt['descriptor_path']), Path(receipt['wheel_path'])
    require(sha256(desc) == receipt['descriptor_sha256'] == '254d2a7dbc85178f8e6c64da113bf2a5c14f5a96bea1234f72a26a8b3754a7af' and
            sha256(wheel) == receipt['wheel_sha256'] == '020149135c96bc0eb063095dd128d7378cb301b8e1bc7fee81ef76a4af5c0695',
            'published release identity mismatch')
    state = work / 'adapter-state'
    require(not state.exists(), 'new adapter state required')
    manager = AdapterManager(state_root=state)
    record = manager.install(desc, wheel, artifact_id='python-wheel', expected_descriptor_sha256=receipt['descriptor_sha256'])
    require(manager.verify(record.instance_id).passed, 'installed release verification failed')
    with (work / 'install.json').open('x') as f:
        json.dump(record.model_dump(mode='json'), f, indent=2, sort_keys=True)
        f.write('\n')
    print('G1 OFFICIAL PRODUCT INSTALL: PASS')


if __name__ == '__main__':
    main()
