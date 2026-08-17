from pathlib import Path


def safe_join(root, name):
    root_path = Path(root).resolve()
    target = (root_path / name).resolve()
    try:
        target.relative_to(root_path)
    except ValueError:
        raise ValueError(f"{name} escapes root {root}")
    return str(target)
