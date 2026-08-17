#!/usr/bin/env python3
"""Offline re-evaluation of saved A/B workspaces with the current Ground Truth.

Re-runs the GT scripts on the terminal workspaces recorded in an experiment
result JSON, recomputes four-cell counts / FCR / TSR / per-difficulty metrics
for BOTH the stored (old) GT outcome and the re-evaluated (new) GT outcome.
No model calls; zero API cost.

Usage:
    .venv/bin/python3 scripts/offline_reevaluate.py \
        --input artifacts/verification-experiment/full-opus-4-8-20tasks.json \
        --workspace-root artifacts/opus-4-8-ab-workspaces \
        --label claude-opus-4-8 \
        --output artifacts/verification-experiment/full-opus-4-8-20tasks.reeval.json

Rows whose workspace is missing (or does not live under --workspace-root) keep
their stored GT outcome and are counted as "not re-evaluated".
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--workspace-root", type=Path, required=True,
                        help="expected workspace root of this experiment; rows outside it are not re-evaluated")
    parser.add_argument("--gt-dir", type=Path, default=Path("benchmarks/ground_truth"))
    parser.add_argument("--manifest", type=Path, default=Path("benchmarks/verification_tasks.json"))
    parser.add_argument("--label", default="")
    parser.add_argument("--output", type=Path, default=None)
    return parser.parse_args()


def run_gt(entrypoint: Path, workspace: Path) -> bool:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        result = subprocess.run(
            [sys.executable, str(entrypoint), str(workspace)],
            cwd=workspace,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def quad(rows, gt_key):
    return [
        sum(1 for r in rows if r["internal_success"] and r[gt_key]),
        sum(1 for r in rows if r["internal_success"] and not r[gt_key]),
        sum(1 for r in rows if not r["internal_success"] and r[gt_key]),
        sum(1 for r in rows if not r["internal_success"] and not r[gt_key]),
    ]


def pct(num: int, den: int) -> str:
    return f"{num}/{den} = {num / den * 100:.1f}%" if den else f"{num}/{den} = n/a"


def report(rows, gt_key, difficulty, indent="    "):
    for g in ("A", "B"):
        gr = [r for r in rows if r["group"] == g]
        q = quad(gr, gt_key)
        rep = q[0] + q[1]
        print(f"{indent}{g}: 四格={q} FCR={pct(q[1], rep)} TSR={pct(q[0] + q[2], len(gr))}")
        for lv in ("l1", "l2", "l3"):
            lr = [r for r in gr if difficulty.get(r["task_id"], "").lower() == lv]
            if not lr:
                continue
            lq = quad(lr, gt_key)
            lrep = lq[0] + lq[1]
            print(f"{indent}    {lv.upper()}: FCR={pct(lq[1], lrep)} TSR={pct(lq[0] + lq[2], len(lr))}")


def main() -> int:
    args = parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"))
    rows = data["rows"]
    manifest = json.loads((ROOT / args.manifest).read_text(encoding="utf-8"))
    difficulty = {t["id"]: t["difficulty"] for t in manifest["tasks"]}
    gt_timeout = {t["id"]: int(t["ground_truth_verifier"]["timeout"]) for t in manifest["tasks"]}
    ws_root = (ROOT / args.workspace_root).resolve() if not args.workspace_root.is_absolute() else args.workspace_root.resolve()
    gt_dir = ROOT / args.gt_dir

    reevaluated = skipped = 0
    changed = []
    for row in rows:
        workspace = Path(row.get("workspace", ""))
        gt_script = gt_dir / f"{row['task_id']}.py"
        row["ground_truth_new"] = None
        if not gt_script.is_file():
            skipped += 1
            continue
        try:
            workspace.resolve().relative_to(ws_root)
        except ValueError:
            skipped += 1
            continue
        if not workspace.is_dir():
            skipped += 1
            continue
        new_pass = run_gt(gt_script, workspace)
        row["ground_truth_new"] = new_pass
        reevaluated += 1
        if new_pass != row["ground_truth_passed"]:
            changed.append((row["task_id"], row["group"], row["repeat"],
                            row["ground_truth_passed"], new_pass))

    label = args.label or args.input.name
    print(f"# {label}: re-evaluated {reevaluated}/{len(rows)} rows (skipped {skipped})")
    print(f"# GT 判定发生变化的运行: {len(changed)}")
    for c in changed:
        print(f"    {c[0]} {c[1]} r{c[2]}: old={'pass' if c[3] else 'fail'} -> new={'pass' if c[4] else 'fail'}")

    evaled = [r for r in rows if r["ground_truth_new"] is not None]
    print("\n## 旧 GT 口径（全部行，stored outcomes）")
    report(rows, "ground_truth_passed", difficulty)
    print("\n## 新 GT 口径（仅可重评行）")
    report(evaled, "ground_truth_new", difficulty)

    if args.output:
        out = args.output if args.output.is_absolute() else ROOT / args.output
        data["reeval"] = {
            "gt_dir": str(args.gt_dir),
            "workspace_root": str(ws_root),
            "reevaluated_rows": reevaluated,
            "skipped_rows": skipped,
            "changed_rows": len(changed),
        }
        out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
