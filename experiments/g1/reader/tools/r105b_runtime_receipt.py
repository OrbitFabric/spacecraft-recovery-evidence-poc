#!/usr/bin/env python3
"""Verify live-intervention provenance is exactly the admitted installed adapter binding.

This links the live run to the resolved values; the adapter does not generate
PUS TC packets and cannot attest to the underlying simulator process.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from r105_binding_consumer import AdmissionError, read_json, require, sha256
from r105_g1_assessment import accept_g1_binding


def verify(run: Path, artifact: Path) -> dict:
    source=read_json(run/'g1-cplus-full-capture.json')
    assessments=read_json(run/'g1-cplus-assessments.json')
    doc=read_json(artifact)
    bind=accept_g1_binding(doc)
    info=source.get('live_binding_source')
    require(isinstance(info,dict) and info.get('operation')=='existing_target_bindings',
            'missing live adapter binding provenance')
    require(info['adapter_artifact_sha256']==sha256(artifact)==assessments.get('live_binding_artifact_sha256'),
            'run is not linked to the exact adapter binding bytes')
    temp=bind['temp'];therm=bind['thermal_event'];mode=bind['mode']
    require(info['s12_parameter_id_from_adapter']==temp['target']['id'], 'S12 parameter drift')
    require(info['s12_event_id_from_adapter']==therm['target']['id'], 'S12 event ID drift')
    require(info['s12_hard_limit_from_adapter']==temp['observation']['limit_binding']['raw'],
            'S12 threshold drift')
    require(info['native_safe_code_from_adapter']==mode['observation']['core_enum_to_native']['SAFE'],
            'native SAFE mode drift')
    events=[x for x in source['interventions'] if x.get('action')=='configure_s12_high_limit']
    require(len(events)==1 and events[0]['threshold_raw']==info['s12_hard_limit_from_adapter']
            and events[0]['adapter_parameter_id']==info['s12_parameter_id_from_adapter']
            and events[0]['adapter_event_id']==info['s12_event_id_from_adapter'],
            'live S12 intervention differs from adapter binding')
    return info

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
    p.add_argument('--bindings',type=Path,required=True)
    a=p.parse_args()
    try:
        d=verify(a.run,a.bindings)
    except (AdmissionError,ValueError,TypeError,KeyError,OSError) as exc:
        p.exit(2,f'R1-05B LIVE PROVENANCE: BLOCKED: {exc}\n')
    print('R1-05B LIVE PROVENANCE: PASS (adapter artifact linked to live S12/SAFE intervention)')
