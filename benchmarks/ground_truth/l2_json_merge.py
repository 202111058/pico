import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from merger import merge_json  # noqa: E402

# 简单合并
result = merge_json({"a": 1}, {"b": 2})
assert result == {"a": 1, "b": 2}

# 嵌套字段保留
result = merge_json(
    {"config": {"timeout": 30, "retries": 3}},
    {"config": {"timeout": 60}}
)
assert result["config"]["timeout"] == 60
assert result["config"]["retries"] == 3  # 不应丢失

# 深度嵌套
result = merge_json(
    {"a": {"b": {"c": 1, "d": 2}}},
    {"a": {"b": {"c": 10}}}
)
assert result["a"]["b"]["c"] == 10
assert result["a"]["b"]["d"] == 2
