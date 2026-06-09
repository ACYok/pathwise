from __future__ import annotations

import argparse
import json
import random
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from app.services.knowledge_graph import get_graph_data
from app.services.rl.env import LearningPathEnv
from app.services.rl.policy import QNet


@dataclass
class Transition:
    state: np.ndarray
    action: int
    reward: float
    next_state: np.ndarray
    done: bool
    next_mask: np.ndarray


class ReplayBuffer:
    def __init__(self, capacity: int):
        self.items: deque[Transition] = deque(maxlen=capacity)

    def push(self, transition: Transition):
        self.items.append(transition)

    def sample(self, batch_size: int) -> list[Transition]:
        return random.sample(self.items, batch_size)

    def __len__(self) -> int:
        return len(self.items)


def masked_argmax(q_values: torch.Tensor, mask: np.ndarray) -> int:
    q = q_values.clone()
    mask_tensor = torch.tensor(mask, dtype=torch.bool, device=q.device)
    q[~mask_tensor] = -1e9
    return int(torch.argmax(q).item())


def choose_action(model, state: np.ndarray, mask: np.ndarray, epsilon: float) -> int:
    valid = [i for i, ok in enumerate(mask.tolist()) if ok]
    if not valid:
        return -1
    if random.random() < epsilon:
        return random.choice(valid)
    with torch.no_grad():
        q_values = model(torch.tensor(state, dtype=torch.float32).unsqueeze(0)).squeeze(0)
    return masked_argmax(q_values, mask)


def optimize(policy_net, target_net, optimizer, replay: ReplayBuffer, batch_size: int, gamma: float):
    if len(replay) < batch_size:
        return None
    batch = replay.sample(batch_size)
    states = torch.tensor(np.stack([item.state for item in batch]), dtype=torch.float32)
    actions = torch.tensor([item.action for item in batch], dtype=torch.long).unsqueeze(1)
    rewards = torch.tensor([item.reward for item in batch], dtype=torch.float32)
    next_states = torch.tensor(np.stack([item.next_state for item in batch]), dtype=torch.float32)
    dones = torch.tensor([item.done for item in batch], dtype=torch.bool)

    q_values = policy_net(states).gather(1, actions).squeeze(1)
    with torch.no_grad():
        next_q = target_net(next_states)
        for row, item in enumerate(batch):
            mask = torch.tensor(item.next_mask, dtype=torch.bool)
            next_q[row, ~mask] = -1e9
        next_values = next_q.max(dim=1).values
        next_values[dones] = 0.0
        expected = rewards + gamma * next_values
    loss = F.smooth_l1_loss(q_values, expected)
    optimizer.zero_grad()
    loss.backward()
    optimizer.step()
    return float(loss.item())


def train(course_id: int, episodes: int):
    graph_data = get_graph_data(course_id)
    ordered_node_ids = sorted(node["id"] for node in graph_data.get("nodes", []))
    if not ordered_node_ids:
        raise RuntimeError("No graph nodes found for course.")

    env = LearningPathEnv(graph_data, ordered_node_ids=ordered_node_ids)
    state_dim = 3 * len(ordered_node_ids) + 8
    action_dim = len(ordered_node_ids)
    policy_net = QNet(state_dim, action_dim)
    target_net = QNet(state_dim, action_dim)
    target_net.load_state_dict(policy_net.state_dict())
    optimizer = torch.optim.Adam(policy_net.parameters(), lr=1e-3)
    replay = ReplayBuffer(100_000)

    batch_size = 64
    gamma = 0.99
    target_sync = 500
    global_step = 0
    rewards: list[float] = []

    for episode in range(episodes):
        state = env.reset()
        episode_reward = 0.0
        epsilon = max(0.05, 1.0 - (episode / max(1, episodes * 0.5)) * 0.95)
        for _ in range(max(1, env.n_nodes * 2)):
            mask = env.action_mask()
            action = choose_action(policy_net, state, mask, epsilon)
            if action < 0:
                break
            result = env.step(action)
            replay.push(Transition(state, action, result.reward, result.state, result.done, env.action_mask()))
            state = result.state
            episode_reward += result.reward
            optimize(policy_net, target_net, optimizer, replay, batch_size, gamma)
            global_step += 1
            if global_step % target_sync == 0:
                target_net.load_state_dict(policy_net.state_dict())
            if result.done:
                break
        rewards.append(episode_reward)
        if (episode + 1) % max(1, episodes // 10) == 0:
            avg = sum(rewards[-20:]) / min(len(rewards), 20)
            print(f"episode={episode + 1} avg_reward={avg:.2f} epsilon={epsilon:.3f}")

    storage = Path(__file__).resolve().parents[4] / "storage" / "rl"
    storage.mkdir(parents=True, exist_ok=True)
    meta = {
        "course_id": course_id,
        "ordered_node_ids": ordered_node_ids,
        "profile_dim": 8,
        "n_nodes": len(ordered_node_ids),
        "episodes": episodes,
        "trained_at": datetime.utcnow().isoformat(),
        "avg_reward_last20": sum(rewards[-20:]) / min(len(rewards), 20),
    }
    torch.save({"model_state_dict": policy_net.state_dict(), "meta": meta}, storage / f"dqn_{course_id}.pt")
    (storage / f"dqn_{course_id}_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--course_id", type=int, required=True)
    parser.add_argument("--episodes", type=int, default=1000)
    args = parser.parse_args()
    meta = train(args.course_id, args.episodes)
    print(f"Saved DQN for course {args.course_id}: {meta}")


if __name__ == "__main__":
    main()
