"""Offline decoder tests using pinned G1 A capture and independent synthetic mapping."""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE/'tools'))
from r105_binding_consumer import AdmissionError, decode_tm
from r105_g1_assessment import accept_g1_binding, by_ref

FIXTURE = PACKAGE.parent / 'fixtures/g1-thermal-a.json'
# Independent reader bundle: fixture is packaged, never taken from author paths.


def fake_doc():
    def b(ident, src, tgt, obs):
        return {'binding_id':ident,'source':{'domain':src[0],'id':src[1]},
                'target':{'domain':tgt[0],'id':tgt[1], 'name':tgt[2]},
                'disposition':'reuse_existing_read_only','observation':obs}
    return {'bindings':[
        b('tm.temperature',('telemetry','obc.temperature_raw'),('parameter',1,'obc_temperature'),
          {'service':3,'subservice':25,'hk_sid':1,'app_data_value_offset':1,
           'width_bytes':2,'raw_type':'int16','byte_order':'big',
           'source_unit':'raw_count','native_engineering_unit':'degC',
           'native_engineering_slope':0.1,'native_engineering_offset':-40.,
           'limit_binding':{'raw':1250}}),
        b('tm.mode',('telemetry','obc.mode'),('parameter',16385,'obc_mode'),
          {'service':3,'subservice':25,'hk_sid':3,'app_data_value_offset':1,
           'width_bytes':1,'raw_type':'uint8','byte_order':'big',
           'core_enum_to_native':{'SAFE':1,'NOMINAL':2}}),
        b('event.thermal',('events','obc.thermal_hard_limit'),('event',81,'temperature_hard_limit'),
          {'service':5,'subservice':4,'event_id':81,'severity':'HIGH',
           'safe_trigger':True,'event_aux_types':['float32']}),
        b('event.safe',('events','obc.safe_entry'),('event',2,'safe_mode_entry'),
          {'service':5,'subservice':4,'event_id':2,'severity':'HIGH',
           'safe_trigger':False,'event_aux_types':[]})]}

class DecoderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture=json.loads(FIXTURE.read_text())

    def test_adapter_offsets_decode_real_A(self):
        rows=decode_tm(self.fixture['observations'],fake_doc())
        t=[r for r in by_ref(rows,('telemetry','obc.temperature_raw'),'scalar')
           if r['phase']=='post_fault_observation']
        m=[r for r in by_ref(rows,('telemetry','obc.mode'),'enum')
           if r['phase']=='post_fault_observation']
        self.assertEqual([x['raw_value'] for x in t],[650]*5)
        self.assertEqual([x['native_engineering_value'] for x in t],[25.]*5)
        self.assertEqual([x['core_label'] for x in m],['SAFE']*5)
        self.assertEqual(len(by_ref(rows,('events','obc.thermal_hard_limit'),'event')),1)
        self.assertEqual(len(by_ref(rows,('events','obc.safe_entry'),'event')),1)

    def test_temperatures_genuinely_use_adapter_offset(self):
        doc=fake_doc();doc['bindings'][0]['observation']['app_data_value_offset']=2
        t=[r for r in decode_tm(self.fixture['observations'],doc)
           if r['source']['id']=='obc.temperature_raw' and r['phase']=='post_fault_observation']
        self.assertNotEqual([r['raw_value'] for r in t],[650]*5)

    def test_temperature_byte_width_mismatch_rejected(self):
        doc=fake_doc();doc['bindings'][0]['observation']['width_bytes']=1
        with self.assertRaises(AdmissionError):decode_tm(self.fixture['observations'],doc)

    def test_mode_map_genuinely_used(self):
        doc=fake_doc();doc['bindings'][1]['observation']['core_enum_to_native']={'SAFE':2,'NOMINAL':1}
        m=[r for r in decode_tm(self.fixture['observations'],doc)
           if r['source']['id']=='obc.mode' and r['phase']=='post_fault_observation']
        self.assertEqual([x['core_label'] for x in m],['NOMINAL']*5)
        with self.assertRaises(AdmissionError):accept_g1_binding(doc)

    def test_event_id_mutation_changes_observation(self):
        doc=fake_doc();doc['bindings'][2]['observation']['event_id']=99
        self.assertEqual(len(by_ref(decode_tm(self.fixture['observations'],doc),
                                    ('events','obc.thermal_hard_limit'),'event')),0)

    def test_truncated_HK_rejected(self):
        record={'index':0,'service':3,'subservice':25,'app_data_hex':'01','phase':'post_fault_observation','sim_time_s':6.}
        with self.assertRaises(AdmissionError):decode_tm([record],fake_doc())

    def test_truncated_S5_rejected(self):
        record={'index':0,'service':5,'subservice':4,'app_data_hex':'0051','phase':'fault','sim_time_s':3.5}
        with self.assertRaises(AdmissionError):decode_tm([record],fake_doc())

    def test_nonfinite_event_aux_rejected(self):
        record={'index':0,'service':5,'subservice':4,'app_data_hex':'00517fc00000','phase':'fault','sim_time_s':3.5}
        with self.assertRaises(AdmissionError):decode_tm([record],fake_doc())

    def test_duplicate_packet_index_rejected(self):
        packet={'index':2,'service':1,'subservice':1,'app_data_hex':'','phase':'fault','sim_time_s':3.5}
        with self.assertRaises(AdmissionError):decode_tm([packet,packet],fake_doc())

    def test_g1_missing_binding_rejected(self):
        doc=fake_doc();doc['bindings']=doc['bindings'][:-1]
        with self.assertRaises(AdmissionError):accept_g1_binding(doc)

    def test_g1_event_severity_drift_rejected(self):
        doc=fake_doc();doc['bindings'][3]['observation']['severity']='INFO'
        with self.assertRaises(AdmissionError):accept_g1_binding(doc)

    def test_unknown_enum_code_rejected(self):
        doc=fake_doc()
        p={'index':0,'service':3,'subservice':25,'app_data_hex':'0303',
           'phase':'post_fault_observation','sim_time_s':6.}
        with self.assertRaises(AdmissionError):decode_tm([p],doc)

if __name__=='__main__':unittest.main()
