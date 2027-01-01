"""The example measures the local SQLite scan, without assuming its order."""
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from examples.notice_cutoff import ObservedStore, compare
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
            self.assertCountEqual(result.in_batch, expected)
            self.assertCountEqual(result.hybrid, expected)
            self.assertEqual(len(result.hybrid), len(set(result.hybrid)))
        # Both display limits must preserve the only eligible match.
        self.assertEqual([r.top_k for r in rows[1:3]], [1, 50])
        self.assertEqual(rows[1].hybrid, rows[2].hybrid)

    def test_other_projects_and_roles_do_not_consume_the_keyword_budget(self):
        with TemporaryDirectory() as directory:
            store = ObservedStore(Path(directory) / "mix.db")
            for i in range(42):
                for project, domain in (("other", "public_client"), ("shipping", "private_company")):
                    store.ingest_text(project_id=project, domain=domain, title="memo",
                                      content="Wednesday", chunk_id=f"{project}-{i:02d}")
            store.ingest_text(project_id="shipping", domain="public_client", title="notice",
                              content="Wednesday", chunk_id="notice")
            result = store.retrieve("Wednesday", project_id="shipping", caller_role="client")
            self.assertEqual(store.batch, ["notice"])
            self.assertEqual([hit["section"] for hit in result["hits"]], ["notice"])
            store.batch.clear()
            store.retrieve("Wednesday", caller_role="client")
            self.assertEqual(len(store.batch), 40)
            self.assertTrue(all(cid.startswith("other-") or cid == "notice" for cid in store.batch))
            store.batch.clear()
            store.retrieve("Wednesday", project_id="shipping", caller_role="sales")
            self.assertEqual(len(store.batch), 40)
            self.assertTrue(any(cid.startswith("shipping-") for cid in store.batch))
            self.assertFalse(any(cid.startswith("other-") for cid in store.batch))

    def test_rank_before_cap_and_break_ties_by_id(self):
        with TemporaryDirectory() as directory:
            store = ObservedStore(Path(directory) / "rank.db")
            for i in reversed(range(43)):
                store.ingest_text(project_id="shipping", domain="public_client", title="memo",
                                  content="Wednesday", chunk_id=f"memo-{i:02d}")
            store.ingest_text(project_id="shipping", domain="public_client", title="memo",
                              content="Wednesday " * 6, chunk_id="strong")
            store.retrieve("Wednesday", caller_role="client")
            self.assertEqual(store.batch, ["strong"] + [f"memo-{i:02d}" for i in range(39)])
