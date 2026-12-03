"""Receipt integrity and view-projection negative tests (offline synthetic inputs)."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PACKAGE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PACKAGE/'tools'))
from r105_binding_consumer import AdmissionError, encoded_json, sha256, verify_adapter_receipt
from r105_g1_assessment import check_source_view


def repo(root:Path,files:dict[str,bytes]):
    root.mkdir(parents=True)
    subprocess.run(['git','init','-q',str(root)],check=True)
    for key,value in files.items():
        p=root/key;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(value)
    subprocess.run(['git','-C',str(root),'add','.'],check=True)
    subprocess.run(['git','-C',str(root),'-c','user.name=R105','-c','user.email=r105@example.invalid',
                    'commit','-qm','pinned'],check=True)
    return subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)
        native={f'srdb/data/{key}.yaml':(f'{key}: []\n').encode() for key in ('parameters','hk_sets','events')}
        self.obs=self.p/'obs';self.svf=self.p/'svf'
        self.obs_sha=repo(self.obs,native)
        self.svf_sha=repo(self.svf,{'README':'svf\n'.encode()})
        self.core=self.p/'core.json'; self.profile=self.p/'profile.yaml'
        core={'kind':'orbitfabric.integration_input_set','mission':{'id':'another_mission','model_version':'0.2.0'},
              'input_set_sha256':'a'*64,'load_result':'loaded','lint_result':'passed'}
        self.core.write_bytes(encoded_json(core));self.profile.write_text('profile: demo\n')
        self.out=self.p/'out';self.out.mkdir()
        self.binding=self.out/'existing_target_bindings.json';self.result=self.out/'integration_result.json'
        s={'core_manifest_sha256':sha256(self.core),'core_input_set_sha256':core['input_set_sha256'],
           'profile_sha256':sha256(self.profile),'adapter_operation_sha256':'b'*64,
           'adapter_resolver_sha256':'b'*64,'profile_schema_sha256':'c'*64,
           'openobsw_commit':self.obs_sha,'opensvf_commit':self.svf_sha,
           'native_yaml_sha256':{k:sha256(self.obs/f'srdb/data/{k}.yaml') for k in ('parameters','hk_sets','events')}}
        self.doc={'kind':'orbitfabric.openobsw_opensvf.existing_target_binding',
                  'result':'existing_native_targets_resolved', 'no_new_allocations':True,
                  'mission':core['mission'],'profile':{'id':'generic','version':'1'},'sources':s,
                  'bindings':[{'binding_id':'b1','source':{'domain':'telemetry','id':'s1'},
                               'target':{'domain':'parameter','id':42,'name':'param42'},
                               'disposition':'reuse_existing_read_only',
                               'observation':{'service':3,'subservice':25,'hk_sid':1,
                                              'app_data_value_offset':1,'width_bytes':2,'raw_type':'int16'}}]}
        self.res={'kind':'orbitfabric.integration_result','result':'succeeded',
                  'operation':{'id':'existing_target_bindings'},'adapter':{'version':'0.1.2'},
                  'inputs':{'operation_inputs':[], 'core_input_set':{'sha256':core['input_set_sha256']},
                            'profile':{'sha256':sha256(self.profile),'id':'generic'}},
                  'artifacts':[{'id':'binding.existing_native_targets','status':'generated',
                                'path':self.binding.name,'sha256':''}],
                  'mappings':[{'id':'mapping.b1',
                              'sources':[self.doc['bindings'][0]['source']],
                              'profile_bindings':['b1'],
                              'targets':[{'namespace':'obsw-srdb','kind':'parameter','id':'param42'}]}]}
        self.write()

    def write(self):
        self.binding.write_bytes(encoded_json(self.doc))
        self.res['artifacts'][0]['sha256']=sha256(self.binding)
        self.result.write_bytes(encoded_json(self.res))

    def admission(self):
        return verify_adapter_receipt(result_path=self.result, artifact_path=self.binding,
                                      core_manifest=self.core, profile_path=self.profile,
                                      obsw=self.obs, svf=self.svf)

    def test_exact_receipt_accepts(self):
        self.assertEqual(self.admission(),self.doc)

    def test_development_version_rejected(self):
        self.res['adapter']['version'] = '0.1.2.dev0'
        self.write()
        with self.assertRaises(AdmissionError):
            self.admission()

    def test_single_byte_artifact_tamper_rejected(self):
        self.binding.write_bytes(self.binding.read_bytes()+b' ')
        with self.assertRaises(AdmissionError):self.admission()

    def test_sha_recomputed_but_native_srdb_drift_rejected(self):
        self.doc['sources']['native_yaml_sha256']['events']='0'*64
        self.write()
        with self.assertRaises(AdmissionError):self.admission()

    def test_sha_recomputed_but_core_id_drift_rejected(self):
        self.doc['sources']['core_input_set_sha256']='d'*64
        self.write()
        with self.assertRaises(AdmissionError):self.admission()

    def test_changed_profile_rejected(self):
        self.profile.write_text('profile: drift\n')
        with self.assertRaises(AdmissionError):self.admission()

    def test_integr_result_mapping_target_rejected(self):
        self.res['mappings'][0]['targets'][0]['id']='different_target'
        self.write()
        with self.assertRaises(AdmissionError):self.admission()

    def test_upstream_dirty_tracked_file_rejected(self):
        (self.obs/'srdb/data/events.yaml').write_text('events: [changed]\n')
        with self.assertRaises(AdmissionError):self.admission()


class ViewTests(unittest.TestCase):
    def setUp(self):
        self.full={'observations':[{'index':i, 'service':3, 'app_data_hex':f'{i:02x}'} for i in range(7)],
                   'windows':{'first':{'original_packet_indices':[2,3,4]},
                              'second':{'original_packet_indices':[5,6]}}}
        sha=hashlib.sha256(encoded_json(self.full)).hexdigest()
        self.first={'source_sha256':sha,'omitted_source_indices':[3],
                    'observations':[self.full['observations'][i] for i in [0,1,2,4]]}
        self.second={'source_sha256':sha,'omitted_source_indices':[2,3,4],
                     'observations':[self.full['observations'][i] for i in [0,1,5,6]]}

    def test_source_view_accepts_time_order_and_omissions(self):
        check_source_view(self.full,self.first,'first')
        check_source_view(self.full,self.second,'second')

    def test_first_view_future_window_rejected(self):
        self.first['observations'].append(self.full['observations'][5])
        with self.assertRaises(AdmissionError):check_source_view(self.full,self.first,'first')

    def test_second_view_old_window_replay_rejected(self):
        self.second['observations'].append(self.full['observations'][4])
        with self.assertRaises(AdmissionError):check_source_view(self.full,self.second,'second')

    def test_modified_packet_source_rejected(self):
        self.first['observations'][2]={**self.first['observations'][2], 'app_data_hex':'ff'}
        with self.assertRaises(AdmissionError):check_source_view(self.full,self.first,'first')

if __name__=='__main__':unittest.main()
