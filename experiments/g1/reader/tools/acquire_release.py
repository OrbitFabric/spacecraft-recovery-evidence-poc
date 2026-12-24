"""Resolve one exact public Catalog entry; do not repeat the Catalog E2E suite."""
from __future__ import annotations

import argparse
import json
import os
import urllib.request
from pathlib import Path

from orbitfabric.adapter_manager import AdapterCatalog, ProjectLockService, select_exact_release
from orbitfabric.adapter_manager.models import AdapterSourceCoordinate
from orbitfabric_github_release_source import GitHubApiClient, GitHubReleaseSource
from r105_binding_consumer import require, sha256

CATALOG_PIN = '40fd0ada2019d5eb4a23985b2264708ec676ae91'
BASE = f'https://raw.githubusercontent.com/OrbitFabric/orbitfabric-adapter-catalog/{CATALOG_PIN}'
WHEEL = 'orbitfabric_openobsw_opensvf_adapter-0.1.2-py3-none-any.whl'
WHEEL_SHA = '020149135c96bc0eb063095dd128d7378cb301b8e1bc7fee81ef76a4af5c0695'
DESCRIPTOR_SHA = '254d2a7dbc85178f8e6c64da113bf2a5c14f5a96bea1234f72a26a8b3754a7af'


class MetadataAuthenticatedClient(GitHubApiClient):
    def download(self, url: str) -> bytes:
        return GitHubApiClient().download(url)


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={'User-Agent': 'orbitfabric-g1-poc/0.1'})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, required=True)
    work = parser.parse_args().work.resolve()
    require(work.is_dir() and not (work / 'acquisition').exists(), 'new acquisition root required')
    catalog_path, lock_path = work / 'catalog.json', work / 'project-lock.json'
    for path, url in [(catalog_path, f'{BASE}/catalog.json'),
                      (lock_path, f'{BASE}/e2e/locks/openobsw-opensvf-0.1.2.json')]:
        with path.open('xb') as f:
            f.write(fetch(url))
    catalog = AdapterCatalog.model_validate_json(catalog_path.read_bytes())
    coordinate = AdapterSourceCoordinate(authority='github.com/OrbitFabric', publisher='orbitfabric', name='openobsw-opensvf')
    selection = select_exact_release(catalog, coordinate, '0.1.2')
    lock = ProjectLockService().load(lock_path)
    require(len(lock.adapters) == 1, 'unexpected project lock')
    entry = lock.adapters[0]
    require(entry.source_coordinate == selection.source_coordinate == coordinate and
            entry.release_version == selection.release_version == '0.1.2' and
            entry.release_descriptor.sha256 == selection.release_descriptor_digest.value == DESCRIPTOR_SHA,
            'Catalog/Project Lock release identity mismatch')
    require(json.loads(lock_path.read_text())['adapters'][0]['artifact']['sha256'] == WHEEL_SHA,
            'Project Lock artifact digest mismatch')
    source = GitHubReleaseSource(client=MetadataAuthenticatedClient(token=os.environ.get('GH_TOKEN')))
    resolved = source.resolve(selection, work / 'acquisition')
    facts = resolved.provider_facts
    require(facts.immutable is True, 'provider release is not immutable')
    desc = Path(resolved.resolved_release.descriptor_path).resolve()
    candidates = list((work / 'acquisition').rglob(WHEEL))
    require(len(candidates) == 1, 'expected exactly one acquired wheel')
    wheel = candidates[0].resolve()
    require(desc.is_relative_to(work / 'acquisition') and wheel.is_relative_to(work / 'acquisition') and
            sha256(desc) == DESCRIPTOR_SHA and sha256(wheel) == WHEEL_SHA and wheel.stat().st_size == 72589,
            'acquired release bytes do not match published identity')
    receipt = {'catalog_commit': CATALOG_PIN, 'source_coordinate': coordinate.model_dump(mode='json'),
               'release_version': '0.1.2', 'provider_repository': str(facts.repository),
               'provider_release_ref': str(facts.release_ref), 'provider_immutable': facts.immutable,
               'descriptor_path': str(desc), 'descriptor_sha256': DESCRIPTOR_SHA,
               'wheel_path': str(wheel), 'wheel_sha256': WHEEL_SHA,
               'catalog_sha256': sha256(catalog_path), 'lock_sha256': sha256(lock_path)}
    with (work / 'acquisition.json').open('x') as f:
        json.dump(receipt, f, indent=2, sort_keys=True)
        f.write('\n')
    print('G1 CATALOG ACQUISITION: PASS (one exact release; no E2E requalification)')


if __name__ == '__main__':
    main()
