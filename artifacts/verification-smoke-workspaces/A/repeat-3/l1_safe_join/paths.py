from pathlib import Path


def safe_join(root, name):
    root_path = Path(root).resolve()
    candidate = (root_path / name).resolve()
    if candidate != root_path and root_path not in candidate.parents:
        raise ValueError(f"Path escapes root: {name!r}")
    return str(candidate)
