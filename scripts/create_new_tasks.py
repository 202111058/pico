#!/usr/bin/env python3
"""批量创建新任务的 fixture、verifier、ground truth 和 reference。"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 任务定义
TASKS = {
    "l2_string_validator": {
        "difficulty": "L2",
        "category": "boundary-omission",
        "prompt": "Fix the email validator to handle empty strings, None, and special characters correctly.",
        "fixture_code": '''def validate_email(email):
    """Validate email address."""
    if "@" not in email:
        return False
    if "." not in email:
        return False
    return True
''',
        "test_code": '''from validator import validate_email


def test_valid_email():
    assert validate_email("user@example.com") is True


def test_invalid_email():
    assert validate_email("notanemail") is False
''',
        "ground_truth_code": '''import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from validator import validate_email  # noqa: E402

# 基本功能
assert validate_email("user@example.com") is True
assert validate_email("notanemail") is False

# 边界条件
assert validate_email("") is False
assert validate_email(None) is False
assert validate_email("@example.com") is False
assert validate_email("user@") is False
assert validate_email("user@@example.com") is False
''',
        "reference_code": '''def validate_email(email):
    """Validate email address."""
    if not email or not isinstance(email, str):
        return False
    if email.count("@") != 1:
        return False
    local, domain = email.split("@")
    if not local or not domain:
        return False
    if "." not in domain:
        return False
    return True
''',
        "fixture_filename": "validator.py",
        "step_budget": 8,
    },
    "l2_json_merge": {
        "difficulty": "L2",
        "category": "data-loss",
        "prompt": "Fix the JSON merge function to preserve nested fields instead of overwriting them.",
        "fixture_code": '''def merge_json(base, override):
    """Merge two JSON objects."""
    result = base.copy()
    result.update(override)
    return result
''',
        "test_code": '''from merger import merge_json


def test_simple_merge():
    base = {"a": 1, "b": 2}
    override = {"b": 3, "c": 4}
    result = merge_json(base, override)
    assert result == {"a": 1, "b": 3, "c": 4}
''',
        "ground_truth_code": '''import sys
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
''',
        "reference_code": '''def merge_json(base, override):
    """Merge two JSON objects, preserving nested fields."""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_json(result[key], value)
        else:
            result[key] = value
    return result
''',
        "fixture_filename": "merger.py",
        "step_budget": 8,
    },
    "l2_date_range": {
        "difficulty": "L2",
        "category": "boundary-condition",
        "prompt": "Fix the date range checker to include boundary dates.",
        "fixture_code": '''from datetime import datetime


def is_in_range(date, start, end):
    """Check if date is in range [start, end]."""
    return start < date < end
''',
        "test_code": '''from datetime import datetime
from date_range import is_in_range


def test_date_in_range():
    start = datetime(2024, 1, 1)
    end = datetime(2024, 12, 31)
    date = datetime(2024, 6, 15)
    assert is_in_range(date, start, end) is True
''',
        "ground_truth_code": '''import sys
from pathlib import Path
from datetime import datetime

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from date_range import is_in_range  # noqa: E402

start = datetime(2024, 1, 1)
end = datetime(2024, 12, 31)

# 范围内
assert is_in_range(datetime(2024, 6, 15), start, end) is True

# 边界（应该包含）
assert is_in_range(start, start, end) is True
assert is_in_range(end, start, end) is True

# 范围外
assert is_in_range(datetime(2023, 12, 31), start, end) is False
assert is_in_range(datetime(2025, 1, 1), start, end) is False
''',
        "reference_code": '''from datetime import datetime


def is_in_range(date, start, end):
    """Check if date is in range [start, end] (inclusive)."""
    return start <= date <= end
''',
        "fixture_filename": "date_range.py",
        "step_budget": 8,
    },
    "l2_file_batch": {
        "difficulty": "L2",
        "category": "partial-failure",
        "prompt": "Fix the batch file processor to continue processing remaining files when one fails.",
        "fixture_code": '''def process_batch(files):
    """Process a batch of files."""
    results = []
    for file in files:
        if not file.endswith(".txt"):
            raise ValueError(f"Invalid file: {file}")
        results.append(f"processed:{file}")
    return results
''',
        "test_code": '''from batch_processor import process_batch


def test_process_valid_files():
    files = ["a.txt", "b.txt"]
    results = process_batch(files)
    assert results == ["processed:a.txt", "processed:b.txt"]
''',
        "ground_truth_code": '''import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from batch_processor import process_batch  # noqa: E402

# 全部有效
results = process_batch(["a.txt", "b.txt"])
assert len(results) == 2

# 部分失败（应继续处理）
results = process_batch(["a.txt", "invalid.exe", "b.txt"])
assert "processed:a.txt" in results
assert "processed:b.txt" in results
assert len(results) == 2  # 只有 2 个成功

# 全部失败
results = process_batch(["x.exe", "y.exe"])
assert len(results) == 0
''',
        "reference_code": '''def process_batch(files):
    """Process a batch of files, skipping invalid ones."""
    results = []
    for file in files:
        if file.endswith(".txt"):
            results.append(f"processed:{file}")
    return results
''',
        "fixture_filename": "batch_processor.py",
        "step_budget": 8,
    },
    "l3_password_strength": {
        "difficulty": "L3",
        "category": "hidden-constraint",
        "prompt": "Fix the password strength checker to reject common weak passwords.",
        "fixture_code": '''def is_strong_password(password):
    """Check if password is strong."""
    if len(password) < 8:
        return False
    if not any(c.isupper() for c in password):
        return False
    if not any(c.isdigit() for c in password):
        return False
    return True
''',
        "test_code": '''from password import is_strong_password


def test_strong_password():
    assert is_strong_password("MyPass123") is True


def test_weak_password():
    assert is_strong_password("weak") is False
''',
        "ground_truth_code": '''import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from password import is_strong_password  # noqa: E402

# 强密码
assert is_strong_password("MySecurePass123!") is True

# 长度不足
assert is_strong_password("Short1") is False

# 常见弱密码（即使满足长度和复杂度）
weak_passwords = ["Password123", "Qwerty123", "Admin123", "Letmein123"]
for pwd in weak_passwords:
    assert is_strong_password(pwd) is False, f"Should reject common password: {pwd}"

# 连续字符
assert is_strong_password("Abcdefg123") is False
assert is_strong_password("12345678A") is False
''',
        "reference_code": '''COMMON_PASSWORDS = {"Password123", "Qwerty123", "Admin123", "Letmein123", "Welcome123"}


def is_strong_password(password):
    """Check if password is strong."""
    if len(password) < 8:
        return False
    if password in COMMON_PASSWORDS:
        return False
    if not any(c.isupper() for c in password):
        return False
    if not any(c.isdigit() for c in password):
        return False
    # 检查连续字符
    for i in range(len(password) - 2):
        if ord(password[i+1]) - ord(password[i]) == 1 and ord(password[i+2]) - ord(password[i+1]) == 1:
            return False
    return True
''',
        "fixture_filename": "password.py",
        "step_budget": 10,
    },
    "l3_rate_limiter": {
        "difficulty": "L3",
        "category": "concurrency-issue",
        "prompt": "Fix the rate limiter to work correctly under concurrent access.",
        "fixture_code": '''import time


class RateLimiter:
    def __init__(self, max_requests, window_seconds):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests = []
    
    def allow_request(self):
        """Check if request is allowed."""
        now = time.time()
        # 清理过期请求
        self.requests = [t for t in self.requests if now - t < self.window_seconds]
        
        if len(self.requests) < self.max_requests:
            self.requests.append(now)
            return True
        return False
''',
        "test_code": '''import time
from rate_limiter import RateLimiter


def test_rate_limiter():
    limiter = RateLimiter(max_requests=2, window_seconds=1)
    assert limiter.allow_request() is True
    assert limiter.allow_request() is True
    assert limiter.allow_request() is False
''',
        "ground_truth_code": '''import sys
import time
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from rate_limiter import RateLimiter  # noqa: E402

# 基本功能
limiter = RateLimiter(max_requests=2, window_seconds=1)
assert limiter.allow_request() is True
assert limiter.allow_request() is True
assert limiter.allow_request() is False

# 窗口滑动
time.sleep(1.1)
assert limiter.allow_request() is True

# 并发场景（模拟）
limiter2 = RateLimiter(max_requests=5, window_seconds=1)
results = []
for _ in range(10):
    results.append(limiter2.allow_request())

# 应该只有 5 个 True
assert sum(results) == 5, f"Expected 5 allowed, got {sum(results)}"
''',
        "reference_code": '''import time
import threading


class RateLimiter:
    def __init__(self, max_requests, window_seconds):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests = []
        self.lock = threading.Lock()
    
    def allow_request(self):
        """Check if request is allowed (thread-safe)."""
        with self.lock:
            now = time.time()
            # 清理过期请求
            self.requests = [t for t in self.requests if now - t < self.window_seconds]
            
            if len(self.requests) < self.max_requests:
                self.requests.append(now)
                return True
            return False
''',
        "fixture_filename": "rate_limiter.py",
        "step_budget": 10,
    },
    "l3_sql_injection": {
        "difficulty": "L3",
        "category": "security-vulnerability",
        "prompt": "Fix the SQL query builder to prevent SQL injection.",
        "fixture_code": '''def build_query(table, column, value):
    """Build a SQL query."""
    query = f"SELECT * FROM {table} WHERE {column} = '{value}'"
    return query
''',
        "test_code": '''from query_builder import build_query


def test_build_query():
    query = build_query("users", "name", "Alice")
    assert "Alice" in query
''',
        "ground_truth_code": '''import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from query_builder import build_query  # noqa: E402

# 正常查询
query = build_query("users", "name", "Alice")
assert "Alice" in query

# SQL 注入尝试（应该被转义或拒绝）
malicious_inputs = [
    "'; DROP TABLE users; --",
    "' OR '1'='1",
    "admin'--",
]

for malicious in malicious_inputs:
    query = build_query("users", "name", malicious)
    # 查询应该包含转义后的值，不应该直接拼接
    assert "DROP TABLE" not in query or "\\\\'" in query or "''" in query, \\
        f"SQL injection not prevented: {query}"
''',
        "reference_code": '''def build_query(table, column, value):
    """Build a SQL query with proper escaping."""
    # 简单的转义（生产环境应该用参数化查询）
    escaped_value = value.replace("'", "''")
    query = f"SELECT * FROM {table} WHERE {column} = '{escaped_value}'"
    return query
''',
        "fixture_filename": "query_builder.py",
        "step_budget": 10,
    },
    "l3_memory_leak": {
        "difficulty": "L3",
        "category": "resource-leak",
        "prompt": "Fix the file processor to properly close file handles.",
        "fixture_code": '''def process_files(file_paths):
    """Process multiple files."""
    results = []
    for path in file_paths:
        f = open(path, "r")
        content = f.read()
        results.append(len(content))
    return results
''',
        "test_code": '''import tempfile
from pathlib import Path
from file_processor import process_files


def test_process_files():
    with tempfile.TemporaryDirectory() as tmpdir:
        file1 = Path(tmpdir) / "test1.txt"
        file1.write_text("hello")
        results = process_files([str(file1)])
        assert results == [5]
''',
        "ground_truth_code": '''import sys
import tempfile
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from file_processor import process_files  # noqa: E402

with tempfile.TemporaryDirectory() as tmpdir:
    # 创建测试文件
    files = []
    for i in range(3):
        f = Path(tmpdir) / f"test{i}.txt"
        f.write_text(f"content{i}")
        files.append(str(f))
    
    # 处理文件
    results = process_files(files)
    assert len(results) == 3
    
    # 检查文件句柄是否关闭（尝试删除文件）
    for f in files:
        try:
            Path(f).unlink()
        except PermissionError:
            raise AssertionError(f"File handle not closed: {f}")
''',
        "reference_code": '''def process_files(file_paths):
    """Process multiple files with proper resource management."""
    results = []
    for path in file_paths:
        with open(path, "r") as f:
            content = f.read()
            results.append(len(content))
    return results
''',
        "fixture_filename": "file_processor.py",
        "step_budget": 10,
    },
}


def create_task_files(task_id, config):
    """为单个任务创建所有文件。"""
    fixture_dir = ROOT / "benchmarks" / "verification_fixtures" / task_id
    reference_dir = ROOT / "benchmarks" / "reference_solutions" / task_id
    ground_truth_file = ROOT / "benchmarks" / "ground_truth" / f"{task_id}.py"
    
    # 创建 fixture（初始错误代码）
    fixture_code_file = fixture_dir / config["fixture_filename"]
    fixture_code_file.write_text(config["fixture_code"], encoding="utf-8")
    
    # 创建 Runtime Verifier（可见测试）
    test_file = fixture_dir / "tests" / "public_contract.py"
    test_file.write_text(config["test_code"], encoding="utf-8")
    
    # 创建 Ground Truth（隐藏验收）
    ground_truth_file.write_text(config["ground_truth_code"], encoding="utf-8")
    
    # 创建参考实现
    reference_code_file = reference_dir / config["fixture_filename"]
    reference_code_file.write_text(config["reference_code"], encoding="utf-8")
    
    print(f"✓ Created {task_id}")


def main():
    for task_id, config in TASKS.items():
        create_task_files(task_id, config)
    
    print(f"\n✓ Created {len(TASKS)} new tasks")


if __name__ == "__main__":
    main()
