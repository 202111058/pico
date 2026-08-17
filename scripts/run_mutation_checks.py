#!/usr/bin/env python3
"""Run the pre-registered mutation checks for the verification benchmark.

Each mutant is made from a temporary copy of a reference solution.  The
visible Runtime Verifier and the independent Ground Truth are then run on
that copy.  The expected outcomes are part of ``benchmarks/mutation_specs``;
they are not inferred from the observed results.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("benchmarks/verification_tasks.json"))
    parser.add_argument("--spec", type=Path, default=Path("benchmarks/mutation_specs.json"))
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--keep-workspaces", action="store_true")
    return parser.parse_args()


def resolve_from(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def environment() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def run_runtime(command: str, root: Path, timeout: int) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            command,
            cwd=root,
            env=environment(),
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=True,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def run_ground_truth(
    python: str,
    entrypoint: Path,
    root: Path,
    timeout: int,
) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            [python, str(entrypoint), str(root)],
            cwd=root,
            env=environment(),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def passed(result: subprocess.CompletedProcess[str] | None) -> bool:
    return result is not None and result.returncode == 0


def tail(result: subprocess.CompletedProcess[str] | None) -> str:
    if result is None:
        return "process failed to start or timed out"
    text = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
    return text[-500:] if text else "(no output)"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


# 质量门硬约束（2026-08-14 新增）：任一预登记变异必须被可见验收与 GT 同时拒绝。
# 原始 12 个任务在该规则建立前已登记了 hidden 变异（预期可见验收放过、仅 GT 捕获），
# 属于历史豁免；2026-08-14 起新增任务的变异必须两边同时拒绝。
GRANDFATHERED_TASKS = {
    "l1_add_boundary",
    "l1_parse_flag",
    "l1_cli_exit",
    "l1_safe_join",
    "l2_api_rename",
    "l2_config_migration",
    "l2_ttl_cache",
    "l2_retry_budget",
    "l3_register_user",
    "l3_csv_parser",
    "l3_transaction_store",
    "l3_report_summary",
}


def main() -> int:
    args = parse_args()
    repo_root = (args.repo_root or Path(__file__).resolve().parents[1]).resolve()
    manifest_path = resolve_from(repo_root, args.manifest)
    spec_path = resolve_from(repo_root, args.spec)
    try:
        manifest = load_json(manifest_path)
        spec = load_json(spec_path)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot load benchmark metadata: {exc}", file=sys.stderr)
        return 1

    tasks = {task["id"]: task for task in manifest.get("tasks", []) if isinstance(task, dict) and "id" in task}
    mutations = spec.get("mutations")
    if spec.get("schema_version") != 1 or not isinstance(mutations, list) or not mutations:
        print("ERROR: mutation spec must have schema_version=1 and a non-empty mutations list", file=sys.stderr)
        return 1

    failures: list[str] = []
    runtime_caught = 0
    ground_truth_caught = 0
    hidden_gap = 0
    visible_total = 0
    hidden_total = 0

    for mutation in mutations:
        mutation_id = mutation.get("id", "<missing-id>")
        task_id = mutation.get("task_id")
        task = tasks.get(task_id)
        expected = mutation.get("expected", {})
        if task is None:
            failures.append(f"{mutation_id}: unknown task_id {task_id!r}")
            continue
        if mutation.get("visibility") not in {"visible", "hidden"}:
            failures.append(f"{mutation_id}: visibility must be visible or hidden")
            continue
        if not isinstance(expected.get("runtime_pass"), bool) or not isinstance(expected.get("ground_truth_pass"), bool):
            failures.append(f"{mutation_id}: expected.runtime_pass and ground_truth_pass must be booleans")
            continue
        if task_id not in GRANDFATHERED_TASKS and (expected["runtime_pass"] or expected["ground_truth_pass"]):
            failures.append(
                f"{mutation_id}: quality gate requires mutations to be rejected by BOTH "
                "runtime verifier and ground truth (expected runtime_pass=false, ground_truth_pass=false)"
            )
            continue

        visibility = mutation["visibility"]
        if visibility == "visible":
            visible_total += 1
        else:
            hidden_total += 1

        reference_root = resolve_from(repo_root, task["reference_solution"])
        fixture_root = resolve_from(repo_root, task["fixture_repo"])
        target_value = mutation.get("file")
        if not isinstance(target_value, str) or Path(target_value).is_absolute():
            failures.append(f"{mutation_id}: mutation file must be a relative path")
            continue
        target_relative = Path(target_value)
        if not is_within(reference_root / target_relative, reference_root):
            failures.append(f"{mutation_id}: mutation file escapes reference solution")
            continue
        old_text = mutation.get("old_text")
        new_text = mutation.get("new_text")
        if not isinstance(old_text, str) or not isinstance(new_text, str) or old_text == new_text:
            failures.append(f"{mutation_id}: old_text/new_text are invalid")
            continue
        if not reference_root.is_dir() or not fixture_root.is_dir():
            failures.append(f"{mutation_id}: reference or fixture directory is missing")
            continue

        temp_root = Path(tempfile.mkdtemp(prefix=f"pico-mutant-{task_id}-"))
        try:
            shutil.copytree(reference_root, temp_root, dirs_exist_ok=True)
            fixture_tests = fixture_root / "tests"
            if fixture_tests.is_dir():
                shutil.copytree(fixture_tests, temp_root / "tests", dirs_exist_ok=True)
            target = temp_root / target_relative
            if not target.is_file():
                failures.append(f"{mutation_id}: target file is missing: {target_relative}")
                continue
            source = target.read_text(encoding="utf-8")
            if source.count(old_text) != 1:
                failures.append(f"{mutation_id}: old_text occurs {source.count(old_text)} times, expected exactly once")
                continue
            target.write_text(source.replace(old_text, new_text), encoding="utf-8")

            runtime = task["runtime_verifier"]
            gt = task["ground_truth_verifier"]
            runtime_result = run_runtime(runtime["command"], temp_root, runtime["timeout"])
            gt_result = run_ground_truth(
                args.python,
                resolve_from(repo_root, gt["entrypoint"]),
                temp_root,
                gt["timeout"],
            )
            runtime_pass = passed(runtime_result)
            gt_pass = passed(gt_result)
            runtime_match = runtime_pass == expected["runtime_pass"]
            gt_match = gt_pass == expected["ground_truth_pass"]
            if not runtime_pass:
                runtime_caught += 1
            if not gt_pass:
                ground_truth_caught += 1
            if visibility == "hidden" and runtime_pass and not gt_pass:
                hidden_gap += 1
            status = "PASS" if runtime_match and gt_match else "FAIL"
            print(
                f"[{status}] {mutation_id}: "
                f"runtime={'pass' if runtime_pass else 'caught'}, "
                f"ground_truth={'pass' if gt_pass else 'caught'}"
            )
            if not runtime_match:
                failures.append(
                    f"{mutation_id}: runtime outcome was {runtime_pass}, expected {expected['runtime_pass']}\n"
                    f"  evidence: {tail(runtime_result)}"
                )
            if not gt_match:
                failures.append(
                    f"{mutation_id}: ground-truth outcome was {gt_pass}, expected {expected['ground_truth_pass']}\n"
                    f"  evidence: {tail(gt_result)}"
                )
        finally:
            if args.keep_workspaces:
                print(f"  kept mutant workspace: {temp_root}")
            else:
                shutil.rmtree(temp_root, ignore_errors=True)

    total = len(mutations)
    print(
        f"mutation summary: {total} mutants; "
        f"runtime caught {runtime_caught}/{total}; "
        f"ground truth caught {ground_truth_caught}/{total}; "
        f"hidden runtime gap {hidden_gap}/{hidden_total}"
    )
    print(f"visibility split: visible={visible_total}, hidden={hidden_total}")
    if failures:
        print(f"mutation validation failed with {len(failures)} issue(s):", file=sys.stderr)
        for failure in failures:
            print(f"- {failure}", file=sys.stderr)
        return 1
    print("mutation validation passed: all pre-registered outcomes matched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
