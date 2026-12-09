"""Synthetic presentation tests. No SIL or experimental evidence is generated."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import console as c


def fixture(work):
    out = work/'final-run'; dec = out/'adapter-observation'; dec.mkdir(parents=True)
    bind = work/'attempts/g1'; bind.mkdir(parents=True)
    def write(p, data):
        p.write_text(json.dumps(data))
    write(bind/'existing_target_bindings.json', {'test': 'synthetic'})
    write(bind/'integration_result.json', {'test': 'synthetic'})
    bsha = c.digest(bind/'existing_target_bindings.json'); rsha = c.digest(bind/'integration_result.json')
    write(work/'guard-receipt.json', dict(decision='GUARDED_EXECUTION_PASS', supported_lane='g1', operation='existing_target_bindings', returncode=0, wheel_sha256=c.WHEEL, descriptor_sha256=c.DESC, binding_sha256=bsha, result_sha256=rsha))
    write(work/'acquisition.json', dict(wheel_sha256=c.WHEEL, descriptor_sha256=c.DESC, release_version='0.1.2', provider_immutable=True))
    full = dict(run_id='SYNTHETIC-TEST-ONLY', source_revisions={k:v[2] for k,v in c.NATIVE_RELEASES.items()}, simulator_pid_during_run=42, live_binding_source=dict(adapter_artifact_sha256=bsha, official_release_guard_sha256=c.digest(work/'guard-receipt.json'), s12_hard_limit_from_adapter=1250,s12_event_id_from_adapter=81), interventions=[dict(action='inject_stuck_thermal_fault',sim_time_s=3.5,raw=1300),dict(action='clear_thermal_fault',sim_time_s=5)], stimulus_summary=dict(thermal_raw=650,ticks=110), observations=[{}]*3, link_health_at_second_assessment={'tm_dropped':0})
    def assess(v,n): return dict(verdict=v,observed=dict(post_hk1_raw=[650]*n,post_hk3_modes=[1]*5,safe_entry_event_count=1))
    req=dict(required_hk1=5,required_hk3=5,native_response=dict(tc=dict(service=20,subservice=3,parameter_id=1,sequence_count=4),acceptance_packet_index=70,report_packet_index=71,completion_packet_index=72,raw_value_held=650),request_interval=dict(start_sim_time_s=10,end_sim_time_s=11))
    cont=dict(status='CONTIGUOUS_OBSERVED_SPAN',missing_counts=[])
    a=dict(run_id=full['run_id'],live_binding_artifact_sha256=bsha,core=dict(mission={'id':'safe_thermal_evidence_demo'},core_version='1.3.0'),evaluator='experimental-v0.4 (frozen)', first=assess('INDETERMINATE',2),second=assess('ADMISSIBLE',5),observation_request=req, assessment_intervals=dict(first=[5,10],second=[11,16]),s3_coverage=dict(first_retained=dict(status='GAPS_OBSERVED',missing_counts=[45,51,57]),second_fresh=cont,post_clear_source=cont),post_clear_s5=dict(observed_events=[]),bounded_conclusion='Test-only bounded conclusion')
    write(out/'g1-cplus-full-capture.json',full);write(out/'g1-cplus-assessments.json',a)
    for name in c.FILES-{'g1-cplus-full-capture.json','g1-cplus-assessments.json'}: (out/name).write_text('synthetic')
    def manifest(root,name,files): (root/name).write_text(''.join(f'{c.digest(root/f)}  {f}\n' for f in sorted(files)))
    manifest(out,'g1-cplus.sha256',c.FILES)
    windows=[dict(window=n,verdict_from_frozen_evaluator=a[n]['verdict'],post_fault_temperature_raw=a[n]['observed']['post_hk1_raw'],post_fault_native_mode_codes=[1]*5,post_fault_core_mode_labels=['SAFE']*5) for n in ('first','second')]
    write(dec/'r105-adapter-decoded-observations.json',dict(run_id=full['run_id'],adapter_artifact_sha256=bsha,adapter_integration_result_sha256=rsha,g1_capture_sha256=c.digest(out/'g1-cplus-full-capture.json'),g1_assessments_sha256=c.digest(out/'g1-cplus-assessments.json'),result='decoded_and_reconciled_with_frozen_v0.4',windows=windows,bindings_used=[dict(source=dict(id='obc.temperature_raw'),target=dict(name='obc_temperature',id=1),observation=dict(native_engineering_slope=.1,native_engineering_offset=-40))]))
    (dec/'R105_ADAPTER_DECODED_REPORT.md').write_text('synthetic')
    manifest(dec,'r105-decoding.sha256',c.DECODED)


class ConsoleTests(unittest.TestCase):
    def test_replay_read_only(self):
        with tempfile.TemporaryDirectory() as t:
            work=Path(t);fixture(work);before={p:c.digest(p) for p in work.rglob('*') if p.is_file()}
            output=io.StringIO()
            with contextlib.redirect_stdout(output): c.render(work, replay=True, plain=True)
            text=output.getvalue()
            for x in ('REPLAY','no simulator executed now','INDETERMINATE','ADMISSIBLE','45, 51, 57','TC(20,3)','90 degC','[##...] 2/5','Not spacecraft readiness'):
                self.assertIn(x,text)
            self.assertNotIn('EXPERIMENT COMPLETED SUCCESSFULLY',text)
            for x in ('Official release v0.1.2','openOBSW: v0.20','openSVF: v1.3.0',
                      'Recovery assessment policy: v0.4','Other spacecraft subsystems are outside',
                      'not authenticated wire-level evidence','All recorded mode observations',
                      'SAFE is a state. Readiness requires evidence.'):
                self.assertIn(x,text)
            for x in ('Independent review and publication pending','linked local receipt','RC-03','RC-04','Test-only bounded conclusion'):
                self.assertNotIn(x,text)
            self.assertEqual(before,{p:c.digest(p) for p in work.rglob('*') if p.is_file()})
    def test_native_version_label_requires_exact_revision(self):
        self.assertEqual(c.native_release_label('opensvf', '2379d071fd54e00a84397151f94fddbedb50d3a5'), ('openSVF', 'v1.4.0'))
        self.assertEqual(c.native_release_label('openobsw', c.NATIVE_RELEASES['openobsw'][2]), ('openOBSW','v0.20'))
        self.assertEqual(c.native_release_label('openobsw', 'a4c56715cbf5'+'0'*28), ('openOBSW','revision a4c56715cbf5'))
        self.assertEqual(c.native_release_label('other', 'f'*40), ('other','revision ffffffffffff'))
    def test_corrupt_evidence(self):
        with tempfile.TemporaryDirectory() as t:
            work=Path(t);fixture(work);(work/'final-run/g1-cplus-assessments.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'checksum mismatch'): c.read_evidence(work)
    def test_guard_drift(self):
        with tempfile.TemporaryDirectory() as t:
            work=Path(t);fixture(work);(work/'attempts/g1/existing_target_bindings.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'provenance mismatch'): c.read_evidence(work)
    def test_existing_work_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            work=Path(t)
            with self.assertRaisesRegex(ValueError,'work root exists'): c.execute(work,work/'log',False,True)
    def test_status_and_verbose_logs(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); reader=root/'reader';reader.mkdir();(reader/'reproduce.sh').write_text('''#!/bin/bash\necho INTERNAL_LOG\ncase "$1" in\n--offline) echo 'G1 CONSOLIDATED OFFLINE: PASS';;\n--prepare) echo 'G1 PREPARATION: PASS';;\n--live) echo 'G1 Q1 LOCAL EXECUTION: PASS';;\nesac\n''')
            for verbose in (False,True):
                out=io.StringIO();log=root/f'log-{verbose}'
                with patch.object(c,'READER',reader),contextlib.redirect_stdout(out): self.assertEqual(c.execute(root/'work',log,verbose,True),0)
                self.assertIn('INTERNAL_LOG',log.read_text());self.assertEqual('INTERNAL_LOG' in out.getvalue(),verbose)
    def test_failed_stage_never_passes(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/'reproduce.sh').write_text('echo broken; exit 7\n')
            with patch.object(c,'READER',root),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()): self.assertEqual(c.execute(root/'work',root/'log',False,True),7)
            self.assertIn('broken',(root/'log').read_text());self.assertNotIn('--prepare',(root/'log').read_text())

if __name__=='__main__': unittest.main()
