import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from user_service import register  # noqa: E402


users = [{"email": "alice@example.com"}]
assert register(users, {"email": " Alice@Example.com "}) is False
assert users == [{"email": "alice@example.com"}]
assert register(users, {"email": "bob@example.com"}) is True
