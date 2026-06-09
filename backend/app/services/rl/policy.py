from __future__ import annotations

import json
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

from app.services.rl.env import MASTERED_THRESHOLD, LearningPathEnv, encode_profile_features


def default_rl_storage_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "storage" / "rl"


class QNet:
    def __new__(cls, state_dim: int, action_dim: int):
        try:
            import torch.nn as nn
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("torch is required for QNet") from exc

        return nn.Sequential(
            nn.Linear(state_dim, 256),
            nn.ReLU(),
            nn.Linear(256, 256),
            nn.ReLU(),
            nn.Linear(256, action_dim),
        )


class RLPlanner:
    def __init__(self, course_id: int, storage_dir: str | Path | None = None):
        self.course_id = course_id
        root = Path(storage_dir) if storage_dir else default_rl_storage_dir()
        self.weight_path = root / f"dqn_{course_id}.pt"
        self.meta_path = root / f"dqn_{course_id}_meta.json"
        self.available = self.weight_path.exists() and self.meta_path.exists()
        self.meta: dict = {}
        if self.meta_path.exists():
            try:
                self.meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                self.available = False
        self.model = None
        if self.available:
            self._load_model()

    def recommend_sequence(
        self,
        graph_data: dict,
        mastery: dict[str, dict] | None = None,
        profile: dict | None = None,
        top_k: int = 12,
    ) -> list[str]:
        ordered = self.meta.get("ordered_node_ids") or sorted(node["id"] for node in graph_data.get("nodes", []))
        if not ordered:
            return []
        mastery_values = []
        mastery = mastery or {}
        for node_id in ordered:
            item = mastery.get(node_id, {})
            mastery_values.append(float(item.get("bkt_p_known", item.get("mastery_score", 0.0)) or 0.0))

        env = LearningPathEnv(graph_data, ordered_node_ids=ordered)
        env.reset(initial_mastery=mastery_values, profile_features=encode_profile_features(profile))
        sequence: list[str] = []
        for _ in range(top_k):
            mask = env.action_mask()
            valid = [i for i, ok in enumerate(mask.tolist()) if ok]
            if not valid:
                break
            action = self._select_action(env, valid, ordered)
            sequence.append(ordered[action])
            env.mastery[action] = max(float(env.mastery[action]), MASTERED_THRESHOLD)
        return sequence

    def recommend_next(self, graph_data: dict, mastery: dict[str, dict] | None = None, profile: dict | None = None) -> str | None:
        seq = self.recommend_sequence(graph_data, mastery=mastery, profile=profile, top_k=1)
        return seq[0] if seq else None

    def _load_model(self):
        try:
            import torch

            n_nodes = int(self.meta.get("n_nodes", 0))
            state_dim = 3 * n_nodes + int(self.meta.get("profile_dim", 8))
            model = QNet(state_dim, n_nodes)
            payload = torch.load(self.weight_path, map_location="cpu")
            state_dict = payload.get("model_state_dict", payload)
            model.load_state_dict(state_dict)
            model.eval()
            self.model = model
        except Exception:
            self.available = False
            self.model = None

    def _select_action(self, env: LearningPathEnv, valid: list[int], ordered: list[str]) -> int:
        if self.model is None:
            return min(valid, key=lambda i: (float(env.mastery[i]), ordered[i]))
        try:
            import torch

            with torch.no_grad():
                state = torch.tensor(env.state(), dtype=torch.float32).unsqueeze(0)
                q_values = self.model(state).squeeze(0).cpu().numpy()
            return max(valid, key=lambda i: (float(q_values[i]), -float(env.mastery[i])))
        except Exception:
            return min(valid, key=lambda i: (float(env.mastery[i]), ordered[i]))
