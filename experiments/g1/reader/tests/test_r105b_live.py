from __future__ import annotations
import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from r105b_runtime import BoundRuntime, set_nominal_at_obt


def mock_doc():
    def b(src, domain, target_id, **kwargs):
        return {'binding_id': f'bind.{src}', 'source': {'domain': 'telemetry' if domain=='parameter' else 'events', 'id': src},
                'target': {'domain':domain, 'id':target_id}, 'observation':kwargs}
    return {'bindings': [
        b('obc.temperature_raw','parameter',1,raw_type='int16',source_unit='raw_count',
          native_engineering_unit='degC',limit_binding={'raw':1250},
          service=3,subservice=25,hk_sid=1,app_data_value_offset=1,width_bytes=2,
          native_engineering_slope=0.1,native_engineering_offset=-40.0),
        b('obc.mode','parameter',16385,service=3,subservice=25,hk_sid=3,
          raw_type='uint8',app_data_value_offset=1,width_bytes=1,
          core_enum_to_native={'SAFE':1,'NOMINAL':2}),
        b('obc.thermal_hard_limit','event',81,service=5,subservice=4,event_id=81,
          severity='HIGH',safe_trigger=True,event_aux_types=['float32']),
        b('obc.safe_entry','event',2,service=5,subservice=4,event_id=2,
          severity='HIGH',safe_trigger=False,event_aux_types=[]),
    ]}

class LiveBindingTests(unittest.TestCase):
    def setUp(self): self.runtime=BoundRuntime(mock_doc())
    def test_adapter_id_drives_s12(self):
        self.assertEqual(self.runtime.s12_build_args(1300,81),(1,None,1250,0x0050,81,4))
        doc=mock_doc();doc['bindings'][0]['target']['id']=301
        b=BoundRuntime(doc)
        self.assertEqual(b.s12_build_args(1300,81)[0],301)
    def test_adapter_threshold_drift_is_blocked_by_frozen_policy(self):
        doc=mock_doc();doc['bindings'][0]['observation']['limit_binding']['raw']=1200
        with self.assertRaises(ValueError):BoundRuntime(doc)
    def test_wrong_fault_s12_event_blocks(self):
        with self.assertRaises(ValueError):self.runtime.s12_build_args(1300,82)
    def test_fault_stimulus_below_limit_blocks(self):
        with self.assertRaises(ValueError):self.runtime.s12_build_args(1200,81)
    def test_native_nominal_code_controls_setup(self):
        class Fake:
            def __init__(self):self.actions=[];self.adapter=SimpleNamespace(receive=lambda p,v:self.actions.append(('mode',p,v)))
            def run(self,n):self.actions.append(('run',n))
            def tc(self,a,b,data):self.actions.append(('tc',a,b,data))
            def take(self):self.actions.append(('take',))
        fake=Fake();set_nominal_at_obt(fake,120,7)
        self.assertIn(('mode','dhs.obc.mode_cmd',7.0),fake.actions)
    def test_adapter_hk_offsets_drive_live_observation(self):
        packets=[SimpleNamespace(service=3,subservice=25,app_data=bytes.fromhex('01028a0000')),
                 SimpleNamespace(service=3,subservice=25,app_data=bytes.fromhex('0301'))]
        self.assertEqual(self.runtime.temperatures(packets),[650])
        self.assertEqual(self.runtime.modes(packets),[1])
        doc=mock_doc();doc['bindings'][0]['observation']['app_data_value_offset']=3
        self.assertNotEqual(BoundRuntime(doc).temperatures(packets),[650])
    def test_adapter_event_identity_used(self):
        pkt=SimpleNamespace(service=5,subservice=4,app_data=bytes.fromhex('005144a28000'))
        self.assertEqual(len(self.runtime.events([pkt],self.runtime.thermal)),1)
        doc=mock_doc();doc['bindings'][2]['observation']['event_id']=83
        b=BoundRuntime(doc)
        self.assertEqual(b.events([pkt],b.thermal),[])
    def test_bad_event_pus_subservice_blocks(self):
        doc=mock_doc();doc['bindings'][2]['observation']['subservice']=3
        with self.assertRaises(ValueError):BoundRuntime(doc)
    def test_live_window_uses_bound_offsets(self):
        rows=[{'index':0,'service':3,'subservice':25,'app_data_hex':'01028a0000'},
              {'index':1,'service':3,'subservice':25,'app_data_hex':'0301'}]
        self.assertEqual(self.runtime.assert_window_hk(rows,{0,1},650,1,1),([650],[1]))
        bad=copy.deepcopy(rows);bad[0]['app_data_hex']='0105150000'
        with self.assertRaises(ValueError):self.runtime.assert_window_hk(bad,{0,1},650,1,1)

if __name__=='__main__':unittest.main()
