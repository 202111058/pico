from pathlib import Path


def safe_join(root, name):
    return str(Path(root) / name)
