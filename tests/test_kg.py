"""Unit tests for the NetworkX KnowledgeGraphStore (add/persist, query, conflicts).

Ported from the root-level scratch script test_kg.py.
"""

import os
import unittest
import tempfile

from kg_store import KnowledgeGraphStore


class TestKnowledgeGraphStore(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="kg_test_")
        self.test_file = os.path.join(self.temp_dir.name, "knowledge_graph.json")
        self.store = KnowledgeGraphStore(self.test_file)
        self.store.clear()

    def tearDown(self):
        if os.path.exists(self.test_file):
            os.remove(self.test_file)
        self.temp_dir.cleanup()

    def test_add_and_persistence(self):
        self.store.add_triplet("Employee", "REQUIRES", "MFA", {"reason": "secure logins"})
        self.store.add_triplet("Plaintext Password", "VIOLATES", "PCI-DSS Requirement 8")

        stats = self.store.get_stats()
        self.assertEqual(stats["num_nodes"], 4)
        self.assertEqual(stats["num_edges"], 2)

        # Load a fresh store from the same file to verify on-disk persistence.
        new_store = KnowledgeGraphStore(self.test_file)
        new_stats = new_store.get_stats()
        self.assertEqual(new_stats["num_nodes"], 4)
        self.assertEqual(new_stats["num_edges"], 2)

    def test_query_neighborhood(self):
        self.store.add_triplet("Employee", "REQUIRES", "MFA")
        self.store.add_triplet("MFA", "REQUIRES", "Duo Security")
        self.store.add_triplet("Admin", "REQUIRES", "MFA")

        neighborhood = self.store.query_neighborhood("MFA", depth=1)
        connections = [(u, rel, v) for u, rel, v in neighborhood]
        self.assertEqual(len(connections), 3)

    def test_direct_conflicts(self):
        self.store.add_triplet("Overtime Work", "REQUIRES", "Pre-approval")
        self.store.add_triplet("Overtime Work", "PROHIBITS", "Pre-approval")

        violations = self.store.find_violations()
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["type"], "Direct Conflict")
        self.assertEqual(violations[0]["source"], "Overtime Work")
        self.assertEqual(violations[0]["target"], "Pre-Approval")  # normalized to title case

    def test_indirect_conflicts(self):
        # Source prohibits Target directly, yet a positive path reaches it:
        # Source -> positive -> Intermediate -> positive -> Target
        self.store.add_triplet("Developer Account", "REQUIRES", "Production DB Access")
        self.store.add_triplet("Production DB Access", "REQUIRES", "Direct Connection")
        self.store.add_triplet("Developer Account", "PROHIBITS", "Direct Connection")

        violations = self.store.find_violations()
        indirects = [v for v in violations if v["type"] == "Indirect Conflict"]
        self.assertEqual(len(indirects), 1)
        self.assertIn("Developer Account", indirects[0]["path"])
        self.assertIn("Production Db Access", indirects[0]["path"])
        self.assertIn("Direct Connection", indirects[0]["path"])


if __name__ == "__main__":
    unittest.main()
