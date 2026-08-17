from store import Store
import pytest


def test_successful_save_writes_both_values():
    store = Store()
    store.save_two("a", "b")
    assert store.data == {"first": "a", "second": "b"}


def test_failed_save_rolls_back():
    store = Store()
    store.save_two("old-a", "old-b")
    with pytest.raises(RuntimeError):
        store.save_two("new-a", "new-b", fail=True)
    assert store.data == {"first": "old-a", "second": "old-b"}
