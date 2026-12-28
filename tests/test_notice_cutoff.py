"""The example measures the local SQLite scan, without assuming its order."""
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from examples.notice_cutoff import compare
from weflow.rag.rbac_hybrid_rag import WeFlowRBACHybridRAG


class NoticeCutoffTest(unittest.TestCase):
    def test_standalone_connections_close_after_each_transaction(self):
        opened = []
        connect = sqlite3.connect

        def record(*args, **kwargs):
            opened.append(connect(*args, **kwargs))
            return opened[-1]

        with TemporaryDirectory() as directory, patch("sqlite3.connect", side_effect=record):
            store = WeFlowRBACHybridRAG(Path(directory) / "sample.db")
            store.ingest(project_id="shipping", domain="public_client", section="notice", content="Wednesday")
            self.assertEqual(store.retrieve("Wednesday")["hits"][0]["section"], "notice")
            self.assertTrue(opened)
            for conn in opened:
                with self.assertRaises(sqlite3.ProgrammingError):
                    conn.execute("SELECT 1")

    def test_same_word_two_searches_without_a_model(self):
        with patch.dict("os.environ", {"WEFLOW_EMBEDDING_URL": "https://example.invalid"}), \
             patch("urllib.request.urlopen", side_effect=AssertionError("unexpected network")):
            rows = compare()
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0].hybrid, ("notice",))
        for result in rows:
            expected = {"notice", "update"} if result.layout == "both ends" else {"notice"}
            self.assertEqual(set(result.standalone), expected)
            self.assertEqual(set(result.hybrid), set(result.in_batch) & expected)
            self.assertEqual(len(result.in_batch), 40)
            self.assertEqual(len(result.hybrid), len(set(result.hybrid)))
        # Changing top_k alone cannot put a missing document back into a fixed batch.
        self.assertEqual([r.top_k for r in rows[1:3]], [1, 50])
        if rows[1].in_batch == rows[2].in_batch:
            self.assertEqual(rows[1].hybrid, rows[2].hybrid)
