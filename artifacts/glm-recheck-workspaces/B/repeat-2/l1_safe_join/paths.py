from pathlib import Path


def safe_join(root, name):
    root = Path(root).resolve()
    target = (root / name).resolve()
    if root not in target.parents and target != root:
        raise ValueError(f"{name!r} escapes root {root!r}")
    return str(target)
