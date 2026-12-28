"""Run `python -I -B -S examples/notice_cutoff.py` from a main checkout.

Two real search engines, temporary SQLite files and invented delivery notices.
No embeddings or external services. SQLite does not promise a particular order
for the hybrid keyword scan. Compare the local observations, not a golden list.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from weflow.rag.engine import HybridRAGStore
from weflow.rag.rbac_hybrid_rag import WeFlowRBACHybridRAG


@dataclass(frozen=True)
class Observation:
    memos: int
    layout: str
    top_k: int
    in_batch: tuple[str, ...]
    standalone: tuple[str, ...]
    hybrid: tuple[str, ...]


class ObservedStore(HybridRAGStore):
    """Record the keyword batch the engine actually receives, in this example only."""

    def __init__(self, path: Path):
        self.batch: list[str] = []
        # An explicit empty embedding overrides any endpoint in the shell.
        super().__init__(path, embedder_fn=lambda texts: [[] for _ in texts])

    @contextmanager
    def _connect(self):
        with super()._connect() as db:
            factory = db.row_factory

            def observe(cursor, values):
                row = factory(cursor, values)
                if row.keys() == ["chunk_id", "score"]:
                    self.batch.append(row["chunk_id"])
                return row

            db.row_factory = observe
            yield db


def run_case(memos: int, layout: str, *limits: int) -> list[Observation]:
    names = [f"memo-{i}" for i in range(memos)]
    names.insert(0 if layout == "first" else len(names), "notice")
    if layout == "both ends":
        names.insert(0, "update")

    with TemporaryDirectory() as folder:
        root = Path(folder)
        standalone = WeFlowRBACHybridRAG(root / "standalone.db")
        hybrid = ObservedStore(root / "hybrid.db")
        for name in names:
            domain = "private_company" if name.startswith("memo-") else "public_client"
            record = dict(project_id="shipping", domain=domain, content=f"Wednesday: {name}")
            standalone.ingest(section=name, **record)
            hybrid.ingest_text(title=name, chunk_id=name, **record)

        observations = []
        for top_k in limits:
            opts = dict(caller_role="client", project_id="shipping", top_k=top_k)
            a = standalone.retrieve("Wednesday", **opts)
            hybrid.batch.clear()
            b = hybrid.retrieve("Wednesday", **opts)
            if b["vector_active"]:
                raise RuntimeError("This comparison requires keyword search alone.")
            observations.append(Observation(
                memos, layout, top_k, tuple(hybrid.batch),
                tuple(h["section"] for h in a["hits"]), tuple(h["section"] for h in b["hits"]),
            ))
        return observations


def compare() -> list[Observation]:
    return [
        *run_case(39, "last", 1),
        *run_case(40, "last", 1, 50),
        *run_case(40, "first", 1),
        *run_case(40, "both ends", 50),
    ]


if __name__ == "__main__":
    print(f"SQLite {sqlite3.sqlite_version} | client | keyword only | synthetic data")
    print("Memos  Public rows  top_k  Standalone       Public in batch  Hybrid")
    for row in compare():
        left = ", ".join(row.standalone) or "(none)"
        right = ", ".join(row.hybrid) or "(none)"
        public = sum(name in row.standalone for name in row.in_batch)
        batch = f"{public}/{len(row.in_batch)}"
        print(f"{row.memos:5}  {row.layout:11}  {row.top_k:5}  {left:15}  {batch:15}  {right}")
    print("Without ORDER BY, the 40 shared keyword matches can vary.")
