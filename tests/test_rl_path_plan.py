import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


class RLPathPlanTests(unittest.TestCase):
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
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from app.core.database import Base
        from app.models.mastery import StudentKnowledgeMastery

        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine, tables=[StudentKnowledgeMastery.__table__])
        session_local = sessionmaker(bind=engine)
        return session_local()


if __name__ == "__main__":
    unittest.main()
