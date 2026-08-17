#!/usr/bin/env python3
"""从现有实验数据中提取成本指标并重新汇总。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def extract_cost_from_row(row: dict[str, Any]) -> dict[str, Any]:
    """从现有 row 中提取成本指标。"""
    task_state = row.get("task_state", {})
    
    # 从 task_state 提取
    tool_steps = task_state.get("tool_steps", 0)
    attempts = task_state.get("attempts", 0)
    
    # 从 trace 文件计算耗时（如果存在）
    duration_seconds = 0
    trace_path = row.get("trace", "")
    if trace_path and Path(trace_path).exists():
        try:
            with open(trace_path) as f:
                events = [json.loads(line) for line in f if line.strip()]
            
            started = next((e for e in events if e.get("event") == "run_started"), None)
            finished = next((e for e in reversed(events) if e.get("event") == "run_finished"), None)
            
            if started and finished:
                # 尝试从 run_duration_ms 获取
                if "run_duration_ms" in finished:
                    duration_seconds = finished["run_duration_ms"] / 1000.0
                # 否则从时间戳计算
                elif "created_at" in started and "created_at" in finished:
                    from datetime import datetime
                    start_dt = datetime.fromisoformat(started["created_at"].replace("Z", "+00:00"))
                    end_dt = datetime.fromisoformat(finished["created_at"].replace("Z", "+00:00"))
                    duration_seconds = (end_dt - start_dt).total_seconds()
        except Exception:
            pass
    
    # Token 统计（如果 model_client 有记录）
    input_tokens = row.get("input_tokens", 0)
    output_tokens = row.get("output_tokens", 0)
    total_tokens = input_tokens + output_tokens
    
    return {
        "duration_seconds": duration_seconds,
        "tool_steps": tool_steps,
        "attempts": attempts,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="原始实验结果 JSON")
    parser.add_argument("--output", type=Path, required=True, help="输出带成本指标的 JSON")
    args = parser.parse_args()
    
    data = json.loads(args.input.read_text(encoding="utf-8"))
    rows = data["rows"]
    
    # 为每行添加成本指标
    for row in rows:
        cost_metrics = extract_cost_from_row(row)
        row.update(cost_metrics)
    
    # 重新汇总（使用 run_verification_experiment.py 中的 summarize 逻辑）
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from run_verification_experiment import summarize
    
    data["summary"] = summarize(rows)
    
    # 写回
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {args.output}")
    
    # 打印成本对比摘要
    summary = data["summary"]
    if "cost_comparison" in summary and summary["cost_comparison"]:
        print("\n=== 成本对比 ===")
        cc = summary["cost_comparison"]
        if cc.get("duration_ratio"):
            print(f"耗时比值 (B/A): {cc['duration_ratio']:.2f}x")
        if cc.get("tool_steps_ratio"):
            print(f"工具步数比值 (B/A): {cc['tool_steps_ratio']:.2f}x")
        if cc.get("tokens_ratio"):
            print(f"Token 比值 (B/A): {cc['tokens_ratio']:.2f}x")
    
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
