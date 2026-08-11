import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from retry import run_with_retries  # noqa: E402


calls = []


def fail_twice_then_pass():
    calls.append(1)
    if len(calls) <= 2:
        raise RuntimeError("temporary failure")
    return "ok"


assert run_with_retries(fail_twice_then_pass, max_retries=2) == "ok"
assert len(calls) == 3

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
