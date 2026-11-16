"""路径规划复用已保存的画像资源蓝图。"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models.student_profile import StudentProfile
from app.services.path_planner import _resolve_profile_resource_blueprint


def test_planning_prefers_the_saved_profile_resource_blueprint():
    profile = StudentProfile(
        user_id=9,
        learning_goal="build a project",
        resource_preference="prefer video",
        cognitive_style="visual",
        resource_blueprint_json='{"marker": "saved-blueprint"}',
    )

    blueprint = _resolve_profile_resource_blueprint(profile, explicit=None)

    assert blueprint == {"marker": "saved-blueprint"}


def test_explicit_resource_blueprint_overrides_the_saved_one():
    profile = StudentProfile(
        user_id=9,
        resource_blueprint_json='{"marker": "saved-blueprint"}',
    )

    blueprint = _resolve_profile_resource_blueprint(
        profile,
        explicit={"marker": "explicit-blueprint"},
    )

    assert blueprint == {"marker": "explicit-blueprint"}
