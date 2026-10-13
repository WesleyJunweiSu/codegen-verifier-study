import hashlib,tempfile,unittest
from pathlib import Path
from bigcode_hidden_projection import project
import pyarrow as pa
import pyarrow.parquet as pq

class ProjectionTests(unittest.TestCase):
    def make(self,d):
        p=Path(d)/"literal.parquet"
        pq.write_table(pa.Table.from_pylist([{"task_id":t,"code_prompt":"literal_"+t,"canonical_solution":"solution_"+t,"test":"test_"+t} for t in ["dev/b","final/sealed","dev/a"]]),p)
        return p,hashlib.sha256(p.read_bytes()).hexdigest(),p.stat().st_size
    def test_logical_filter_before_python_rows_and_exact_order(self):
        with tempfile.TemporaryDirectory() as d:
            p,h,n=self.make(d);r=project(p,["dev/a","dev/b"],h,n)
            self.assertEqual([x["task_id"] for x in r],["dev/a","dev/b"])
            self.assertTrue(all("sealed" not in str(x) for x in r))
            self.assertEqual(r[0]["test_code"],"test_dev/a")
    def test_bad_hash_and_missing_id_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p,h,n=self.make(d)
            with self.assertRaisesRegex(ValueError,"source_identity"):project(p,["dev/a"],"wrong",n)
            with self.assertRaisesRegex(ValueError,"projection_failed"):project(p,["missing"],h,n)
    def test_duplicate_and_empty_ids_rejected(self):
        for ids in ([],["a","a"]):
            with self.assertRaisesRegex(ValueError,"invalid_development"):project("never_open",ids,"",0)
if __name__=="__main__":unittest.main()
