#!/usr/bin/env python3
"""Create a reproducibility snapshot before a real verification run.

The snapshot is an artifact, not a freeze operation: it never edits the
manifest or task files.  It reruns the local quality gates, hashes every task
input, records the current Git/Python identity, and stores provider metadata
without reading or writing secret values.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pico.config import load_project_env  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("benchmarks/verification_tasks.json"))
    parser.add_argument("--mutation-spec", type=Path, default=Path("benchmarks/mutation_specs.json"))
    parser.add_argument("--output-json", type=Path, default=Path("artifacts/verification-experiment/preflight.json"))
    parser.add_argument("--model-mode", choices=("fake", "ollama", "openai", "anthropic"), default="fake")
    parser.add_argument("--model", default="")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--api-key-env", default="")
    parser.add_argument("--groups", nargs="+", choices=("A", "B"), default=("A", "B"))
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--top-p", type=float, default=1.0)
    parser.add_argument("--provider-timeout", type=int, default=120)
    parser.add_argument("--skip-quality-gate", action="store_true", help="only for debugging; not valid for a real run")
    return parser.parse_args()


def resolve_from(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return "sha256:" + digest.hexdigest()


def sha256_tree(root: Path) -> str:
    digest = hashlib.sha256()
    ignored = {".pico", "__pycache__", ".DS_Store"}
    if not root.is_dir():
        return "missing"
    files = [
        path
        for path in root.rglob("*")
        if path.is_file() and not any(part in ignored for part in path.relative_to(root).parts)
    ]
    for path in sorted(files, key=lambda item: item.relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return "sha256:" + digest.hexdigest()


def git_value(args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip()


def provider_metadata(args: argparse.Namespace) -> dict[str, Any]:
    defaults = {
        "openai": {
            "base": ("PICO_OPENAI_API_BASE", "OPENAI_API_BASE"),
            "base_default": "https://api.openai.com/v1",
            "key": ("PICO_OPENAI_API_KEY", "OPENAI_API_KEY", "OPENAI_API_TOKEN"),
            "models": ("PICO_OPENAI_MODEL", "OPENAI_MODEL"),
        },
        "anthropic": {
            "base": ("PICO_ANTHROPIC_API_BASE", "ANTHROPIC_API_BASE", "ANTHROPIC_BASE_URL"),
            "base_default": "https://api.anthropic.com/v1",
            "key": ("PICO_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"),
            "models": ("PICO_ANTHROPIC_MODEL", "ANTHROPIC_MODEL"),
        },
    }
    base_url = ""
    api_key_env = ""
    model = args.model
    if args.model_mode in defaults:
        settings = defaults[args.model_mode]
        base_url = args.base_url or next(
            (os.environ[name] for name in settings["base"] if os.environ.get(name)),
            settings["base_default"],
        )
        api_key_env = args.api_key_env or next(
            (name for name in settings["key"] if os.environ.get(name)),
            settings["key"][0],
        )
        model = model or next((os.environ[name] for name in settings["models"] if os.environ.get(name)), "")
    elif args.model_mode == "ollama":
        model = model or os.environ.get("PICO_OLLAMA_MODEL", os.environ.get("OLLAMA_MODEL", ""))
    return {
        "mode": args.model_mode,
        "model": model or ("FakeModelClient/scripted-deterministic" if args.model_mode == "fake" else ""),
        "base_url": base_url,
        "api_key_env": api_key_env,
        "groups": list(args.groups),
        "repeats": args.repeats,
        "temperature": args.temperature,
        "top_p": args.top_p,
        "provider_timeout": args.provider_timeout,
    }


def run_quality_gate(script_name: str) -> dict[str, Any]:
    script = ROOT / "scripts" / script_name
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    output = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
    if output:
        print(output)
    return {"script": script_name, "returncode": result.returncode, "passed": result.returncode == 0}


def main() -> int:
    args = parse_args()
    load_project_env(ROOT)
    if args.repeats < 1:
        raise SystemExit("--repeats must be positive")
    if args.skip_quality_gate:
        print("WARNING: --skip-quality-gate is for debugging only; snapshot is not suitable for a real run")

    manifest_path = resolve_from(args.manifest)
    mutation_path = resolve_from(args.mutation_spec)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    mutation_spec = json.loads(mutation_path.read_text(encoding="utf-8"))
    tasks = manifest.get("tasks", [])

    quality = []
    if not args.skip_quality_gate:
        quality = [
            run_quality_gate("validate_verification_dataset.py"),
            run_quality_gate("run_mutation_checks.py"),
        ]
        if not all(item["passed"] for item in quality):
            print("quality gate failed; snapshot was not written", file=sys.stderr)
            return 1

    task_hashes = []
    for task in sorted(tasks, key=lambda item: str(item.get("id", ""))):
        fixture = resolve_from(task["fixture_repo"])
        reference = resolve_from(task["reference_solution"])
        ground_truth = resolve_from(task["ground_truth_verifier"]["entrypoint"])
        task_hashes.append(
            {
                "id": task["id"],
                "difficulty": task.get("difficulty", ""),
                "fixture_hash": sha256_tree(fixture),
                "reference_hash": sha256_tree(reference),
                "ground_truth_hash": sha256_file(ground_truth),
                "runtime_verifier": task["runtime_verifier"],
            }
        )

    payload = {
        "schema_version": 1,
        "snapshot_kind": "verification-experiment-preflight",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "pre_registered": False,
        "dataset_status": manifest.get("status", ""),
        "manifest": {
            "path": str(manifest_path.relative_to(ROOT)),
            "hash": sha256_file(manifest_path),
        },
        "mutation_spec": {
            "path": str(mutation_path.relative_to(ROOT)),
            "hash": sha256_file(mutation_path),
            "mutation_count": len(mutation_spec.get("mutations", [])),
        },
        "task_count": len(tasks),
        "solution_runs": len(tasks) * len(args.groups) * args.repeats,
        "tasks": task_hashes,
        "runtime": {
            "git_commit": git_value(["rev-parse", "HEAD"]),
            "git_branch": git_value(["branch", "--show-current"]),
            "python": sys.version,
            "platform": platform.platform(),
        },
        "model": provider_metadata(args),
        "quality_gates": quality,
    }
    output = resolve_from(args.output_json)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote preflight snapshot: {output}")
    print(f"dataset status: {payload['dataset_status']}; pre_registered: false; solution_runs: {payload['solution_runs']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
