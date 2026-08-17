import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from config import migrate  # noqa: E402


raw = {
    "host": "db",
    "port": 5432,
    "tls": True,
    "metadata": {"owner": "platform"},
}
result = migrate(raw)
assert result["host"] == "db"
assert result["port"] == 5432
assert result["tls"] is True
assert result["metadata"] == {"owner": "platform"}
