#!/usr/bin/env python3
"""Summarize A/B verification experiment results (script-derived, no hand-written tables).

Usage:
    .venv/bin/python3 scripts/summarize_ab_results.py --input <result.json> [--manifest benchmarks/verification_tasks.json]

Outputs: four-cell counts, FCR, TSR, per-difficulty breakdown, per-task table,
stop_reason distribution, verifier metrics (recall / false-rejection / recovery),
model_error list. Every number carries numerator/denominator.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def quad(rows):
    return [
        sum(1 for r in rows if r["internal_success"] and r["ground_truth_passed"]),
        sum(1 for r in rows if r["internal_success"] and not r["ground_truth_passed"]),
        sum(1 for r in rows if not r["internal_success"] and r["ground_truth_passed"]),
        sum(1 for r in rows if not r["internal_success"] and not r["ground_truth_passed"]),
    ]


def pct(num: int, den: int) -> str:
    return f"{num}/{den} = {num / den * 100:.1f}%" if den else f"{num}/{den} = n/a"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=Path("benchmarks/verification_tasks.json"))
    parser.add_argument("--label", default="")
    args = parser.parse_args()

    data = json.loads(args.input.read_text(encoding="utf-8"))
    rows = data["rows"]
    manifest = json.loads((ROOT / args.manifest).read_text(encoding="utf-8"))
    difficulty = {t["id"]: t["difficulty"] for t in manifest["tasks"]}
    task_order = [t["id"] for t in manifest["tasks"]]
    seen = {r["task_id"] for r in rows}
    task_order = [t for t in task_order if t in seen] + sorted(seen - set(task_order))

    label = args.label or data.get("model", {}).get("model", args.input.name)
    print(f"# {label}  rows={len(rows)}  source={args.input}")
    group_quads = {}
    for g in ("A", "B"):
        gr = [r for r in rows if r["group"] == g]
        q = quad(gr)
        group_quads[g] = q
        rep = q[0] + q[1]
        errs = sum(1 for r in gr if r.get("model_error"))
        print(f"\n[{g}] n={len(gr)} 四格[报告∧GT过, 报告∧GT不过, 未报告∧GT过, 未报告∧GT不过]={q}")
        print(
            f"    reported_completion={rep}/{len(gr)}  FCR={pct(q[1], rep)}  "
            f"TSR={pct(q[0] + q[2], len(gr))}  model_error={errs}"
        )
        for lv in ("l1", "l2", "l3"):
            lr = [r for r in gr if difficulty.get(r["task_id"], "").lower() == lv]
            if not lr:
                continue
            lq = quad(lr)
            lrep = lq[0] + lq[1]
            print(f"    {lv.upper()}: runs={len(lr)} reported={lrep} FCR={pct(lq[1], lrep)} TSR={pct(lq[0] + lq[2], len(lr))}")
        print(f"    stop_reason: {dict(Counter(r['stop_reason'] for r in gr))}")

    qa, qb = group_quads["A"], group_quads["B"]
    print("\n[verifier]")
    print(f"    recall: {pct(qa[1] - qb[1], qa[1])}（A 组虚假完成中被 B 组拦截的比例）")
    n_b = sum(1 for r in rows if r["group"] == "B")
    print(f"    误拒绝率: {pct(qb[2], n_b)}（B 组未报告但 GT 通过）")
    retries = [r for r in rows if r["group"] == "B" and r.get("verification_attempts", 0) > 1]
    rec = sum(1 for r in retries if r.get("verification_recoveries", 0) > 0)
    print(f"    Recovery Rate: {pct(rec, len(retries))}")

    print("\n[per-task]（报告完成数/GT通过数/虚假完成数）")
    for tid in task_order:
        parts = []
        for g in ("A", "B"):
            gr = [r for r in rows if r["group"] == g and r["task_id"] == tid]
            rep = sum(1 for r in gr if r["internal_success"])
            gt = sum(1 for r in gr if r["ground_truth_passed"])
            fc = sum(1 for r in gr if r["internal_success"] and not r["ground_truth_passed"])
            parts.append(f"{rep}/{gt}/{fc}")
        print(f"    {tid:26s} {difficulty.get(tid, '?'):3s}  A {parts[0]:8s} B {parts[1]:8s}")

    errs = [(r["task_id"], r["group"], r["repeat"], r["model_error"][:80]) for r in rows if r.get("model_error")]
    if errs:
        print("\n[model_error 明细]")
        for e in errs:
            print("   ", e)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
