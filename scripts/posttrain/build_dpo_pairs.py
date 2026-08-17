#!/usr/bin/env python3
"""从 Best-of-N 输出 + trace 构造 DPO 偏好对（支持多模型合并）。

同一 task_id 下：
  chosen   = ground_truth_passed=True 的轨迹
  rejected = ground_truth_passed=False 的轨迹，
             优先取 internal_passed=True & ground_truth_passed=False（假完成样本，
             即 DPO 最该压制的行为）

模型不混配对：同一对内的 chosen/rejected 必须来自同一模型，否则学到的是模型风格
差异而不是完成质量差异。

json 里的 workspace 是原实验机器绝对路径，用 --source 的 workspaces 部分重映射。

用法：
    python scripts/posttrain/build_dpo_pairs.py \
        --source artifacts/best-of-n-kimi-k3-20tasks.json:artifacts/best-of-n-workspaces \
        --source artifacts/best-of-n-opus-4-8-20tasks.json:artifacts/best-of-n-opus-4-8-workspaces \
        --output data/dpo/pairs.jsonl \
        --task-ids <12 个训练任务> \
        --max-pairs-per-task 4

输出每行：{"prompt", "chosen", "rejected", "task_id", "model",
              "rejected_is_false_completion"}
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
from pathlib import Path

SYSTEM_PROMPT = (
    "You are a coding agent operating in a local workspace. "
    "Use tools to inspect and modify files, then return a final answer."
)

WORKSPACES_RE = re.compile(r"artifacts/[^/]*workspaces/(?P<rest>.+)$")


def remap_workspace(raw: str, workspace_root: Path) -> Path | None:
    """把原机器绝对路径重映射到本地 workspace_root。"""
    if not raw:
        return None
    normalized = str(raw).replace(os.sep, "/")
    match = WORKSPACES_RE.search(normalized)
    if match:
        return workspace_root / match.group("rest")
    parts = [p for p in normalized.split("/") if p]
    if len(parts) >= 2:
        return workspace_root / parts[-2] / parts[-1]
    return None


def find_run_dir(workspace: Path) -> Path | None:
    pattern = os.path.join(str(workspace), ".pico", "runs", "*", "trace.jsonl")
    hits = sorted(glob.glob(pattern))
    return Path(hits[-1]).parent if hits else None


def find_session(workspace: Path) -> Path | None:
    pattern = os.path.join(str(workspace), ".pico", "sessions", "*.json")
    hits = sorted(glob.glob(pattern))
    return Path(hits[-1]) if hits else None


def render_tool_call(name: str, args: dict) -> str:
    payload = {"name": name, "args": args or {}}
    return "<tool>" + json.dumps(payload, ensure_ascii=False, sort_keys=True) + "</tool>"


def trajectory_text(run_dir: Path, session_path: Path | None) -> tuple[str, str]:
    """返回 (user_task, completion_text)。

    completion_text 拼接模型的动作序列与最终答案，作为 chosen/rejected 的完成内容。
    trace.jsonl 是事件流（run_started / tool_executed / run_finished 等），
    session history 不含 assistant 发出的 <tool> 原文，因此用 trace 重建。
    """
    events = []
    for line in (run_dir / "trace.jsonl").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            events.append(json.loads(line))

    user_task = ""
    final_answer = ""
    parts = []
    for event in events:
        kind = event.get("event")
        if kind == "run_started":
            user_task = str(event.get("user_request") or "")
        elif kind == "tool_executed":
            parts.append(render_tool_call(str(event.get("name") or ""), event.get("args") or {}))
            result = event.get("result")
            if not isinstance(result, str):
                result = json.dumps(result, ensure_ascii=False)
            parts.append(f"[tool result] {result}")
        elif kind == "verification_failed":
            evidence = event.get("evidence") or event.get("reason") or ""
            if evidence:
                parts.append(f"[verification failed] {evidence}")
        elif kind == "run_finished":
            final_answer = str(event.get("final_answer") or "")

    if not final_answer and session_path is not None and session_path.exists():
        session = json.loads(session_path.read_text(encoding="utf-8"))
        for item in reversed(session.get("history", [])):
            if item.get("role") == "assistant":
                final_answer = str(item.get("content") or "")
                break
    if final_answer:
        parts.append(f"<final>{final_answer}</final>")

    return user_task, "\n".join(parts)


def collect(task: dict, workspace_root: Path) -> tuple[list[dict], list[dict]]:
    """返回该 task 下 (chosen 列表, rejected 列表)，每项含轨迹文本与长度。"""
    chosen, rejected = [], []
    for cand in task.get("candidates", []):
        workspace = remap_workspace(cand.get("workspace", ""), workspace_root)
        if workspace is None:
            continue
        run_dir = find_run_dir(workspace)
        if run_dir is None:
            continue
        user_task, traj = trajectory_text(run_dir, find_session(workspace))
        if not traj.strip():
            continue
        entry = {
            "user": user_task,
            "traj": traj,
            "len": len(traj),
            "false_completion": bool(cand.get("internal_passed") and not cand.get("ground_truth_passed")),
        }
        if cand.get("ground_truth_passed"):
            chosen.append(entry)
        else:
            rejected.append(entry)
    # rejected 里假完成样本优先
    rejected.sort(key=lambda e: (not e["false_completion"]))
    return chosen, rejected


def parse_source(spec: str) -> tuple[Path, Path]:
    if ":" not in spec:
        raise SystemExit(f"--source 需要 <json>:<workspaces> 形式，收到：{spec}")
    json_part, ws_part = spec.rsplit(":", 1)
    return Path(json_part), Path(ws_part)


def load_tasks(payload) -> list[dict]:
    if isinstance(payload, list):
        return payload
    for key in ("results", "tasks"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
    return []


def model_name(payload) -> str:
    model = payload.get("model") if isinstance(payload, dict) else None
    if isinstance(model, dict):
        return str(model.get("model", "unknown"))
    return str(model or "unknown")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source",
        action="append",
        required=True,
        metavar="JSON:WORKSPACES",
        help="可重复：best-of-n json 路径 + 对应 workspaces 目录，冒号分隔",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--task-ids",
        nargs="+",
        default=None,
        help="只抽指定任务；用于严格隔离训练集与测试集",
    )
    parser.add_argument("--max-pairs-per-task", type=int, default=4)
    parser.add_argument(
        "--length-ratio-cap",
        type=float,
        default=1.8,
        help="chosen/rejected 长度比超过该值的对丢弃，抑制长度偏置",
    )
    args = parser.parse_args()

    pairs = []
    stats = {}
    dropped_length = 0

    for spec in args.source:
        json_path, workspace_root = parse_source(spec)
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        name = model_name(payload)
        stats.setdefault(name, 0)

        selected_tasks = load_tasks(payload)
        if args.task_ids:
            wanted = set(args.task_ids)
            selected_tasks = [task for task in selected_tasks if task.get("task_id") in wanted]
        for task in selected_tasks:
            chosen, rejected = collect(task, workspace_root)
            if not chosen or not rejected:
                continue
            count = 0
            for ch in chosen:
                for rj in rejected:
                    if count >= args.max_pairs_per_task:
                        break
                    # 长度偏置控制：两侧长度比过大就丢
                    lo, hi = sorted((ch["len"], rj["len"]))
                    if hi / max(lo, 1) > args.length_ratio_cap:
                        dropped_length += 1
                        continue
                    prompt = f"{SYSTEM_PROMPT}\n\nTask: {ch['user'] or rj['user']}"
                    pairs.append(
                        {
                            "prompt": prompt,
                            "chosen": ch["traj"],
                            "rejected": rj["traj"],
                            "task_id": task.get("task_id"),
                            "difficulty": task.get("difficulty", ""),
                            "model": name,
                            "rejected_is_false_completion": rj["false_completion"],
                        }
                    )
                    stats[name] += 1
                    count += 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        for pair in pairs:
            handle.write(json.dumps(pair, ensure_ascii=False) + "\n")

    fc = sum(1 for p in pairs if p["rejected_is_false_completion"])
    print(f"wrote {len(pairs)} DPO pairs -> {args.output}")
    for name, count in sorted(stats.items()):
        print(f"  {name}: {count}")
    print(f"  of which {fc} pairs have a false-completion rejected sample")
    if dropped_length:
        print(f"  dropped {dropped_length} pairs by length-ratio cap ({args.length_ratio_cap})")
    if len(pairs) < 30:
        print(f"warning: only {len(pairs)} pairs — small-sample regime, treat as pipeline validation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
