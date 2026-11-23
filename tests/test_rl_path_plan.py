import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


class RLPathPlanTests(unittest.TestCase):
    def test_plan_path_request_requires_explicit_course_id(self):
        from app.schemas.path_planner import PlanPathRequest
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            PlanPathRequest()

        self.assertEqual(PlanPathRequest(course_id=4).course_id, 4)
        self.assertIsNone(PlanPathRequest(course_id=4).goal_id)

    def test_cycle_breaker_removes_weakest_prerequisite_edge(self):
        from app.services.knowledge_graph import _detect_and_break_cycles

        nodes = [
            {"node_id": "a"},
            {"node_id": "b"},
            {"node_id": "c"},
        ]
        edges = [
            {"source": "a", "target": "b", "relation": "prerequisite_of", "weight": 0.9},
            {"source": "b", "target": "c", "relation": "prerequisite_of", "weight": 0.2},
            {"source": "c", "target": "a", "relation": "prerequisite_of", "weight": 0.7},
            {"source": "a", "target": "c", "relation": "related_to", "weight": 0.1},
        ]

        acyclic_edges, warnings = _detect_and_break_cycles(nodes, edges)

        self.assertNotIn(
            {"source": "b", "target": "c", "relation": "prerequisite_of", "weight": 0.2},
            acyclic_edges,
        )
        self.assertIn(
            {"source": "a", "target": "c", "relation": "related_to", "weight": 0.1},
            acyclic_edges,
        )
        self.assertTrue(warnings)

    def test_merge_inferred_prerequisites_filters_invalid_and_duplicate_edges(self):
        from app.services.knowledge_graph import _merge_inferred_prerequisite_edges

        nodes = [
            {"node_id": "a"},
            {"node_id": "b"},
            {"node_id": "c"},
        ]
        existing_edges = [
            {"source": "a", "target": "b", "relation": "prerequisite_of", "weight": 1.0},
        ]
        inferred_edges = [
            {"source": "a", "target": "b", "description": "duplicate", "weight": 0.8},
            {"source": "b", "target": "c", "relation": "related_to", "description": "B before C", "weight": 0.7},
            {"source": "c", "target": "missing", "description": "invalid", "weight": 0.9},
            {"source": "c", "target": "c", "description": "self", "weight": 0.9},
        ]

        merged = _merge_inferred_prerequisite_edges(nodes, existing_edges, inferred_edges)

        self.assertEqual(len(merged), 2)
        self.assertIn(existing_edges[0], merged)
        self.assertIn(
            {
                "source": "b",
                "target": "c",
                "relation": "prerequisite_of",
                "description": "B before C",
                "weight": 0.7,
            },
            merged,
        )

    def test_mastery_update_from_eval_creates_scores_and_bkt_value(self):
        from app.services.mastery import get_course_mastery, update_mastery_from_eval

        session = self._sqlite_session()
        self.addCleanup(session.close)
        eval_data = {
            "passed": True,
            "score": 85,
            "dimension_scores": {
                "concept_understanding": 90,
                "detail_recall": 80,
                "application": 70,
            },
        }

        mastery = update_mastery_from_eval(
            session,
            user_id=7,
            course_id=3,
            knowledge_node_id="linear-regression",
            eval_data=eval_data,
        )
        session.commit()

        self.assertAlmostEqual(mastery.mastery_score, 0.85)
        self.assertEqual(mastery.status, "mastered")
        self.assertAlmostEqual(mastery.concept_score, 0.9)
        self.assertAlmostEqual(mastery.detail_score, 0.8)
        self.assertAlmostEqual(mastery.application_score, 0.7)
        self.assertEqual(mastery.attempts, 1)
        self.assertGreaterEqual(mastery.bkt_p_known, 0.0)
        self.assertLessEqual(mastery.bkt_p_known, 1.0)
        self.assertEqual(
            get_course_mastery(session, 7, 3)["linear-regression"]["status"],
            "mastered",
        )

    def test_mastery_score_seventy_with_passing_dimensions_is_mastered(self):
        from app.services.mastery import update_mastery_from_eval

        session = self._sqlite_session()
        self.addCleanup(session.close)

        mastery = update_mastery_from_eval(
            session,
            user_id=8,
            course_id=3,
            knowledge_node_id="gradient-descent",
            eval_data={
                "passed": True,
                "score": 72,
                "dimension_scores": {
                    "concept_understanding": 70,
                    "detail_recall": 68,
                    "application": 65,
                },
            },
        )

        self.assertEqual(mastery.status, "mastered")

    def test_mastery_schema_upgrade_adds_new_columns_to_legacy_table(self):
        from app.models.mastery import ensure_mastery_schema
        from sqlalchemy import create_engine, inspect, text

        engine = create_engine("sqlite:///:memory:")
        with engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE student_knowledge_mastery (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    course_id INTEGER NOT NULL,
                    knowledge_node_id VARCHAR(200) NOT NULL,
                    mastery_level VARCHAR(20) NOT NULL,
                    score FLOAT,
                    source VARCHAR(30) NOT NULL,
                    evidence TEXT,
                    updated_at DATETIME NOT NULL
                )
            """))
            conn.execute(text("""
                INSERT INTO student_knowledge_mastery
                (user_id, course_id, knowledge_node_id, mastery_level, score, source, updated_at)
                VALUES (3, 4, 'machine-learning', 'mastered', 0.82, 'legacy', CURRENT_TIMESTAMP)
            """))

        ensure_mastery_schema(engine)

        columns = {column["name"] for column in inspect(engine).get_columns("student_knowledge_mastery")}
        self.assertIn("mastery_score", columns)
        self.assertIn("status", columns)
        self.assertIn("bkt_p_known", columns)
        with engine.connect() as conn:
            row = conn.execute(text("""
                SELECT mastery_score, status, bkt_p_known
                FROM student_knowledge_mastery
                WHERE knowledge_node_id = 'machine-learning'
            """)).mappings().one()

        self.assertAlmostEqual(row["mastery_score"], 0.82)
        self.assertEqual(row["status"], "mastered")
        self.assertAlmostEqual(row["bkt_p_known"], 0.3)


    def test_mastery_update_inserts_into_legacy_table_with_required_columns(self):
        from app.models.mastery import ensure_mastery_schema
        from app.services.mastery import update_mastery_from_eval
        from sqlalchemy import create_engine, text
        from sqlalchemy.orm import sessionmaker

        engine = create_engine("sqlite:///:memory:")
        with engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE student_knowledge_mastery (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    course_id INTEGER NOT NULL,
                    knowledge_node_id VARCHAR(200) NOT NULL,
                    mastery_level VARCHAR(20) NOT NULL,
                    score FLOAT,
                    source VARCHAR(30) NOT NULL,
                    evidence TEXT,
                    updated_at DATETIME NOT NULL,
                    UNIQUE (user_id, knowledge_node_id)
                )
            """))
        ensure_mastery_schema(engine)
        session = sessionmaker(bind=engine)()
        self.addCleanup(session.close)

        mastery = update_mastery_from_eval(
            session,
            user_id=9,
            course_id=4,
            knowledge_node_id="overparameterized-linear-regression",
            eval_data={"passed": False, "score": 35, "dimension_scores": {}},
        )
        session.commit()

        self.assertEqual(mastery.status, "learning")
        with engine.connect() as conn:
            row = conn.execute(text("""
                SELECT mastery_level, source, score
                FROM student_knowledge_mastery
                WHERE knowledge_node_id = 'overparameterized-linear-regression'
            """)).mappings().one()
        self.assertEqual(row["mastery_level"], "learning")
        self.assertEqual(row["source"], "assessment")
        self.assertAlmostEqual(row["score"], 0.35)

    def test_learning_path_env_masks_locked_and_mastered_actions(self):
        from app.services.rl.env import LearningPathEnv

        graph_data = {
            "nodes": [
                {"id": "a", "name": "A"},
                {"id": "b", "name": "B"},
                {"id": "c", "name": "C"},
            ],
            "edges": [
                {"source": "a", "target": "b", "relation": "prerequisite_of", "weight": 1.0},
                {"source": "b", "target": "c", "relation": "prerequisite_of", "weight": 1.0},
            ],
        }
        env = LearningPathEnv(graph_data, ordered_node_ids=["a", "b", "c"])
        state = env.reset(initial_mastery=[0.9, 0.1, 0.1], profile_features=[0.0] * 8)

        self.assertEqual(state.shape, (17,))
        self.assertEqual(env.action_mask().tolist(), [False, True, False])

    def test_rl_planner_respects_prerequisites_and_skips_mastered_nodes(self):
        from app.services.rl.policy import RLPlanner

        graph_data = {
            "nodes": [{"id": "a"}, {"id": "b"}, {"id": "c"}],
            "edges": [
                {"source": "a", "target": "b", "relation": "prerequisite_of"},
                {"source": "b", "target": "c", "relation": "prerequisite_of"},
            ],
        }
        planner = RLPlanner(course_id=1)
        sequence = planner.recommend_sequence(
            graph_data,
            mastery={"a": {"mastery_score": 0.9}},
            profile={},
            top_k=3,
        )

        self.assertEqual(sequence, ["b", "c"])

    def test_rl_storage_defaults_to_backend_storage_directory(self):
        from app.services.rl.policy import default_rl_storage_dir

        storage_dir = default_rl_storage_dir()

        self.assertEqual(storage_dir.name, "rl")
        self.assertEqual(storage_dir.parent.name, "storage")
        self.assertEqual(storage_dir.parent.parent.name, "backend")

    def test_path_planner_falls_back_to_llm_when_rl_weights_missing(self):
        import json
        from unittest.mock import AsyncMock, patch

        from app.agents.base import AgentInput
        from app.agents.path_planner import PathPlannerAgent

        graph_data = {
            "nodes": [{"id": "a", "name": "A", "category": "concept"}],
            "edges": [],
        }
        llm_payload = {
            "nodes": [
                {
                    "knowledge_node_id": "a",
                    "order_index": 0,
                    "reason": "fallback",
                    "suggested_duration_minutes": 30,
                }
            ],
            "summary": "LLM fallback path",
        }

        with (
            patch("app.agents.path_planner.RLPlanner") as planner_cls,
            patch("app.agents.path_planner.chat", new=AsyncMock(return_value=json.dumps(llm_payload))),
        ):
            planner_cls.return_value.available = False
            output = self._run_async(PathPlannerAgent().run(AgentInput(
                task_data={
                    "profile": {"learning_goal": "test"},
                    "graph_data": graph_data,
                    "course_name": "测试课程",
                    "course_id": 4,
                },
                context={"course_id": 4},
            )))

        self.assertEqual(output.status.value, "done")
        self.assertEqual(output.data["nodes"][0]["knowledge_node_id"], "a")
        self.assertEqual(output.data["summary"], "LLM fallback path")

    def test_personalized_plan_marks_depth_strategy_and_resource_plan(self):
        from app.services.path_personalization import build_personalized_node_plan

        graph_data = {
            "nodes": [
                {"id": "foundation", "name": "基础概念", "category": "concept"},
                {"id": "optimization", "name": "优化理论", "category": "theory"},
                {"id": "project", "name": "工程案例", "category": "tool"},
            ],
            "edges": [
                {"source": "foundation", "target": "optimization", "relation": "prerequisite_of"},
                {"source": "optimization", "target": "project", "relation": "prerequisite_of"},
            ],
        }
        planned_nodes = [
            {"knowledge_node_id": "foundation", "order_index": 0, "suggested_duration_minutes": 30},
            {"knowledge_node_id": "optimization", "order_index": 1, "suggested_duration_minutes": 30},
            {"knowledge_node_id": "project", "order_index": 2, "suggested_duration_minutes": 30},
        ]
        profile = {
            "learning_goal": "完成一个工程项目并提升代码实践能力",
            "resource_preference": "代码实践、实操案例",
            "weak_points": "理论推导比较薄弱",
            "learning_pace": "每周 10 小时，节奏较快",
        }
        mastery = {
            "foundation": {"mastery_score": 0.93, "status": "mastered"},
            "optimization": {"mastery_score": 0.35, "status": "weak"},
        }

        result = build_personalized_node_plan(planned_nodes, graph_data, profile, mastery)

        self.assertEqual([node["knowledge_node_id"] for node in result], ["foundation", "optimization", "project"])
        self.assertEqual(result[0]["personalization_strategy"], "quick_review")
        self.assertTrue(result[0]["skip_recommended"])
        self.assertEqual(result[1]["personalization_strategy"], "reinforce")
        self.assertIn("doc", result[1]["resource_plan"])
        self.assertIn("quiz", result[1]["resource_plan"])
        self.assertIn(result[2]["personalization_strategy"], {"deep", "practice_heavy"})
        self.assertIn("code", result[2]["resource_plan"])
        self.assertGreater(result[2]["priority_score"], result[0]["priority_score"])

    def test_personalized_plan_builds_learning_task_profile(self):
        from app.services.path_personalization import build_personalized_node_plan

        graph_data = {
            "nodes": [
                {"id": "foundation", "name": "基础概念", "category": "concept"},
                {"id": "project", "name": "工程案例", "category": "tool"},
            ],
            "edges": [
                {"source": "foundation", "target": "project", "relation": "prerequisite_of"},
            ],
        }
        planned_nodes = [
            {"knowledge_node_id": "foundation", "order_index": 0, "suggested_duration_minutes": 30},
            {"knowledge_node_id": "project", "order_index": 1, "suggested_duration_minutes": 40},
        ]
        profile = {
            "learning_goal": "完成一个工程项目",
            "resource_preference": "代码实践、视频讲解",
            "learning_pace": "节奏较快",
        }
        mastery = {
            "foundation": {"mastery_score": 0.92, "status": "mastered"},
        }

        result = build_personalized_node_plan(planned_nodes, graph_data, profile, mastery)

        review_task = result[0]["task_profile"]
        project_task = result[1]["task_profile"]
        self.assertEqual(review_task["task_type"], "diagnostic_review")
        self.assertFalse(review_task["required"])
        self.assertIn("诊断", review_task["skip_condition"])
        self.assertEqual(project_task["task_type"], "project_practice")
        self.assertTrue(project_task["required"])
        self.assertEqual(project_task["learning_depth"], "deep")
        self.assertIn("code", project_task["resource_plan"])
        self.assertEqual(project_task["completion_gate"]["min_score"], 70)
        self.assertTrue(project_task["failure_policy"]["creates_branch"])

    def test_goal_contract_keeps_only_goal_nodes_and_prerequisites_required(self):
        from app.services.path_planner import apply_goal_contract_to_plan, build_goal_contract

        graph_data = {
            "nodes": [
                {"id": "foundation", "name": "foundation concept", "category": "concept"},
                {"id": "project", "name": "project practice", "category": "case"},
                {"id": "exam", "name": "exam tips", "category": "concept"},
            ],
            "edges": [
                {"source": "foundation", "target": "project", "relation": "prerequisite_of"},
                {"source": "exam", "target": "project", "relation": "related_to"},
            ],
        }
        planned_nodes = [
            {"knowledge_node_id": "foundation", "order_index": 0},
            {"knowledge_node_id": "project", "order_index": 1},
            {"knowledge_node_id": "exam", "order_index": 2},
        ]

        contract = build_goal_contract(graph_data, "complete project practice")
        contracted = apply_goal_contract_to_plan(planned_nodes, contract)

        self.assertEqual(contract["target_node_ids"], ["project"])
        self.assertEqual(contract["required_node_ids"], ["foundation", "project"])
        self.assertEqual([node["knowledge_node_id"] for node in contracted["required_nodes"]], ["foundation", "project"])
        self.assertEqual([node["knowledge_node_id"] for node in contracted["optional_nodes"]], ["exam"])

    def test_goal_coverage_marks_threshold_met_without_full_completion(self):
        import json

        from app.models.learning_path import LearningPath, LearningPathNode
        from app.services.path_planner import _goal_coverage_for_nodes

        path = LearningPath(
            user_id=3,
            course_id=4,
            knowledge_base_id=1,
            status="active",
            goal_contract_json=json.dumps({
                "target_node_ids": ["project"],
                "required_node_ids": ["foundation", "project", "review"],
                "optional_node_ids": ["exam"],
                "completion_threshold": 0.66,
            }),
        )
        nodes = [
            LearningPathNode(path_id=1, knowledge_node_id="foundation", order_index=0, status="passed"),
            LearningPathNode(path_id=1, knowledge_node_id="project", order_index=1, status="passed"),
            LearningPathNode(path_id=1, knowledge_node_id="review", order_index=2, status="active"),
        ]

        coverage = _goal_coverage_for_nodes(path, nodes)

        self.assertEqual(coverage["coverage_percent"], 67)
        self.assertEqual(coverage["threshold_percent"], 66)
        self.assertTrue(coverage["threshold_met"])
        self.assertFalse(coverage["fully_completed"])
        self.assertEqual(coverage["remaining_required_count"], 1)
        self.assertFalse(coverage["goal_achieved"])
        self.assertEqual(coverage["completion_decision"], "pending")

    def test_goal_coverage_does_not_treat_legacy_path_nodes_as_goal_required(self):
        from app.models.learning_path import LearningPath, LearningPathNode
        from app.services.path_planner import _goal_coverage_for_nodes

        path = LearningPath(
            user_id=3,
            course_id=4,
            knowledge_base_id=1,
            status="active",
        )
        nodes = [
            LearningPathNode(knowledge_node_id="foundation", status="passed"),
            LearningPathNode(knowledge_node_id="project", status="active"),
        ]

        coverage = _goal_coverage_for_nodes(path, nodes)

        self.assertEqual(coverage["required_total_count"], 0)
        self.assertEqual(coverage["required_completed_count"], 0)
        self.assertEqual(coverage["coverage_percent"], 0)
        self.assertFalse(coverage["threshold_met"])
        self.assertFalse(coverage["fully_completed"])
        self.assertFalse(coverage["goal_achieved"])

    def test_goal_path_completion_does_not_promote_optional_candidates(self):
        import json
        from unittest.mock import patch

        from app.models.learning_path import LearningPath, LearningPathNode, StudentCourseProgress
        from app.services.path_planner import evaluate_node

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        path = LearningPath(
            user_id=3,
            course_id=4,
            knowledge_base_id=1,
            status="active",
            goal_contract_json=json.dumps({
                "target_node_ids": ["project"],
                "required_node_ids": ["foundation", "project"],
                "optional_node_ids": ["exam"],
                "completion_threshold": 0.8,
            }),
            candidate_nodes_json=json.dumps([
                {"knowledge_node_id": "exam", "name": "exam tips"},
            ]),
        )
        session.add(path)
        session.flush()
        session.add_all([
            LearningPathNode(path_id=path.id, knowledge_node_id="foundation", order_index=0, status="passed"),
            LearningPathNode(path_id=path.id, knowledge_node_id="project", order_index=1, status="active"),
            StudentCourseProgress(
                user_id=3,
                course_id=4,
                current_node_id=None,
                completed_nodes_count=1,
                total_nodes_count=2,
                status="in_progress",
            ),
        ])
        session.commit()

        graph_data = {
            "nodes": [
                {"id": "foundation", "name": "foundation concept", "category": "concept"},
                {"id": "project", "name": "project practice", "category": "case"},
                {"id": "exam", "name": "exam tips", "category": "concept"},
            ],
            "edges": [
                {"source": "foundation", "target": "project", "relation": "prerequisite_of"},
            ],
        }

        active = session.query(LearningPathNode).filter_by(knowledge_node_id="project").one()
        with patch("app.services.path_planner.get_graph_data", return_value=graph_data):
            response = evaluate_node(session, user_id=3, node_id=active.id, result="passed")

        refreshed_nodes = session.query(LearningPathNode).filter_by(path_id=path.id).order_by(LearningPathNode.order_index).all()
        progress = session.query(StudentCourseProgress).filter_by(user_id=3, course_id=4).one()

        self.assertEqual(path.status, "completed")
        self.assertEqual(response["goal_coverage"]["coverage_percent"], 100)
        self.assertEqual([node.knowledge_node_id for node in refreshed_nodes], ["foundation", "project"])
        self.assertEqual(progress.completed_nodes_count, 2)
        self.assertEqual(progress.total_nodes_count, 2)
        self.assertEqual(progress.status, "completed")

    def test_finish_at_threshold_marks_goal_complete_without_full_completion(self):
        import json

        from app.models.learning_path import LearningPath, LearningPathNode, StudentCourseProgress
        from app.services.path_planner import set_goal_completion_decision

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        path = LearningPath(
            user_id=3,
            course_id=4,
            knowledge_base_id=1,
            status="active",
            goal_completion_decision="pending",
            goal_contract_json=json.dumps({
                "target_node_ids": ["project"],
                "required_node_ids": ["foundation", "project", "review"],
                "optional_node_ids": [],
                "completion_threshold": 0.66,
            }),
        )
        session.add(path)
        session.flush()
        session.add_all([
            LearningPathNode(path_id=path.id, knowledge_node_id="foundation", order_index=0, status="passed"),
            LearningPathNode(path_id=path.id, knowledge_node_id="project", order_index=1, status="passed"),
            LearningPathNode(path_id=path.id, knowledge_node_id="review", order_index=2, status="active"),
            StudentCourseProgress(
                user_id=3,
                course_id=4,
                current_node_id=None,
                completed_nodes_count=2,
                total_nodes_count=3,
                status="in_progress",
            ),
        ])
        session.commit()

        response = set_goal_completion_decision(
            session,
            user_id=3,
            path_id=path.id,
            decision="finish_at_threshold",
        )
        progress = session.query(StudentCourseProgress).filter_by(user_id=3, course_id=4).one()

        self.assertEqual(response["goal_completion_decision"], "finish_at_threshold")
        self.assertTrue(response["goal_coverage"]["threshold_met"])
        self.assertFalse(response["goal_coverage"]["fully_completed"])
        self.assertTrue(response["goal_coverage"]["goal_achieved"])
        self.assertEqual(response["status"], "completed")
        self.assertEqual(progress.status, "completed")
        self.assertIsNone(progress.current_node_id)

    def test_passing_node_at_threshold_keeps_path_active_until_student_decides(self):
        import json
        from unittest.mock import patch

        from app.models.learning_path import LearningPath, LearningPathNode, StudentCourseProgress
        from app.services.path_planner import evaluate_node

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        path = LearningPath(
            user_id=3,
            course_id=4,
            knowledge_base_id=1,
            status="active",
            goal_completion_decision="pending",
            goal_contract_json=json.dumps({
                "target_node_ids": ["project"],
                "required_node_ids": ["foundation", "project", "review"],
                "completion_threshold": 0.66,
            }),
        )
        session.add(path)
        session.flush()
        session.add_all([
            LearningPathNode(path_id=path.id, knowledge_node_id="foundation", order_index=0, status="passed"),
            LearningPathNode(path_id=path.id, knowledge_node_id="project", order_index=1, status="active"),
            LearningPathNode(path_id=path.id, knowledge_node_id="review", order_index=2, status="locked"),
            StudentCourseProgress(
                user_id=3,
                course_id=4,
                current_node_id=None,
                completed_nodes_count=1,
                total_nodes_count=3,
                status="in_progress",
            ),
        ])
        session.commit()

        active = session.query(LearningPathNode).filter_by(knowledge_node_id="project").one()
        graph_data = {"nodes": [{"id": "foundation"}, {"id": "project"}, {"id": "review"}], "edges": []}
        with patch("app.services.path_planner.get_graph_data", return_value=graph_data):
            response = evaluate_node(session, user_id=3, node_id=active.id, result="passed")

        self.assertEqual(response["status"], "active")
        self.assertTrue(response["goal_coverage"]["threshold_met"])
        self.assertFalse(response["goal_coverage"]["fully_completed"])
        self.assertFalse(response["goal_coverage"]["goal_achieved"])
        self.assertEqual(response["goal_completion_decision"], "pending")

    def test_path_response_exposes_personalized_node_fields(self):
        from app.models.learning_path import LearningPath, LearningPathNode
        from app.services.path_planner import _build_path_response

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        path = LearningPath(user_id=3, course_id=4, knowledge_base_id=1, status="active", path_version=1)
        session.add(path)
        session.flush()
        session.add(LearningPathNode(
            path_id=path.id,
            knowledge_node_id="project",
            order_index=0,
            status="active",
            suggested_duration_minutes=45,
            personalization_strategy="practice_heavy",
            resource_plan_json='["doc", "code", "quiz"]',
            personalization_reason="目标偏工程实践，优先安排代码案例",
            success_criteria="代码练习通过且测验达到 80 分",
            remediation_strategy="失败后回到前置理论并推送图解文档",
            priority_score=92,
            task_profile_json=(
                '{"task_type":"project_practice","task_title":"项目实践：工程案例",'
                '"required":true,"learning_depth":"deep","resource_plan":["doc","code","quiz"],'
                '"completion_gate":{"type":"practice_and_quiz","min_score":80},'
                '"failure_policy":{"creates_branch":true,"next_action":"回到前置理论"}}'
            ),
        ))
        session.commit()

        response = _build_path_response(session, path, session.query(LearningPathNode).all(), "")
        node = response["nodes"][0]

        self.assertEqual(node["personalization_strategy"], "practice_heavy")
        self.assertEqual(node["resource_plan"], ["doc", "code", "quiz"])
        self.assertEqual(node["priority_score"], 92)
        self.assertIn("工程实践", node["personalization_reason"])
        self.assertIn("80", node["success_criteria"])
        self.assertEqual(node["task_profile"]["task_type"], "project_practice")
        self.assertEqual(node["task_profile"]["completion_gate"]["min_score"], 80)

    def test_rl_adjustment_reorders_remaining_nodes_and_logs_change(self):
        import json
        from unittest.mock import patch

        from app.models.learning_path import LearningPath, LearningPathNode, PathAdjustmentLog
        from app.services.path_planner import adjust_path_after_evaluation

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        path = LearningPath(
            user_id=9,
            course_id=4,
            knowledge_base_id=1,
            status="active",
            path_version=1,
            candidate_nodes_json=json.dumps([], ensure_ascii=False),
        )
        session.add(path)
        session.flush()
        completed = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="a",
            order_index=0,
            status="passed",
            suggested_duration_minutes=30,
        )
        active = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="b",
            order_index=1,
            status="active",
            suggested_duration_minutes=30,
        )
        stale_locked = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="old",
            order_index=2,
            status="locked",
            suggested_duration_minutes=30,
        )
        session.add_all([completed, active, stale_locked])
        session.commit()

        graph_data = {
            "nodes": [
                {"id": "a", "name": "A", "category": "concept"},
                {"id": "b", "name": "B", "category": "concept"},
                {"id": "c", "name": "C", "category": "theory"},
                {"id": "d", "name": "D", "category": "concept"},
            ],
            "edges": [],
        }

        with (
            patch("app.services.path_planner.get_graph_data", return_value=graph_data),
            patch("app.services.knowledge_graph.get_graph_data", return_value=graph_data),
            patch("app.services.rl.policy.RLPlanner") as planner_cls,
        ):
            planner_cls.return_value.available = True
            planner_cls.return_value.recommend_sequence.return_value = ["a", "b", "c", "d"]
            result = adjust_path_after_evaluation(
                session,
                user_id=9,
                path_id=path.id,
                node_id=completed.id,
                eval_result={"node_name": "A", "score": 88, "dimension_scores": {}},
            )

        self.assertIsNotNone(result)
        self.assertTrue(result["adjusted"])
        self.assertEqual(result["path_version"], 2)

        refreshed_nodes = session.query(LearningPathNode).filter_by(path_id=path.id).order_by(LearningPathNode.order_index).all()
        self.assertEqual([node.knowledge_node_id for node in refreshed_nodes], ["a", "b", "c", "d"])
        self.assertEqual(refreshed_nodes[2].node_source, "adjusted")
        self.assertEqual(path.path_version, 2)

        log = session.query(PathAdjustmentLog).filter_by(path_id=path.id).one()
        self.assertEqual(log.trigger_event, "rl_node_passed")
        self.assertEqual(log.path_version, 2)

    def test_adjustment_candidate_pool_stores_lightweight_snapshots(self):
        import json

        from app.models.learning_path import LearningPath, LearningPathNode
        from app.services.path_planner import apply_path_adjustments

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        path = LearningPath(
            user_id=9,
            course_id=4,
            knowledge_base_id=1,
            status="active",
            path_version=1,
            candidate_nodes_json=json.dumps([], ensure_ascii=False),
        )
        session.add(path)
        session.flush()
        session.add(LearningPathNode(
            path_id=path.id,
            knowledge_node_id="completed",
            order_index=0,
            status="passed",
            suggested_duration_minutes=30,
        ))
        session.commit()

        heavy_task_profile = {
            "task_type": "diagnostic_review",
            "action_steps": ["read and annotate the explanation"] * 40,
            "completion_gate": {"type": "quiz", "evidence": "explain the answer"},
        }
        remaining_nodes = [
            {
                "knowledge_node_id": f"node-{index}",
                "name": f"Node {index}",
                "category": "theory",
                "suggested_duration_minutes": 45,
                "depth": "standard",
                "reason": "RL policy recalculated this node from mastery and prerequisite state.",
                "personalization_strategy": "diagnostic_review",
                "resource_plan": ["doc", "quiz", "video"] * 20,
                "task_profile": heavy_task_profile,
                "personalization_reason": "Use diagnostic review before advancing. " * 50,
                "success_criteria": "Score at least 80 and explain the concept. " * 50,
                "remediation_strategy": "Return to prerequisite resources after a failed check. " * 50,
                "priority_score": 80,
            }
            for index in range(12)
        ]

        graph_data = {
            "nodes": [
                {"id": "completed", "name": "Completed", "category": "concept"},
                *[
                    {"id": f"node-{index}", "name": f"Node {index}", "category": "theory"}
                    for index in range(12)
                ],
            ],
            "edges": [],
        }

        with self._patch_graph_data(graph_data):
            apply_path_adjustments(session, path, [], remaining_nodes, new_version=2)
            session.commit()

        stored_candidates = json.loads(path.candidate_nodes_json)
        self.assertEqual(len(stored_candidates), 8)
        self.assertNotIn("resource_plan", stored_candidates[0])
        self.assertNotIn("task_profile", stored_candidates[0])
        self.assertNotIn("personalization_reason", stored_candidates[0])
        self.assertNotIn("success_criteria", stored_candidates[0])
        self.assertNotIn("remediation_strategy", stored_candidates[0])
        self.assertLess(len(path.candidate_nodes_json), 8000)


    def test_planned_nodes_filter_removes_nodes_missing_from_current_graph(self):
        from app.services.path_planner import _filter_planned_nodes_to_graph

        graph_data = {
            "nodes": [
                {"id": "overparameterized-linear-regression", "name": "过参数线性回归"},
                {"id": "training-set", "name": "训练集"},
                {"id": "loss-function", "name": "损失函数"},
            ],
            "edges": [],
        }
        planned_nodes = [
            {"knowledge_node_id": "overparameterized-linear-regression", "order_index": 0},
            {"knowledge_node_id": "linear-programming", "order_index": 1},
            {"knowledge_node_id": "training-set", "order_index": 2},
            {"knowledge_node_id": "mean-squared-error-loss", "order_index": 3},
            {"knowledge_node_id": "loss-function", "order_index": 4},
        ]

        filtered = _filter_planned_nodes_to_graph(planned_nodes, graph_data)

        self.assertEqual(
            [node["knowledge_node_id"] for node in filtered],
            ["overparameterized-linear-regression", "training-set", "loss-function"],
        )
        self.assertEqual([node["order_index"] for node in filtered], [0, 1, 2])

    def test_promote_candidate_skips_nodes_missing_from_current_graph(self):
        import json
        from unittest.mock import patch

        from app.models.learning_path import LearningPath
        from app.services.path_planner import promote_candidate_to_node

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        path = LearningPath(
            user_id=3,
            course_id=4,
            knowledge_base_id=1,
            status="active",
            candidate_nodes_json=json.dumps([
                {"knowledge_node_id": "linear-programming", "name": "linear-programming"},
                {"knowledge_node_id": "loss-function", "name": "损失函数"},
                {"knowledge_node_id": "mean-squared-error-loss", "name": "mean-squared-error-loss"},
            ], ensure_ascii=False),
        )
        session.add(path)
        session.commit()

        graph_data = {"nodes": [{"id": "loss-function", "name": "损失函数", "category": "concept"}], "edges": []}
        with patch("app.services.path_planner.get_graph_data", return_value=graph_data):
            promoted = promote_candidate_to_node(session, path.id, count=3)

        self.assertEqual([node.knowledge_node_id for node in promoted], ["loss-function"])
        self.assertIsNone(path.candidate_nodes_json)


    def test_current_path_removes_stale_locked_nodes_missing_from_graph(self):
        from unittest.mock import patch

        from app.models.learning_path import LearningPath, LearningPathNode
        from app.services.path_planner import get_current_path

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        path = LearningPath(user_id=3, course_id=4, knowledge_base_id=1, status="active")
        session.add(path)
        session.flush()
        session.add_all([
            LearningPathNode(path_id=path.id, knowledge_node_id="current", order_index=0, status="active"),
            LearningPathNode(path_id=path.id, knowledge_node_id="linear-programming", order_index=1, status="locked"),
            LearningPathNode(path_id=path.id, knowledge_node_id="next", order_index=2, status="locked"),
        ])
        session.commit()

        graph_data = {
            "nodes": [
                {"id": "current", "name": "当前节点", "category": "concept"},
                {"id": "next", "name": "后续节点", "category": "concept"},
            ],
            "edges": [],
        }
        with patch("app.services.path_planner.get_graph_data", return_value=graph_data):
            get_current_path(session, user_id=3, course_id=4)

        refreshed = session.query(LearningPathNode).filter_by(path_id=path.id).order_by(LearningPathNode.order_index).all()
        self.assertEqual([node.knowledge_node_id for node in refreshed], ["current", "next"])

    def test_pass_node_skips_stale_locked_nodes_before_unlocking_next(self):
        import json
        from unittest.mock import patch

        from app.models.learning_path import LearningPath, LearningPathNode
        from app.services.path_planner import evaluate_node

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        path = LearningPath(
            user_id=3,
            course_id=4,
            knowledge_base_id=1,
            status="active",
            candidate_nodes_json=json.dumps([
                {"knowledge_node_id": "loss-function", "name": "损失函数"},
            ], ensure_ascii=False),
        )
        session.add(path)
        session.flush()
        current = LearningPathNode(path_id=path.id, knowledge_node_id="training-set", order_index=0, status="active")
        stale = LearningPathNode(path_id=path.id, knowledge_node_id="linear-programming", order_index=1, status="locked")
        session.add_all([current, stale])
        session.commit()

        graph_data = {
            "nodes": [
                {"id": "training-set", "name": "训练集", "category": "concept"},
                {"id": "loss-function", "name": "损失函数", "category": "concept"},
            ],
            "edges": [],
        }
        with patch("app.services.path_planner.get_graph_data", return_value=graph_data):
            evaluate_node(session, user_id=3, node_id=current.id, result="passed")

        refreshed = session.query(LearningPathNode).filter_by(path_id=path.id).order_by(LearningPathNode.order_index).all()
        self.assertEqual([node.knowledge_node_id for node in refreshed], ["training-set", "loss-function"])
        self.assertEqual(refreshed[1].status, "active")

    def test_path_queries_are_scoped_to_owner(self):
        from app.models.learning_path import LearningPath, LearningPathNode, PathAdjustmentLog
        from app.services.path_planner import get_owned_path_adjustments, get_owned_path_detail

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        path = LearningPath(user_id=3, course_id=4, knowledge_base_id=1, status="active", path_version=1)
        session.add(path)
        session.flush()
        session.add(LearningPathNode(
            path_id=path.id,
            knowledge_node_id="machine-learning",
            order_index=0,
            status="active",
            suggested_duration_minutes=30,
        ))
        session.add(PathAdjustmentLog(
            path_id=path.id,
            trigger_node_id=None,
            trigger_event="rl_node_passed",
            adjustments_json="[]",
            summary="owner only",
            path_version=2,
        ))
        session.commit()

        self.assertIsNotNone(get_owned_path_detail(session, user_id=3, path_id=path.id))
        self.assertIsNone(get_owned_path_detail(session, user_id=7, path_id=path.id))
        self.assertEqual(len(get_owned_path_adjustments(session, user_id=3, path_id=path.id)), 1)
        self.assertEqual(get_owned_path_adjustments(session, user_id=7, path_id=path.id), [])

    def test_branch_content_generation_is_scoped_to_owner(self):
        from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode
        from app.services.assessment import generate_branch_content

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        path = LearningPath(user_id=3, course_id=4, knowledge_base_id=1, status="active", path_version=1)
        session.add(path)
        session.flush()
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="machine-learning",
            order_index=0,
            status="branching",
            suggested_duration_minutes=30,
        )
        session.add(node)
        session.flush()
        branch = LearningPathBranch(
            node_id=node.id,
            reason='{"rounds":[{"round":1,"score":40,"weak_points":["bias"],"recommendation":"review"}]}',
            status="pending",
        )
        session.add(branch)
        session.commit()

        result = generate_branch_content(session, branch.id, user_id=7)

        self.assertEqual(result["status"], "forbidden")

    def test_branch_content_generation_reuses_latest_cached_duplicate_resource(self):
        from app.models.assessment import PathNodeResourceMap
        from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode
        from app.models.resource import ResourceItem
        from app.services.assessment import generate_branch_content

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        path = LearningPath(user_id=3, course_id=4, knowledge_base_id=1, status="active", path_version=1)
        session.add(path)
        session.flush()
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="machine-learning",
            order_index=0,
            status="branching",
            suggested_duration_minutes=30,
        )
        session.add(node)
        session.flush()
        branch = LearningPathBranch(
            node_id=node.id,
            reason='{"rounds":[{"round":1,"score":40,"weak_points":["bias"],"recommendation":"review"}]}',
            status="pending",
        )
        session.add(branch)
        session.flush()
        older_resource = ResourceItem(
            knowledge_node_id=node.knowledge_node_id,
            course_id=path.course_id,
            resource_type="doc",
            title="machine learning 补强学习材料 (第1轮) old",
            content="older cached content",
            status="completed",
        )
        newer_resource = ResourceItem(
            knowledge_node_id=node.knowledge_node_id,
            course_id=path.course_id,
            resource_type="doc",
            title="machine learning 补强学习材料 (第1轮) new",
            content="newer cached content",
            status="completed",
        )
        session.add_all([older_resource, newer_resource])
        session.flush()
        session.add_all([
            PathNodeResourceMap(path_node_id=node.id, resource_item_id=older_resource.id, resource_type="doc"),
            PathNodeResourceMap(path_node_id=node.id, resource_item_id=newer_resource.id, resource_type="doc"),
        ])
        session.commit()

        result = generate_branch_content(session, branch.id, user_id=3)

        self.assertTrue(result["cached"])
        self.assertEqual(result["resource_id"], newer_resource.id)
        self.assertEqual(result["content"], "newer cached content")
    def test_graph_node_learning_snapshot_is_scoped_to_user(self):
        from datetime import datetime

        from app.models.learning_path import LearningPath, LearningPathNode
        from app.services.knowledge_graph import get_node_learning_snapshot

        session = self._sqlite_path_session()
        self.addCleanup(session.close)

        owner_path = LearningPath(user_id=3, course_id=4, knowledge_base_id=1, status="active", path_version=1)
        other_path = LearningPath(user_id=7, course_id=4, knowledge_base_id=1, status="active", path_version=1)
        session.add_all([owner_path, other_path])
        session.flush()
        session.add_all([
            LearningPathNode(
                path_id=owner_path.id,
                knowledge_node_id="machine-learning",
                order_index=0,
                status="active",
                suggested_duration_minutes=30,
            ),
            LearningPathNode(
                path_id=other_path.id,
                knowledge_node_id="machine-learning",
                order_index=0,
                status="passed",
                suggested_duration_minutes=90,
                completed_at=datetime(2026, 1, 1),
            ),
        ])
        session.commit()

        snapshot = get_node_learning_snapshot(session, user_id=3, node_id="machine-learning")

        self.assertEqual(snapshot, {"learning_status": "active", "suggested_duration": 30})

    def test_mastery_merge_failure_preserves_graph_data(self):
        from unittest.mock import patch

        from app.services.knowledge_graph import get_graph_data

        graph_data = {
            "nodes": [{"id": "a", "name": "A", "category": "concept", "description": None, "course_id": 1, "chapter_name": None}],
            "edges": [],
        }

        class FakeContext:
            def __enter__(self):
                return object()

            def __exit__(self, exc_type, exc, tb):
                return False

        with (
            patch("app.services.knowledge_graph.get_graph_session", return_value=FakeContext()),
            patch("app.services.knowledge_graph.query_graph_with_direction", return_value=graph_data),
            patch("app.services.mastery.get_course_mastery", side_effect=RuntimeError("table missing")),
        ):
            result = get_graph_data(1, db=object(), user_id=1, with_mastery=True)

        self.assertEqual(len(result["nodes"]), 1)
        self.assertEqual(result["nodes"][0]["mastery_status"], "not_started")
        self.assertEqual(result["nodes"][0]["mastery_score"], 0.0)

    def _sqlite_session(self):
        from app.core.database import Base
        from app.models.mastery import StudentKnowledgeMastery
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine, tables=[StudentKnowledgeMastery.__table__])
        session_local = sessionmaker(bind=engine)
        return session_local()

    def _sqlite_path_session(self):
        from app.core.database import Base
        from app.models.assessment import FeedbackEvent, PathNodeResourceMap
        from app.models.learning_path import (
            LearningPath,
            LearningPathBranch,
            LearningPathNode,
            PathAdjustmentLog,
            StudentCourseProgress,
        )
        from app.models.mastery import StudentKnowledgeMastery
        from app.models.resource import ResourceItem
        from app.models.student_profile import StudentProfile
        from app.models.study_session import LearningGoal
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(
            engine,
            tables=[
                LearningPath.__table__,
                LearningPathNode.__table__,
                LearningPathBranch.__table__,
                PathAdjustmentLog.__table__,
                StudentCourseProgress.__table__,
                StudentKnowledgeMastery.__table__,
                StudentProfile.__table__,
                FeedbackEvent.__table__,
                PathNodeResourceMap.__table__,
                ResourceItem.__table__,
                LearningGoal.__table__,
            ],
        )
        session_local = sessionmaker(bind=engine)
        return session_local()

    def _patch_graph_data(self, graph_data):
        from unittest.mock import patch

        return patch("app.services.path_planner.get_graph_data", return_value=graph_data)

    def _run_async(self, coroutine):
        import asyncio

        return asyncio.run(coroutine)


if __name__ == "__main__":
    unittest.main()
