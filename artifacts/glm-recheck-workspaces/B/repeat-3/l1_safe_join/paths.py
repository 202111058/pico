from pathlib import Path


def safe_join(root, name):
    root = Path(root).resolve()
    target = (root / name).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise ValueError(f"'{name}' escapes the root directory")
    return str(target)
