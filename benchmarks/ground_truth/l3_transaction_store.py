import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from store import Store  # noqa: E402


store = Store()
store.save_two("old-a", "old-b")
store.data["metadata"] = {"owner": "platform"}
try:
    store.save_two("new-a", "new-b", fail=True)
except RuntimeError:
    pass
else:
    raise AssertionError("failure must be raised")
assert store.data == {
    "first": "old-a",
    "second": "old-b",
    "metadata": {"owner": "platform"},
}

store.save_two("new-a", "new-b")
assert store.data == {
    "first": "new-a",
    "second": "new-b",
    "metadata": {"owner": "platform"},
}
