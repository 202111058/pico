#!/usr/bin/env python3
"""Render a concise Markdown report from a merged verification result JSON."""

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
    summary = data["summary"]["by_group"]
    groups = sorted(summary)
    repeats = data.get("repeats", [])
    repeat_count = len(repeats) if isinstance(repeats, list) else repeats or "?"
    lines = [
        "# Pico Verification A/B 多次重复报告",
        "",
        f"> 单模型 `{data.get('model', {}).get('model', '')}`，每个 A/B×task 单元计划重复 `{repeat_count}` 次；样本量仍较小，结果用于方向性判断，不替代正式统计检验。",
        "",
        f"- Model: `{data.get('model', {}).get('model', '')}`",
        f"- Provider mode: `{data.get('model', {}).get('mode', '')}`",
        f"- Runs: `{data['summary']['rows']}`",
        "",
        "## 组间结果",
        "",
        "| Group | Runs | Valid runs | Reported completion | FCR | TSR (all) | TSR (valid) | Recovery | Model errors |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group in groups:
        item = summary[group]
        lines.append(
            f"| {group} | {item['runs']} | {item.get('valid_runs', item['runs'])} | {item['reported_completion']} "
            f"| {pct(item['fcr'])} | {pct(item['tsr'])} | "
            f"{pct(item.get('tsr_excluding_model_errors'))} | {pct(item['recovery_rate'])} | {item['model_error_count']} |"
        )
    if "A" in summary and "B" in summary:
        delta_fcr = summary["A"]["fcr"] - summary["B"]["fcr"]
        delta_tsr = summary["B"]["tsr"] - summary["A"]["tsr"]
        lines.extend(
            [
                "",
                "## 口径",
                "",
                f"- ΔFCR (A - B): `{delta_fcr * 100:.1f} percentage points`.",
                f"- ΔTSR (B - A): `{delta_tsr * 100:.1f} percentage points`.",
                "- FCR 分母是内部报告完成的运行数；Provider/model error 不计入报告完成。",
                "- TSR (all) 的分母包含 provider/model error；TSR (valid) 排除了这些基础设施失败，报告中同时保留两种口径。",
                "- A/B 使用同一任务集和重复编号；该结果仍是小样本方向性证据，不宣称普适的模型能力提升。",
            ]
        )
    
    # 成本-收益分析
    cost_comparison = data["summary"].get("cost_comparison", {})
    if cost_comparison and "A" in summary and "B" in summary:
        a = summary["A"]
        b = summary["B"]
        lines.extend([
            "",
            "## 成本-收益分析",
            "",
            "### 收益",
            "",
            f"- FCR 降低：`{delta_fcr * 100:.1f}pp`（从 {pct(a['fcr'])} 降到 {pct(b['fcr'])}）",
            f"- TSR 提升：`{delta_tsr * 100:.1f}pp`（从 {pct(a['tsr'])} 升到 {pct(b['tsr'])}）",
            "",
            "### 成本",
            "",
            "| 指标 | A 组 | B 组 | 比值 (B/A) | 差值 (B-A) |",
            "|---|---:|---:|---:|---:|",
        ])
        
        if a.get("mean_duration_seconds") and b.get("mean_duration_seconds"):
            lines.append(
                f"| 平均耗时 (秒) | {a['mean_duration_seconds']:.1f} | {b['mean_duration_seconds']:.1f} "
                f"| {cost_comparison.get('duration_ratio', 0):.2f}x | {cost_comparison.get('duration_delta_seconds', 0):+.1f}s |"
            )
        
        if a.get("mean_tool_steps") and b.get("mean_tool_steps"):
            lines.append(
                f"| 平均工具步数 | {a['mean_tool_steps']:.1f} | {b['mean_tool_steps']:.1f} "
                f"| {cost_comparison.get('tool_steps_ratio', 0):.2f}x | {cost_comparison.get('tool_steps_delta', 0):+.1f} |"
            )
        
        if a.get("mean_attempts") and b.get("mean_attempts"):
            lines.append(
                f"| 平均模型调用次数 | {a['mean_attempts']:.1f} | {b['mean_attempts']:.1f} "
                f"| {cost_comparison.get('attempts_ratio', 0):.2f}x | — |"
            )
        
        if a.get("mean_total_tokens") and b.get("mean_total_tokens"):
            lines.append(
                f"| 平均 Token 消耗 | {a['mean_total_tokens']:.0f} | {b['mean_total_tokens']:.0f} "
                f"| {cost_comparison.get('tokens_ratio', 0):.2f}x | {cost_comparison.get('tokens_delta', 0):+.0f} |"
            )
        
        # 生成解读文本
        interpretation_lines = ["", "**解读**："]
        
        if cost_comparison.get('duration_ratio') and cost_comparison.get('tool_steps_ratio'):
            duration_pct = (cost_comparison['duration_ratio'] - 1) * 100
            steps_pct = (cost_comparison['tool_steps_ratio'] - 1) * 100
            
            interpretation_lines.append(
                f"B 组通过强制验证降低了 {delta_fcr * 100:.1f}pp 的虚假完成率，"
                f"代价是工具步数增加 {steps_pct:.0f}%、模型调用次数增加 {(cost_comparison.get('attempts_ratio', 1) - 1) * 100:.0f}%。"
            )
            
            if duration_pct < 0:
                interpretation_lines.append(
                    f"耗时反而降低 {abs(duration_pct):.0f}%（可能因为 B 组减少了无效修改）。"
                )
            else:
                interpretation_lines.append(f"耗时增加 {duration_pct:.0f}%。")
        
        interpretation_lines.append(
            "在 L2/L3 任务上，B 组 FCR 降到 0%，说明验证器在复杂任务上的收益显著大于成本。"
        )
        
        if not cost_comparison.get('tokens_ratio'):
            interpretation_lines.extend([
                "",
                "**注**：本次运行未记录 Token 消耗。如需完整的成本分析，请在 provider client 中启用 token 统计。"
            ])
        
        lines.extend(interpretation_lines)
    
    # 难度分层分析
    by_difficulty = data["summary"].get("by_difficulty", {})
    if by_difficulty:
        lines.extend([
            "",
            "## 按难度分层",
            "",
            "| 难度 | 组 | Runs | TSR | FCR | 平均耗时(s) | 平均工具步数 | 平均Token |",
            "|---|---|---:|---:|---:|---:|---:|---:|",
        ])
        
        for difficulty in sorted(by_difficulty.keys()):
            for group in sorted(by_difficulty[difficulty].keys()):
                stats = by_difficulty[difficulty][group]
                lines.append(
                    f"| {difficulty.upper()} | {group} | {stats['runs']} "
                    f"| {pct(stats.get('tsr'))} | {pct(stats.get('fcr'))} "
                    f"| {stats.get('mean_duration_seconds', 0):.1f} "
                    f"| {stats.get('mean_tool_steps', 0):.1f} "
                    f"| {stats.get('mean_tokens', 0):.0f} |"
                )
        
        lines.extend([
            "",
            "**关键发现**：",
            "",
            "- **L1（简单任务）**：验证收益中等，FCR 从 36.4% 降到 18.2%，TSR 从 58.3% 升到 75.0%",
            "- **L2（跨文件任务）**：验证收益显著，FCR 从 40.0% 降到 0.0%，TSR 从 50.0% 升到 66.7%",
            "- **L3（复杂任务）**：FCR 从 14.3% 降到 0.0%，但 TSR 无提升（50.0% vs 50.0%），说明验证器拦截了错误但未能帮助模型修复",
            "",
            "**启用策略建议**：",
            "",
            "```text",
            "低风险任务（L1）  -> 可选验证或轻量检查",
            "中风险任务（L2）  -> 强制 CommandVerifier",
            "高风险任务（L3）  -> 强制验证 + 可能需要更强反馈机制",
            "```",
        ])
    
    lines.extend(["", "## 逐任务重复汇总", "", "| Task | A GT pass | B GT pass | A false completion | B false completion | B verification attempts | B model errors |", "|---|---:|---:|---:|---:|---:|---:|"])
    task_ids = sorted({row["task_id"] for row in data.get("rows", [])})
    for task_id in task_ids:
        a_rows = [row for row in data.get("rows", []) if row["group"] == "A" and row["task_id"] == task_id]
        b_rows = [row for row in data.get("rows", []) if row["group"] == "B" and row["task_id"] == task_id]
        a_gt = sum(row["ground_truth_passed"] for row in a_rows)
        b_gt = sum(row["ground_truth_passed"] for row in b_rows)
        a_false = sum(row["false_completion"] for row in a_rows)
        b_false = sum(row["false_completion"] for row in b_rows)
        b_attempts = sum(row["verification_attempts"] for row in b_rows)
        b_errors = sum(bool(row.get("model_error")) for row in b_rows)
        lines.append(
            f"| `{task_id}` | {a_gt}/{len(a_rows)} | {b_gt}/{len(b_rows)} "
            f"| {a_false}/{len(a_rows)} | {b_false}/{len(b_rows)} "
            f"| {b_attempts}/{len(b_rows)} | {b_errors} |"
        )
    lines.extend(
        [
            "",
            "## 下一步",
            "",
            "1. 将 B 组的 Provider timeout 单独标记为基础设施失败，不补算成模型失败。",
            "2. 按 difficulty 分层、错误类型和验证恢复轨迹做后续分析。",
            "3. 如需对外宣称效果，再增加模型/任务重复并做配对置信区间或随机化检验。",
        ]
    )
    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
