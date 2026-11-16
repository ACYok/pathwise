"""旧路径评估接口不再暴露。"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

def test_legacy_path_evaluation_routes_are_not_exposed():
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/path/node/{node_id}/complete" not in paths
    assert "/api/path/node/{node_id}/evaluate" not in paths
    assert "/api/path/branch/{branch_id}/evaluate" not in paths
