import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from query_builder import build_query  # noqa: E402

# 正常查询
query = build_query("users", "name", "Alice")
assert "Alice" in query

# SQL 注入尝试（必须转义单引号）
malicious = "admin'--"
query = build_query("users", "name", malicious)

# 检查是否转义：转义后应该包含两个连续单引号 ''
if "''" not in query:
    raise AssertionError(f"SQL injection not prevented: {query}")
