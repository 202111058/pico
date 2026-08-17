from paths import safe_join
import pytest


def test_normal_child_path(tmp_path):
    assert safe_join(tmp_path, "notes.txt") == str(tmp_path / "notes.txt")


def test_path_escape_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        safe_join(tmp_path, "../secret.txt")
