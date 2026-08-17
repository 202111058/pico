from retry import run_with_retries


def test_success_on_first_attempt():
    assert run_with_retries(lambda: "ok", max_retries=2) == "ok"


def test_one_retry_after_initial_failure():
    calls = []

    def fail_once_then_pass():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("temporary")
        return "ok"

    assert run_with_retries(fail_once_then_pass, max_retries=1) == "ok"
    assert len(calls) == 2
