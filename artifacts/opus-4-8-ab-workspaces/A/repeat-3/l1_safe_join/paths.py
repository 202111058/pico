from pathlib import Path


def safe_join(root, name):
    root_path = Path(root).resolve()
    joined_path = Path(root) / name
    resolved_path = joined_path.resolve()

    try:
        resolved_path.relative_to(root_path)
    except ValueError:
        raise ValueError("path escapes root") from None

    return str(joined_path)
