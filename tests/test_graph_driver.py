import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core import graph


class FailingDriver:
    closed = False

    def verify_connectivity(self):
        raise RuntimeError("neo4j down")

    def close(self):
        self.closed = True


def test_get_driver_caches_recent_connection_failure(monkeypatch):
    graph._driver = None
    if hasattr(graph, "_driver_failure_until"):
        graph._driver_failure_until = 0.0
    if hasattr(graph, "_driver_failure_message"):
        graph._driver_failure_message = None

    created = []

    def fake_driver(*args, **kwargs):
        created.append((args, kwargs))
        return FailingDriver()

    monkeypatch.setattr(graph.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(graph.GraphDatabase, "driver", fake_driver)

    with pytest.raises(RuntimeError, match="neo4j down"):
        graph.get_driver()
    with pytest.raises(RuntimeError, match="Neo4j recently failed"):
        graph.get_driver()

    assert len(created) == 1

    graph._driver = None
    graph._driver_failure_until = 0.0
    graph._driver_failure_message = None