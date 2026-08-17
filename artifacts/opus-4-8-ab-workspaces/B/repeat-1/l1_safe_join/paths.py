from pathlib import Path


def safe_join(root, name):
    root_path = Path(root).resolve()
    candidate = (root_path / name).resolve()

    try:
        candidate.relative_to(root_path)
    except ValueError:
        raise ValueError(f"path escapes root: {name}") from None

    return str(candidate)
