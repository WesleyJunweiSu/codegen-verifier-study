import copy,json,tempfile
from pathlib import Path
import unittest
from bigcode_transport import pack,unpack,digest,aggregate_artifacts
ROOT=Path(__file__).resolve().parents[1]

class TransportTests(unittest.TestCase):
    def setUp(self):self.f=json.loads((ROOT/"configs/bigcode-batch-fixture.json").read_text())
    def package(self):return pack(self.f["enrollment"],0,self.f["hidden_rows"],self.f["public"])
    def test_roundtrip_exact_batch(self):
        p=self.package(); b,h=unpack(json.loads(json.dumps(p)),digest(p),self.f["enrollment"])
        self.assertEqual(b,self.f["enrollment"]["batches"][0]);self.assertEqual(h,self.f["hidden_rows"])
    def test_changed_program_test_or_manifest_rejected(self):
        p=self.package();h=digest(p)
        p["hidden_rows"][0]["test_code"]="changed"
        with self.assertRaisesRegex(ValueError,"payload_hash"):unpack(p,h,self.f["enrollment"])
        p=self.package();p["batch"]["tasks"][0]["decisions"][0]["code"]="changed"
        with self.assertRaises(ValueError):unpack(p,digest(p),self.f["enrollment"])
    def test_foreign_duplicate_or_scaffold_rows_rejected(self):
        for mode in ("foreign","duplicate","scaffold"):
            f=copy.deepcopy(self.f)
            if mode=="foreign":f["hidden_rows"][0]["task_id"]="final/protected"
            elif mode=="duplicate":f["hidden_rows"][0]=f["hidden_rows"][1]
            else:f["hidden_rows"][0]["code_prompt"]="changed"
            with self.assertRaises(ValueError):pack(f["enrollment"],0,f["hidden_rows"],f["public"])
    def test_aggregate_rejects_cross_batch_and_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"results.jsonl";p.write_text(json.dumps({"task_id":"literal/12","outcomes":{"reasoning":"success","iid":"success"}})+"\n")
            with self.assertRaises(ValueError):aggregate_artifacts(self.f["enrollment"],[(0,p)])
            p.write_text("")
            with self.assertRaises(ValueError):aggregate_artifacts(self.f["enrollment"],[(0,p),(0,p)])
    def test_expected_missingness_math(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"results.jsonl";p.write_text("".join(json.dumps({"task_id":t,"outcomes":o})+"\n" for t,o in self.f["expected"].items()))
            a=aggregate_artifacts(self.f["enrollment"],[(0,p)])
            self.assertEqual(a["paired_difference_bounds"],self.f["expected_paired_bounds"])
            self.assertEqual(a["denominator"],48)
if __name__=="__main__":unittest.main()
