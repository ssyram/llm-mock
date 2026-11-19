"""Source-level fixture adaptation for the stale WAL-reader material test.

Production 1e1d8cdb4 contract: project store journal="delete" (Git-handoff self-contained
generations); the standalone service store keeps the default WAL. The c7 material test
assumed the *project* database always has a live WAL, which no longer holds. This module
replaces only that one test's fixture construction: it builds an independent real
standalone WAL store (writer connection alive and un-checkpointed, new logical state
committed through the production GraphService) and keeps every semantic assertion:
non-empty current WAL, readonly reads the latest logical state from that WAL, readonly
writes rejected, and the project workspace snapshot untouched.
"""

NAME = "test_readonly_store_rejects_writes_and_reads_current_wal"
FILE = "test_analysis_project_boundaries.py"
START = f"    def {NAME}(self):\n".encode()
NEXT = b"    def test_submitted_blob_check_preserves_database_bytes_graph_and_git(self):"
REQUIRED_PREMISE = (
    b'str(DATABASE) + "-wal"',
    b'store.load()[1], before["graph"]',
    b'OperationalError, "readonly"',
)
REPLACEMENT = '''    def test_readonly_store_rejects_writes_and_reads_current_wal(self):
        import sqlite3
        import tempfile
        from callgraph_service.service import GraphService
        from callgraph_service.store import SQLiteStore
        before = snapshot(self.root)
        with tempfile.TemporaryDirectory() as room:
            database = Path(room) / "service.db"
            writer = SQLiteStore(database)
            service = GraphService(writer)
            try:
                seed = {"nodes": [{"id": "main", "kind": "fn", "output": "proof/main.md",
                                   "source": {"file": "main.c"}}],
                        "edges": [], "policy": {"capacity": 2}}
                self.assertTrue(service.execute("initialize", seed, "wal-fixture-init")["ok"])
                grown = service.execute("add_node", {"id": "extra", "kind": "fn",
                    "output": "proof/extra.md", "source": {"file": "extra.c"}},
                    "wal-fixture-grow")
                self.assertTrue(grown["ok"], grown)
                self.assertGreater(Path(str(database) + "-wal").stat().st_size, 0)
                reader = SQLiteStore(database, readonly=True)
                try:
                    revision, graph = reader.load()
                    self.assertEqual(revision, 2)
                    self.assertIn("extra", graph["nodes"])
                    self.assertEqual(graph, service.snapshot())
                    with self.assertRaisesRegex(sqlite3.OperationalError, "readonly"):
                        reader.connection.execute("DELETE FROM graph_header")
                finally:
                    reader.connection.close()
            finally:
                writer.connection.close()
        self.assertEqual(snapshot(self.root), before)

'''.encode()
REASON = ("material fixture premise stale since production 1e1d8cdb4: project store is "
          "journal=delete for Git handoff, so the project database has no live WAL; this "
          "case now builds an independent real standalone WAL fixture (default "
          "SQLiteStore + production GraphService, writer alive and un-checkpointed, new "
          "logical state committed after init) and keeps all original semantics: "
          "non-empty current WAL, readonly reads the current WAL state, readonly writes "
          "rejected, project snapshot unchanged")
