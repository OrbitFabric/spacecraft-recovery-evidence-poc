#!/usr/bin/env python3
"""G1 PoC runtime uses the installed adapter bindings in live OpenSVF control and observation.

This is NOT a generic adapter operation, a native SVF campaign generator, nor
qualified flight software. G1-specific evidence policy remains exclusively in
PoC and frozen evaluator v0.4. No upstream modifications.
"""
from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

from r105_binding_consumer import (AdmissionError, decode_tm, require,
                                   sha256, verify_adapter_receipt)
from r105_g1_assessment import accept_g1_binding

class BoundRuntime:
    def __init__(self, doc: dict[str, Any]):
        self.doc = doc
        self.bindings = accept_g1_binding(doc)  # G1 PoC-owned requirements
        self.temp = self.bindings['temp']
        self.mode = self.bindings['mode']
        self.thermal = self.bindings['thermal_event']
        self.safe_entry = self.bindings['safe_event']
        self.temperature_parameter_id = self.temp['target']['id']
        self.hard_limit_raw = self.temp['observation']['limit_binding']['raw']
        self.soft_limit_event = 0x0050  # openSVF fixture-native S12 parameter, NOT bound in G1
        self.high_severity_subtype = self.thermal['observation']['subservice']
        self.safe_code = self.mode['observation']['core_enum_to_native']['SAFE']
        self.nominal_code = self.mode['observation']['core_enum_to_native']['NOMINAL']
        self.temp_sid = self.temp['observation']['hk_sid']
        self.mode_sid = self.mode['observation']['hk_sid']
        self.hard_event_id = self.thermal['observation']['event_id']
        self.safe_entry_event_id = self.safe_entry['observation']['event_id']
        require(type(self.temperature_parameter_id) is int and self.temperature_parameter_id > 0,
                'invalid adapter S12 parameter identity')
        require(type(self.hard_limit_raw) in (float, int), 'invalid adapter thermal threshold')
        require(type(self.high_severity_subtype) is int and self.high_severity_subtype == 4,
                'only native PUS TM(5,4) HIGH event is qualified for this PoC')
        require(self.temp_sid != self.mode_sid, 'G1 parameter HK source SID collision')

    @classmethod
    def from_receipt(cls, *, result_path: Path, artifact_path: Path, core_manifest: Path,
                     profile_path: Path, obsw: Path, svf: Path):
        doc = verify_adapter_receipt(result_path=result_path, artifact_path=artifact_path,
                                     core_manifest=core_manifest, profile_path=profile_path,
                                     obsw=obsw, svf=svf)
        return cls(doc)

    def s12_build_args(self, raw_fault: float | int, high_limit_id: int) -> tuple:
        """Native TC(12,3) argument tuple; ID, threshold, severity originate from adapter."""
        require(raw_fault > self.hard_limit_raw, 'fault stimulus must exceed adapter hard limit')
        require(type(high_limit_id) is int and high_limit_id == self.hard_event_id,
                'S12 event ID is not adapter-qualified')
        return (self.temperature_parameter_id, None, self.hard_limit_raw,
                self.soft_limit_event, self.hard_event_id,
                self.high_severity_subtype)

    @staticmethod
    def _rows(packets: list[Any]) -> list[dict[str, Any]]:
        return [{'index': i, 'service': p.service, 'subservice': p.subservice,
                 'app_data_hex': p.app_data.hex()} for i, p in enumerate(packets)]

    def decoded(self, packets: list[Any]) -> list[dict[str, Any]]:
        return decode_tm(self._rows(packets), self.doc)

    def decoded_source(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return decode_tm(records, self.doc)

    @staticmethod
    def _of_ref(decoded: list[dict[str, Any]], source_id: str) -> list[dict[str, Any]]:
        return [r for r in decoded if r['source']['id'] == source_id]

    def temperatures(self, packets: list[Any]) -> list[int]:
        return [r['raw_value'] for r in self._of_ref(self.decoded(packets),
                                                     self.temp['source']['id'])]

    def modes(self, packets: list[Any]) -> list[int]:
        return [r['native_code'] for r in self._of_ref(self.decoded(packets),
                                                      self.mode['source']['id'])]

    def events(self, packets: list[Any], event: dict[str, Any]) -> list[bytes]:
        """Return original S5 payloads selected by adapter event identity."""
        obs = event['observation']
        return [p.app_data for p in packets
                if p.service == obs['service'] and p.subservice == obs['subservice']
                and len(p.app_data) >= 2 and int.from_bytes(p.app_data[:2], 'big') == obs['event_id']]

    def is_temperature_hk(self, packet: dict[str, Any]) -> bool:
        obs = self.temp['observation']
        if (packet.get('service'), packet.get('subservice')) != (obs['service'], obs['subservice']):
            return False
        blob = bytes.fromhex(packet['app_data_hex'])
        return len(blob) > 0 and blob[0] == obs['hk_sid']

    def assert_window_hk(self, records: list[dict], indices: set[int],
                         expected_raw: int, expected_mode: int, expected_count: int):
        post = [p for p in records if p['index'] in indices]
        decoded = self.decoded_source(post)
        temp = [r['raw_value'] for r in self._of_ref(decoded, self.temp['source']['id'])]
        modes = [r['native_code'] for r in self._of_ref(decoded, self.mode['source']['id'])]
        require(len(temp) == len(modes) == expected_count, 'adapter-bound HK cadence differs')
        require(set(temp) == {expected_raw} and set(modes) == {expected_mode},
                'adapter-bound native HK contradicts expected state')
        bad = [r for r in decoded if r['representation'] == 'event'
               and r['event_id'] == self.hard_event_id]
        require(not bad, 'adapter-bound thermal fault recurred')
        return temp, modes


def set_nominal_at_obt(h: Any, obt: int, native_nominal_code: int) -> None:
    """PoC-owned setup using the adapter's core enum -> native mode map."""
    h.run(3)
    h.tc(9, 128, struct.pack('>I', obt))
    h.adapter.receive('dhs.obc.mode_cmd', float(native_nominal_code))
    h.run(12)
    h.take()
