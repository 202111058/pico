#!/usr/bin/env python3
"""从 Best-of-N 输出 + trace 构造拒绝采样 SFT 数据（支持多模型合并）。

选取 ground_truth_passed 的候选（真做对的轨迹）作为正样本，读取其运行目录下的
`.pico/runs/<run_id>/trace.jsonl`（pico 的 history 落盘），组成 messages 序列写出 jsonl。

json 里的 workspace 是原实验机器的绝对路径，必须用 --workspace-root 重映射：
把 workspace 路径里 `artifacts/<xxx>-workspaces` 之后的部分接到本地目录上。

用法（两个模型合并，GLM 的 Best-of-N 轨迹已被覆盖所以不用）：
    python scripts/posttrain/build_sft_from_traces.py \
        --source artifacts/best-of-n-kimi-k3-20tasks.json:artifacts/best-of-n-workspaces \
        --source artifacts/best-of-n-opus-4-8-20tasks.json:artifacts/best-of-n-opus-4-8-workspaces \
        --output data/sft/agent_sft.jsonl \
        --task-ids <12 个训练任务>

输出每行一个样本：
    {"messages": [{"role": ..., "content": ...}, ...],
     "task_id": ..., "difficulty": ..., "model": ..., "temperature": ...}

只在 assistant turn 上算 loss 由训练脚本负责（completion-only）。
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
    "Use tools to inspect and modify files, then return a final answer. "
    "Emit tool calls as <tool ...>...</tool> and the final answer as <final>...</final>."
)

# 匹配 workspace 路径里的 artifacts/<name>-workspaces 段，用于重映射
WORKSPACES_RE = re.compile(r"artifacts/[^/]*workspaces/(?P<rest>.+)$")


def remap_workspace(raw: str, workspace_root: Path) -> Path | None:
    """把原机器绝对路径重映射到本地 workspace_root。

    例：/Users/xiha/pico/pico/artifacts/best-of-n-workspaces/candidate-0/l1_add_boundary
        → <workspace_root>/candidate-0/l1_add_boundary
    """
    if not raw:
        return None
    normalized = str(raw).replace(os.sep, "/")
    match = WORKSPACES_RE.search(normalized)
    if match:
        return workspace_root / match.group("rest")
    # 兼容：若路径里没有 workspaces 段，取最后两级（candidate-N/task_id）
    parts = [p for p in normalized.split("/") if p]
    if len(parts) >= 2:
        return workspace_root / parts[-2] / parts[-1]
    return None


def find_run_dir(workspace: Path) -> Path | None:
    """找候选的 run 目录（含 trace.jsonl）。"""
    pattern = os.path.join(str(workspace), ".pico", "runs", "*", "trace.jsonl")
    hits = sorted(glob.glob(pattern))
    return Path(hits[-1]).parent if hits else None


def find_session(workspace: Path) -> Path | None:
    pattern = os.path.join(str(workspace), ".pico", "sessions", "*.json")
    hits = sorted(glob.glob(pattern))
    return Path(hits[-1]) if hits else None


def render_tool_call(name: str, args: dict) -> str:
    """把 tool_executed 事件还原成模型当时该发出的工具调用文本。

    pico 的 session history 不保留 assistant 发出的 <tool> 原文，只存工具结果；
    trace.jsonl 的 tool_executed 事件里有 name 与 args，用它重建动作序列。
    重建采用 JSON 形式（pico 支持的两种 tool 语法之一），避免拼属性时转义出错。
    """
    payload = {"name": name, "args": args or {}}
    return "<tool>" + json.dumps(payload, ensure_ascii=False, sort_keys=True) + "</tool>"


def load_trajectory(run_dir: Path, session_path: Path | None) -> list[dict]:
    """合并 trace 与 session 重建完整对话。

    - trace.jsonl：run_started 取任务描述；tool_executed 取动作与结果；
      run_finished 取最终答案；verification_failed 取失败证据（恢复轨迹的关键）。
    - session：兜底补最终答案文本。
    """
    trace_path = run_dir / "trace.jsonl"
    events = []
    for line in trace_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            events.append(json.loads(line))

    user_request = ""
    final_answer = ""
    turns: list[dict] = []

    for event in events:
        kind = event.get("event")
        if kind == "run_started":
            user_request = str(event.get("user_request") or "")
        elif kind == "tool_executed":
            call = render_tool_call(str(event.get("name") or ""), event.get("args") or {})
            turns.append({"role": "assistant", "content": call})
            result = event.get("result")
            if not isinstance(result, str):
                result = json.dumps(result, ensure_ascii=False)
            turns.append({"role": "tool", "content": result})
        elif kind == "verification_failed":
            # 验证失败证据回填：保留它才能让模型学会"被拒后根据证据修复"
            evidence = event.get("evidence") or event.get("reason") or ""
            if evidence:
                turns.append({"role": "tool", "content": f"[verification failed] {evidence}"})
        elif kind == "run_finished":
            final_answer = str(event.get("final_answer") or "")

    if not final_answer and session_path is not None and session_path.exists():
        session = json.loads(session_path.read_text(encoding="utf-8"))
        for item in reversed(session.get("history", [])):
            if item.get("role") == "assistant":
                final_answer = str(item.get("content") or "")
                break

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if user_request:
        messages.append({"role": "user", "content": user_request})
    messages.extend(turns)
    if final_answer:
        messages.append({"role": "assistant", "content": f"<final>{final_answer}</final>"})
    return messages


def parse_source(spec: str) -> tuple[Path, Path]:
    """解析 --source 参数：<json 路径>:<workspaces 目录>。"""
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
    parser.add_argument(
        "--include-failed",
        action="store_true",
        help="也收 ground_truth_passed=False 的轨迹（默认只收真做对的）",
    )
    args = parser.parse_args()

    samples = []
    stats = {}
    skipped_no_trace = 0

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
            for cand in task.get("candidates", []):
                if not args.include_failed and not cand.get("ground_truth_passed"):
                    continue
                workspace = remap_workspace(cand.get("workspace", ""), workspace_root)
                if workspace is None:
                    continue
                run_dir = find_run_dir(workspace)
                if run_dir is None:
                    skipped_no_trace += 1
                    continue
                messages = load_trajectory(run_dir, find_session(workspace))
                # 至少要有一个 assistant turn 才有训练价值
                if not any(m["role"] == "assistant" for m in messages):
                    continue
                samples.append(
                    {
                        "messages": messages,
                        "task_id": cand.get("task_id"),
                        "difficulty": task.get("difficulty", ""),
                        "model": name,
                        "temperature": cand.get("temperature"),
                        "ground_truth_passed": bool(cand.get("ground_truth_passed")),
                    }
                )
                stats[name] += 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        for sample in samples:
            handle.write(json.dumps(sample, ensure_ascii=False) + "\n")

    print(f"wrote {len(samples)} SFT samples -> {args.output}")
    for name, count in sorted(stats.items()):
        print(f"  {name}: {count}")
    if skipped_no_trace:
        print(f"warning: {skipped_no_trace} candidates skipped (trace.jsonl not found after remap)")
        print("         检查 --source 里的 workspaces 目录是否与该 json 对应")
    if len(samples) < 30:
        print(f"warning: only {len(samples)} samples — small-sample regime, treat as pipeline validation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
