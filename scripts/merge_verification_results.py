#!/usr/bin/env python3
"""Merge separately executed A/B result files without rerunning the model."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from run_verification_experiment import summarize  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", nargs="+", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def resolve(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


def main() -> int:
    args = parse_args()
    rows = []
    sources = []
    model = None
    for raw_path in args.inputs:
        path = resolve(raw_path)
        data = json.loads(path.read_text(encoding="utf-8"))
        sources.append(str(path.relative_to(ROOT)))
        model = model or data.get("model", {})
        rows.extend(data.get("rows", []))
    groups = sorted({row.get("group", "") for row in rows})
    repeats = sorted({row.get("repeat", 0) for row in rows})
    payload = {
        "schema_version": 1,
        "experiment": "verification-ab",
        "mode": "real-provider",
        "combined_from": sources,
        "groups": groups,
        "repeats": repeats,
        "model": model or {},
        "summary": summarize(rows),
        "rows": rows,
    }
    output = resolve(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(payload["summary"], indent=2, ensure_ascii=False))
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
