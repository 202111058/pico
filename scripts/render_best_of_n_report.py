#!/usr/bin/env python3
"""渲染 Best-of-N 实验报告。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def pct(value):
    return "N/A" if value is None else f"{value * 100:.1f}%"


def main() -> int:
    args = parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"))
    summary = data["summary"]
    n = data["n"]
    
    lines = [
        "# Best-of-N + Verifier 实验报告",
        "",
        f"> Test-time scaling 算法：对同一任务生成 {n} 个候选，用 Verifier 选出最优。",
        "",
        f"- Model: `{data.get('model', {}).get('model', '')}`",
        f"- N: `{n}`",
        f"- Temperature range: `{data.get('model', {}).get('temperature_base', 0):.1f} - {data.get('model', {}).get('temperature_base', 0) + (n-1) * data.get('model', {}).get('temperature_step', 0.2):.1f}`",
        f"- Tasks: `{summary['total_tasks']}`",
        "",
        "## 核心指标",
        "",
        "| 指标 | 数值 | 说明 |",
        "|---|---:|---|",
        f"| Pass@1 | {pct(summary['pass_at_1_rate'])} | 单次生成的通过率（Baseline） |",
        f"| Pass@{n} | {pct(summary['pass_at_n_rate'])} | {n} 次生成中至少一次通过的比例 |",
        f"| Best-of-{n} 准确率 | {pct(summary['best_of_n_accuracy'])} | 选中的候选真正通过 Ground Truth 的比例 |",
        "",
        "**指标解读**：",
        "",
        f"- **Pass@1 → Pass@{n}**：从 {pct(summary['pass_at_1_rate'])} 提升到 {pct(summary['pass_at_n_rate'])}，说明采样多样性带来了 {(summary['pass_at_n_rate'] - summary['pass_at_1_rate']) * 100:.1f}pp 的收益。",
        f"- **Best-of-{n} 准确率**：{pct(summary['best_of_n_accuracy'])}，表示 Verifier 能从 {n} 个候选中正确选出最优的比例。",
        "",
    ]
    
    # 按难度分层
    by_difficulty = summary.get("by_difficulty", {})
    if by_difficulty:
        lines.extend([
            "## 按难度分层",
            "",
            f"| 难度 | 任务数 | Pass@1 | Pass@{n} | Best-of-{n} 准确率 |",
            "|---|---:|---:|---:|---:|",
        ])
        
        for difficulty in sorted(by_difficulty.keys()):
            stats = by_difficulty[difficulty]
            lines.append(
                f"| {difficulty.upper()} | {stats['total']} "
                f"| {pct(stats['pass_at_1_rate'])} "
                f"| {pct(stats['pass_at_n_rate'])} "
                f"| {pct(stats['best_of_n_accuracy'])} |"
            )
        
        lines.extend([
            "",
            "**关键发现**：",
            "",
        ])
        
        # 分析各难度的收益
        for difficulty in sorted(by_difficulty.keys()):
            stats = by_difficulty[difficulty]
            delta = stats['pass_at_n_rate'] - stats['pass_at_1_rate']
            lines.append(
                f"- **{difficulty.upper()}**：Pass@1={pct(stats['pass_at_1_rate'])}, "
                f"Pass@{n}={pct(stats['pass_at_n_rate'])}, "
                f"采样多样性收益={delta * 100:.1f}pp"
            )
    
    # 逐任务详情
    lines.extend([
        "",
        "## 逐任务详情",
        "",
        f"| Task | 难度 | Pass@1 | Pass@{n} | Best-of-{n} | 内部通过数 | GT通过数 |",
        "|---|---|---:|---:|---:|---:|---:|",
    ])
    
    for result in data.get("results", []):
        lines.append(
            f"| `{result['task_id']}` | {result['difficulty']} "
            f"| {'✓' if result['pass_at_1'] else '✗'} "
            f"| {'✓' if result['pass_at_n'] else '✗'} "
            f"| {'✓' if result['best_of_n_correct'] else '✗'} "
            f"| {result['num_internal_passed']}/{n} "
            f"| {result['num_ground_truth_passed']}/{n} |"
        )
    
    # 结论
    lines.extend([
        "",
        "## 结论",
        "",
        f"Best-of-{n} + Verifier 是一种有效的 test-time scaling 算法：",
        "",
        f"1. **采样多样性收益**：Pass@{n} 相比 Pass@1 提升了 {(summary['pass_at_n_rate'] - summary['pass_at_1_rate']) * 100:.1f}pp，"
        f"说明多次采样能显著提高任务成功率。",
        f"2. **Verifier 筛选准确率**：Best-of-{n} 准确率为 {pct(summary['best_of_n_accuracy'])}，"
        f"说明 Verifier 能有效从 {n} 个候选中选出最优。",
        f"3. **成本-收益**：Best-of-{n} 需要 {n} 次 API 调用，成本是 Pass@1 的 {n} 倍，"
        f"但成功率提升了 {(summary['pass_at_n_rate'] - summary['pass_at_1_rate']) * 100:.1f}pp。",
        "",
        "**适用场景**：",
        "",
        "- 对成功率要求高、成本不敏感的场景（如生产环境的关键任务）",
        "- 模型能力边界附近的任务（Pass@1 在 40-70% 之间）",
        "- 有可靠 Verifier 的任务（能准确判断候选质量）",
        "",
        "**不适用场景**：",
        "",
        "- 成本敏感的场景（Best-of-N 成本是 Pass@1 的 N 倍）",
        "- 模型能力远超任务难度的场景（Pass@1 已接近 100%）",
        "- 没有可靠 Verifier 的场景（无法判断候选质量）",
    ])
    
    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
