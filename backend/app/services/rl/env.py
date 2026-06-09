from __future__ import annotations

import math
import random
from dataclasses import dataclass

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

PROFILE_DIM = 8
MASTERED_THRESHOLD = 0.8


def sigmoid(value: float) -> float:
    return 1.0 / (1.0 + math.exp(-value))


def encode_profile_features(profile: dict | None) -> list[float]:
    profile = profile or {}
    pace = str(profile.get("learning_pace") or "")
    pace_value = 0.5
    if any(token in pace for token in ("fast", "快")):
        pace_value = 1.0
    elif any(token in pace for token in ("slow", "慢")):
        pace_value = 0.0

    fields = [
        profile.get("major"),
        profile.get("grade"),
        profile.get("knowledge_base"),
        profile.get("learning_goal"),
        pace_value,
        profile.get("cognitive_style"),
        profile.get("weak_points"),
        profile.get("resource_preference"),
    ]
    result: list[float] = []
    for value in fields:
        if isinstance(value, (int, float)):
            result.append(max(0.0, min(1.0, float(value))))
        else:
            text = str(value or "")
            result.append(max(0.0, min(1.0, len(text) / 200.0)))
    return result[:PROFILE_DIM]


@dataclass
class StepResult:
    state: object
    reward: float
    done: bool
    info: dict


class LearningPathEnv:
    def __init__(
        self,
        graph_data: dict,
        ordered_node_ids: list[str] | None = None,
        max_steps: int | None = None,
    ):
        self.graph_data = graph_data
        self.ordered_node_ids = ordered_node_ids or sorted(node["id"] for node in graph_data.get("nodes", []))
        self.node_index = {node_id: i for i, node_id in enumerate(self.ordered_node_ids)}
        self.n_nodes = len(self.ordered_node_ids)
        self.max_steps = max_steps or max(1, self.n_nodes * 2)
        self.prerequisites = self._build_prerequisites(graph_data)
        self.mastery = self._array([0.0] * self.n_nodes)
        self.profile_features = self._array([0.0] * PROFILE_DIM)
        self.steps = 0

    def reset(self, initial_mastery=None, profile_features=None):
        if initial_mastery is None:
            initial_mastery = [random.uniform(0.0, 0.3) for _ in range(self.n_nodes)]
        if profile_features is None:
            profile_features = [random.random() for _ in range(PROFILE_DIM)]
        self.mastery = self._array(initial_mastery)
        self.profile_features = self._array(profile_features[:PROFILE_DIM])
        self.steps = 0
        return self.state()

    def state(self):
        return self._concat([
            self.mastery,
            self.unlocked_mask().astype("float32"),
            self.prereq_satisfied_mask().astype("float32"),
            self.profile_features,
        ])

    def action_mask(self):
        unlocked = self.unlocked_mask()
        unmastered = self.mastery < MASTERED_THRESHOLD
        return unlocked & unmastered

    def unlocked_mask(self):
        return self.prereq_satisfied_mask()

    def prereq_satisfied_mask(self):
        values = []
        for node_id in self.ordered_node_ids:
            prereq_ids = self.prerequisites.get(node_id, set())
            values.append(all(self.mastery[self.node_index[p]] >= MASTERED_THRESHOLD for p in prereq_ids))
        return self._array(values, dtype="bool")

    def step(self, action: int):
        mask = self.action_mask()
        if action < 0 or action >= self.n_nodes or not bool(mask[action]):
            return StepResult(self.state(), -15.0, False, {"invalid_action": True})

        before = float(self.mastery.sum())
        prereq_ready = 1.0 if bool(self.prereq_satisfied_mask()[action]) else 0.0
        p_pass = sigmoid(4 * float(self.mastery[action]) + 2 * prereq_ready - 3)
        passed = random.random() < p_pass
        self.mastery[action] = 1.0 if passed else max(float(self.mastery[action]), 0.35)
        after = float(self.mastery.sum())
        first_mastered = passed and self.mastery[action] >= MASTERED_THRESHOLD
        self.steps += 1
        done = bool((self.mastery >= MASTERED_THRESHOLD).all()) or self.steps >= self.max_steps
        reward = 10 * (after - before) - 1
        if first_mastered:
            reward += 20
        if done and bool((self.mastery >= MASTERED_THRESHOLD).all()):
            reward += 50
        return StepResult(self.state(), reward, done, {"passed": passed})

    def _build_prerequisites(self, graph_data: dict) -> dict[str, set[str]]:
        prerequisites = {node_id: set() for node_id in self.ordered_node_ids}
        for edge in graph_data.get("edges", []):
            if edge.get("relation") != "prerequisite_of":
                continue
            source = edge.get("source")
            target = edge.get("target")
            if source in self.node_index and target in self.node_index:
                prerequisites[target].add(source)
        return prerequisites

    def _array(self, values, dtype="float32"):
        if np is None:
            raise RuntimeError("numpy is required for LearningPathEnv")
        return np.array(values, dtype=dtype)

    def _concat(self, arrays):
        if np is None:
            raise RuntimeError("numpy is required for LearningPathEnv")
        return np.concatenate(arrays).astype("float32")
