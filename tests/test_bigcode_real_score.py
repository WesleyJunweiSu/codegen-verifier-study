import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import bigcode_real_score as real
from bigcode_transport import pack,digest

class RealScoreTests(unittest.TestCase):
    def make(self,folder):
        fixture=json.loads((Path(__file__).resolve().parents[1]/'configs/bigcode-batch-fixture.json').read_text())
        e=fixture['enrollment'];p=pack(e,0,fixture['hidden_rows'],fixture['public'])
        m={'logical_task_count':48,'final_rows_returned':0,'enrollment_sha256':digest(e),'payload_sha256':{'0':{'canonical':digest(p)}}}
        for name,value in [('enrollment.json',e),('manifest.json',m),('batch-0.json',p)]:
            (folder/name).write_text(json.dumps(value))
        return p,m
    def test_literal_payload_then_content_tamper_refused(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);p,m=self.make(folder)
            self.assertEqual(len(real.load_batch(folder,0)[0]['tasks']),12)
            p['hidden_rows'][0]['test_code']+='tampered'
            (folder/'batch-0.json').write_text(json.dumps(p))
            with self.assertRaisesRegex(ValueError,'payload_hash'):real.load_batch(folder,0)
    def test_foreign_manifest_and_batch_refused(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);p,m=self.make(folder);m['final_rows_returned']=1
            (folder/'manifest.json').write_text(json.dumps(m))
            with self.assertRaisesRegex(ValueError,'invalid_manifest'):real.load_batch(folder,0)
            with self.assertRaisesRegex(ValueError,'invalid_batch'):real.load_batch(folder,4)
    def test_second_dispatch_or_retry_refused_before_payload(self):
        for run,attempt in [('2','1'),('1','2')]:
            with patch.dict(os.environ,{'GITHUB_ACTIONS':'true','GITHUB_RUN_NUMBER':run,'GITHUB_RUN_ATTEMPT':attempt}),patch('sys.argv',['x','validate']),patch.object(real,'validate') as v:
                with self.assertRaisesRegex(ValueError,'no_scoring_retries'):real.main()
                v.assert_not_called()
    def test_host_run_refused_before_payload(self):
        with patch('sys.argv',['x','run']),patch.object(real,'load_batch') as load:
            with self.assertRaises((RuntimeError,SystemExit)):real.main()
            load.assert_not_called()

if __name__=='__main__':unittest.main()
