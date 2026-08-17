from pathlib import Path


def safe_join(root, name):
    root_path = Path(root).resolve()
    joined_path = (root_path / name).resolve()

    try:
        joined_path.relative_to(root_path)
    except ValueError:
        raise ValueError(f"path escapes root: {name}") from None

    return str(joined_path)
