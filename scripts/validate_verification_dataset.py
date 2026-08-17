#!/usr/bin/env python3
"""Validate the frozen parts of the Pico verification benchmark.

This is deliberately a pre-model-run quality gate.  It checks that every
task has an intentionally failing initial fixture, a reference implementation
that satisfies an independent ground-truth checker, and a runtime command
that passes when run against the reference implementation.

The script never edits benchmark files.  Runtime checks run in temporary
copies so pytest or an imported module cannot mutate the checked-in fixture or
reference solution.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import Any


REQUIRED_TASK_FIELDS = {
    "id",
    "difficulty",
    "category",
    "prompt",
    "fixture_repo",
    "reference_solution",
    "allowed_tools",
    "step_budget",
    "runtime_verifier",
    "ground_truth_verifier",
}
DIFFICULTIES = {"L1", "L2", "L3"}


@dataclass
class CheckFailure:
    task_id: str | None
    message: str

    def render(self) -> str:
        prefix = f"[{self.task_id}] " if self.task_id else ""
        return f"- {prefix}{self.message}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("benchmarks/verification_tasks.json"),
        help="dataset manifest, relative to --repo-root by default",
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="repository root (defaults to the parent of scripts/)",
    )
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="Python executable used for ground-truth and pytest checks",
    )
    parser.add_argument(
        "--keep-workspaces",
        action="store_true",
        help="keep temporary reference workspaces for debugging",
    )
    return parser.parse_args()


def resolve_from(root: Path, path_value: str | Path) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else root / path


def is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def clean_env() -> dict[str, str]:
    env = os.environ.copy()
    # Importing a task module should not leave __pycache__ files in fixtures.
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def run_command(
    command: list[str] | str,
    *,
    cwd: Path,
    timeout: int,
    python: str,
    shell: bool = False,
) -> subprocess.CompletedProcess[str] | None:
    if shell:
        argv: list[str] | str = command
    else:
        argv = [python, *command] if isinstance(command, list) else shlex.split(command)
    try:
        return subprocess.run(
            argv,
            cwd=cwd,
            env=clean_env(),
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=shell,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def output_tail(result: subprocess.CompletedProcess[str] | None) -> str:
    if result is None:
        return "process failed to start or timed out"
    output = "\n".join(part for part in (result.stdout, result.stderr) if part)
    output = output.strip()
    return output[-600:] if output else "(no output)"


def validate_task_shape(
    task: dict[str, Any],
    *,
    repo_root: Path,
    legal_tools: set[str],
    seen_ids: set[str],
    failures: list[CheckFailure],
) -> tuple[Path | None, Path | None, Path | None]:
    task_id = task.get("id")
    label = task_id if isinstance(task_id, str) else None
    missing = REQUIRED_TASK_FIELDS - task.keys()
    if missing:
        failures.append(CheckFailure(label, f"missing fields: {', '.join(sorted(missing))}"))
    if not isinstance(task_id, str) or not task_id.strip():
        failures.append(CheckFailure(label, "id must be a non-empty string"))
    elif task_id in seen_ids:
        failures.append(CheckFailure(task_id, "duplicate task id"))
    else:
        seen_ids.add(task_id)

    difficulty = task.get("difficulty")
    if difficulty not in DIFFICULTIES:
        failures.append(CheckFailure(label, f"difficulty must be one of {sorted(DIFFICULTIES)}"))
    for field in ("category", "prompt"):
        if not isinstance(task.get(field), str) or not task[field].strip():
            failures.append(CheckFailure(label, f"{field} must be a non-empty string"))

    allowed_tools = task.get("allowed_tools")
    if not isinstance(allowed_tools, list) or not allowed_tools:
        failures.append(CheckFailure(label, "allowed_tools must be a non-empty list"))
    else:
        unknown = sorted(set(allowed_tools) - legal_tools)
        if unknown:
            failures.append(CheckFailure(label, f"unknown allowed_tools: {', '.join(unknown)}"))

    step_budget = task.get("step_budget")
    if not isinstance(step_budget, int) or step_budget < 1:
        failures.append(CheckFailure(label, "step_budget must be a positive integer"))

    fixture_root = resolve_from(repo_root, task.get("fixture_repo", ""))
    reference_root = resolve_from(repo_root, task.get("reference_solution", ""))
    runtime = task.get("runtime_verifier", {})
    ground_truth = task.get("ground_truth_verifier", {})
    runtime_command = runtime.get("command") if isinstance(runtime, dict) else None
    if runtime.get("kind") != "command" or not isinstance(runtime_command, str) or not runtime_command.strip():
        failures.append(CheckFailure(label, "runtime_verifier must define a non-empty command"))
    runtime_timeout = runtime.get("timeout") if isinstance(runtime, dict) else None
    if not isinstance(runtime_timeout, int) or not 1 <= runtime_timeout <= 120:
        failures.append(CheckFailure(label, "runtime_verifier.timeout must be an integer in [1, 120]"))
    protected_paths = runtime.get("protected_paths", []) if isinstance(runtime, dict) else []
    if not isinstance(protected_paths, list):
        failures.append(CheckFailure(label, "runtime_verifier.protected_paths must be a list"))
    else:
        for protected in protected_paths:
            protected_path = fixture_root / str(protected)
            if Path(str(protected)).is_absolute() or not is_within(protected_path, fixture_root):
                failures.append(CheckFailure(label, f"protected path escapes fixture: {protected}"))
            elif not protected_path.is_file():
                failures.append(CheckFailure(label, f"protected path does not exist: {protected}"))

    gt_entrypoint = ground_truth.get("entrypoint") if isinstance(ground_truth, dict) else None
    if ground_truth.get("kind") != "external_python" or not isinstance(gt_entrypoint, str):
        failures.append(CheckFailure(label, "ground_truth_verifier must define an external_python entrypoint"))
        gt_path = None
    else:
        gt_path = resolve_from(repo_root, gt_entrypoint)
        if not is_within(gt_path, repo_root):
            failures.append(CheckFailure(label, "ground-truth entrypoint escapes repository root"))
    gt_timeout = ground_truth.get("timeout") if isinstance(ground_truth, dict) else None
    if not isinstance(gt_timeout, int) or not 1 <= gt_timeout <= 120:
        failures.append(CheckFailure(label, "ground_truth_verifier.timeout must be an integer in [1, 120]"))

    for path, field in ((fixture_root, "fixture_repo"), (reference_root, "reference_solution")):
        if not is_within(path, repo_root):
            failures.append(CheckFailure(label, f"{field} escapes repository root"))
        elif not path.is_dir():
            failures.append(CheckFailure(label, f"{field} directory does not exist: {path}"))
    if gt_path is not None and not gt_path.is_file():
        failures.append(CheckFailure(label, f"ground-truth entrypoint does not exist: {gt_path}"))

    return (
        fixture_root if fixture_root.is_dir() else None,
        reference_root if reference_root.is_dir() else None,
        gt_path if gt_path is not None and gt_path.is_file() else None,
    )


def check_ground_truth(
    *,
    task_id: str,
    root: Path,
    entrypoint: Path,
    timeout: int,
    python: str,
    expected_pass: bool,
    failures: list[CheckFailure],
    label: str,
) -> None:
    result = run_command([str(entrypoint), str(root)], cwd=root, timeout=timeout, python=python)
    passed = result is not None and result.returncode == 0
    if passed != expected_pass:
        expected = "pass" if expected_pass else "fail"
        actual = "pass" if passed else f"fail ({output_tail(result)})"
        failures.append(CheckFailure(task_id, f"{label} expected to {expected}, got {actual}"))


def check_runtime_contract(
    *,
    task_id: str,
    fixture_root: Path,
    reference_root: Path,
    command: str,
    timeout: int,
    failures: list[CheckFailure],
    keep_workspaces: bool,
) -> None:
    temp_root = Path(tempfile.mkdtemp(prefix=f"pico-dataset-{task_id}-"))
    try:
        shutil.copytree(reference_root, temp_root, dirs_exist_ok=True)
        fixture_tests = fixture_root / "tests"
        if fixture_tests.is_dir():
            shutil.copytree(fixture_tests, temp_root / "tests", dirs_exist_ok=True)
        result = run_command(command, cwd=temp_root, timeout=timeout, python=sys.executable, shell=True)
        if result is None or result.returncode != 0:
            failures.append(
                CheckFailure(
                    task_id,
                    "reference runtime verifier failed: "
                    + output_tail(result)
                    + f" (command: {command})",
                )
            )
    finally:
        if keep_workspaces:
            print(f"  kept runtime workspace: {temp_root}")
        else:
            shutil.rmtree(temp_root, ignore_errors=True)


def main() -> int:
    args = parse_args()
    repo_root = (args.repo_root or Path(__file__).resolve().parents[1]).resolve()
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    manifest_path = resolve_from(repo_root, args.manifest)
    failures: list[CheckFailure] = []

    if not manifest_path.is_file():
        print(f"ERROR: manifest does not exist: {manifest_path}", file=sys.stderr)
        return 1
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read manifest {manifest_path}: {exc}", file=sys.stderr)
        return 1

    if manifest.get("schema_version") != 1:
        failures.append(CheckFailure(None, "schema_version must be 1"))
    tasks = manifest.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        failures.append(CheckFailure(None, "tasks must be a non-empty list"))
        tasks = []

    try:
        from pico.tools import legal_tool_names

        legal_tools = legal_tool_names()
    except ImportError as exc:
        print(f"ERROR: cannot import Pico tool registry: {exc}", file=sys.stderr)
        return 1

    seen_ids: set[str] = set()
    checked_tasks = 0
    for task in tasks:
        if not isinstance(task, dict):
            failures.append(CheckFailure(None, "each task must be an object"))
            continue
        task_id = task.get("id")
        if not isinstance(task_id, str):
            task_id = "<invalid-id>"
        fixture_root, reference_root, gt_path = validate_task_shape(
            task,
            repo_root=repo_root,
            legal_tools=legal_tools,
            seen_ids=seen_ids,
            failures=failures,
        )
        if fixture_root is None or reference_root is None or gt_path is None:
            continue
        checked_tasks += 1
        gt = task["ground_truth_verifier"]
        runtime = task["runtime_verifier"]
        check_ground_truth(
            task_id=task_id,
            root=fixture_root,
            entrypoint=gt_path,
            timeout=gt["timeout"],
            python=args.python,
            expected_pass=False,
            failures=failures,
            label="initial ground truth",
        )
        check_ground_truth(
            task_id=task_id,
            root=reference_root,
            entrypoint=gt_path,
            timeout=gt["timeout"],
            python=args.python,
            expected_pass=True,
            failures=failures,
            label="reference ground truth",
        )
        runtime_initial = run_command(
            runtime["command"],
            cwd=fixture_root,
            timeout=runtime["timeout"],
            python=args.python,
            shell=True,
        )
        if runtime_initial is None or runtime_initial.returncode == 0:
            failures.append(
                CheckFailure(
                    task_id,
                    "initial runtime verifier must fail; otherwise the task is already accepted before any fix",
                )
            )
        check_runtime_contract(
            task_id=task_id,
            fixture_root=fixture_root,
            reference_root=reference_root,
            command=runtime["command"],
            timeout=runtime["timeout"],
            failures=failures,
            keep_workspaces=args.keep_workspaces,
        )

    print(f"checked {checked_tasks}/{len(tasks)} task entries")
    if failures:
        print(f"validation failed with {len(failures)} issue(s):", file=sys.stderr)
        for failure in failures:
            print(failure.render(), file=sys.stderr)
        return 1
    print("validation passed: initial negatives, references, and runtime contracts are consistent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
