from pathlib import Path


def safe_join(root, name):
    root_path = Path(root).absolute()
    candidate = root_path / name
    resolved_root = root_path.resolve()
    resolved_candidate = candidate.resolve()
    try:
        resolved_candidate.relative_to(resolved_root)
    except ValueError as error:
        raise ValueError("path escapes root") from error
    return str(candidate)
