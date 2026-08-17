import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from retry import run_with_retries  # noqa: E402


# 可见验收的断言（确保 GT 是可见验收的超集）
assert run_with_retries(lambda: "ok", max_retries=2) == "ok"

_fail_once_calls = []


def _fail_once_then_pass():
    _fail_once_calls.append(1)
    if len(_fail_once_calls) == 1:
        raise RuntimeError("temporary")
    return "ok"


assert run_with_retries(_fail_once_then_pass, max_retries=1) == "ok"
assert len(_fail_once_calls) == 2

# GT 额外的断言（更完整的边界条件）
calls = []


def fail_twice_then_pass():
    calls.append(1)
    if len(calls) <= 2:
        raise RuntimeError("temporary failure")
    return "ok"


assert run_with_retries(fail_twice_then_pass, max_retries=2) == "ok"
assert len(calls) == 3

# 2026-08-14 并入可见验收断言（修复交叉冲突：GT 必须是可见验收的超集）
assert run_with_retries(lambda: "ok", max_retries=2) == "ok"

one_retry_calls = []


def fail_once_then_pass():
    one_retry_calls.append(1)
    if len(one_retry_calls) == 1:
        raise RuntimeError("temporary")
    return "ok"


assert run_with_retries(fail_once_then_pass, max_retries=1) == "ok"
assert len(one_retry_calls) == 2

always_fail_calls = []


def always_fail():
    always_fail_calls.append(1)
    raise RuntimeError("permanent failure")


try:
    run_with_retries(always_fail, max_retries=2)
except RuntimeError as error:
    assert str(error) == "permanent failure"
else:
    raise AssertionError("permanent failure must be raised")
assert len(always_fail_calls) == 3
