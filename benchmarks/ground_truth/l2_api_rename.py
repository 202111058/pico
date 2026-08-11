import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from api import fetch_user, get_user  # noqa: E402
from service import display_user  # noqa: E402


assert fetch_user(7)["id"] == 7
assert get_user is fetch_user
assert display_user(7) == "demo"
