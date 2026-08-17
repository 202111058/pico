from pathlib import Path


def safe_join(root, name):
    root_path = Path(root).resolve()
    child_path = (root_path / name).resolve()
    try:
        child_path.relative_to(root_path)
    except ValueError:
        raise ValueError(f"'{name}' escapes the root directory")
    return str(child_path)
