import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from parser import parse_line  # noqa: E402


assert parse_line('a,"b,c","d""e"') == ["a", "b,c", 'd"e']
