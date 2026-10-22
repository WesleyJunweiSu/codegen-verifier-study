"""The committed iid pool scoring release must pass its own gate on the real repository files."""
import hashlib
import json
import unittest

import iid_pool_score as scorer


def sha(path):
    return hashlib.sha256((scorer.ROOT / path).read_bytes()).hexdigest()


class CommittedReleaseTests(unittest.TestCase):
    def test_release_binds_every_required_source(self):
        release = scorer.verify_release(scorer.ROOT)  # raises on a missing or changed binding
        self.assertEqual(release["run_id"], scorer.RUN)
        self.assertLessEqual(scorer.REQUIRED_SOURCES, set(release["source_sha256"]))

    def test_run_config_and_card_match_the_pre_generation_plan(self):
        release = json.loads((scorer.ROOT / scorer.RELEASE).read_text(encoding="utf-8"))
        plan = json.loads((scorer.ROOT / "runs" / scorer.RUN / "plan.json").read_text(encoding="utf-8"))
        self.assertEqual(release["source_sha256"][scorer.CONFIG], plan["source_sha256"][scorer.CONFIG])
        self.assertEqual(release["source_sha256"][release["card"]], plan["card_sha256_at_prepare"])
        archive = release["refrozen"]["archive"]
        self.assertEqual(sha(archive), release["refrozen"]["archive_sha256"])
        self.assertEqual(release["refrozen"]["archive_sha256"], plan["scoring_release_sha256_at_prepare"])


if __name__ == "__main__":
    unittest.main()
