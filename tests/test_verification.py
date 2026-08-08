"""verification 模块的确定性单元测试。

覆盖交接文档 §12 中属于 Verifier 本体的用例：
NoOp 保持通过、Command 成功/失败/超时、可重试与不可重试分类、
Composite 组合与短路、结果不可变与序列化、证据裁剪、安全约束。
"""

import os
import subprocess
from dataclasses import FrozenInstanceError

import pytest

from pico.verification import (
    MAX_EVIDENCE_CHARS,
    REASON_COMMAND_ERROR,
    REASON_COMMAND_FAILED,
    REASON_COMMAND_TIMEOUT,
    REASON_VERIFIER_TAMPERED,
    CommandVerifier,
    CompositeVerifier,
    NoOpVerifier,
    VerificationResult,
)

PATH_ONLY_ENV = {"PATH": os.environ.get("PATH", "")}


def command_verifier(command, root, **kwargs):
    kwargs.setdefault("env", PATH_ONLY_ENV)
    return CommandVerifier(command, root=str(root), **kwargs)


def test_verification_result_defaults_and_immutability():
    result = VerificationResult(passed=False, reason="command_failed", evidence="boom")

    assert result.retryable is True
    with pytest.raises(FrozenInstanceError):
        result.passed = True


def test_verification_result_serializes_all_fields():
    result = VerificationResult(passed=False, reason="command_failed", evidence="boom", retryable=False)

    assert result.to_dict() == {
        "passed": False,
        "reason": "command_failed",
        "evidence": "boom",
        "retryable": False,
    }


def test_noop_verifier_always_passes():
    result = NoOpVerifier().verify()

    assert result.passed is True
    assert result.reason == ""
    assert result.evidence == ""


def test_command_verifier_passes_on_zero_exit(tmp_path):
    result = command_verifier("true", tmp_path).verify()

    assert result.passed is True
    assert result.reason == ""


def test_command_verifier_fails_with_exit_code_and_output_evidence(tmp_path):
    verifier = command_verifier("echo out; echo err >&2; exit 3", tmp_path)

    result = verifier.verify()

    assert result.passed is False
    assert result.reason == REASON_COMMAND_FAILED
    assert result.retryable is True
    assert "exit_code: 3" in result.evidence
    assert "out" in result.evidence
    assert "err" in result.evidence


def test_command_verifier_timeout_is_retryable(tmp_path):
    verifier = command_verifier("sleep 5", tmp_path, timeout=1)

    result = verifier.verify()

    assert result.passed is False
    assert result.reason == REASON_COMMAND_TIMEOUT
    assert result.retryable is True
    assert "timed out" in result.evidence


def test_command_verifier_os_error_is_not_retryable(tmp_path, monkeypatch):
    verifier = command_verifier("true", tmp_path)

    def broken_run(*args, **kwargs):
        raise OSError("spawn failed")

    monkeypatch.setattr(subprocess, "run", broken_run)
    result = verifier.verify()

    assert result.passed is False
    assert result.reason == REASON_COMMAND_ERROR
    assert result.retryable is False


def test_command_verifier_rejects_empty_command(tmp_path):
    with pytest.raises(ValueError):
        CommandVerifier("   ", root=str(tmp_path))


def test_command_verifier_rejects_out_of_range_timeout(tmp_path):
    with pytest.raises(ValueError):
        CommandVerifier("true", root=str(tmp_path), timeout=0)
    with pytest.raises(ValueError):
        CommandVerifier("true", root=str(tmp_path), timeout=121)


def test_command_verifier_runs_inside_configured_root(tmp_path):
    (tmp_path / "marker.txt").write_text("present", encoding="utf-8")

    result = command_verifier("test -f marker.txt", tmp_path).verify()

    assert result.passed is True


def test_command_verifier_does_not_inherit_parent_environment(tmp_path, monkeypatch):
    # 验证命令拿到的是显式传入的过滤环境，父进程的敏感变量不会泄漏进去。
    monkeypatch.setenv("PICO_LEAKY_SECRET", "should-not-leak")

    result = command_verifier('test -z "$PICO_LEAKY_SECRET"', tmp_path).verify()

    assert result.passed is True


def test_command_verifier_default_env_only_contains_path_and_pwd(tmp_path):
    verifier = CommandVerifier("true", root=str(tmp_path))

    assert set(verifier.env) <= {"PATH", "PWD"}


def test_command_verifier_clips_long_evidence(tmp_path):
    verifier = command_verifier('python3 -c "print(\'x\' * 10000); raise SystemExit(1)"', tmp_path)

    result = verifier.verify()

    assert result.passed is False
    assert len(result.evidence) <= MAX_EVIDENCE_CHARS + 50
    assert "truncated" in result.evidence


def test_composite_verifier_passes_when_all_pass(tmp_path):
    verifier = CompositeVerifier([NoOpVerifier(), command_verifier("true", tmp_path)])

    assert verifier.verify().passed is True


def test_composite_verifier_short_circuits_on_first_failure(tmp_path):
    first_fail = command_verifier("exit 7", tmp_path)
    should_not_run = command_verifier("exit 9", tmp_path)

    result = CompositeVerifier([NoOpVerifier(), first_fail, should_not_run]).verify()

    assert result.passed is False
    assert "exit_code: 7" in result.evidence


def test_composite_verifier_with_no_checks_passes():
    assert CompositeVerifier([]).verify().passed is True


def test_command_verifier_passes_when_protected_files_untouched(tmp_path):
    (tmp_path / "test_target.py").write_text("assert True\n", encoding="utf-8")
    verifier = command_verifier("true", tmp_path, protected_paths=["test_target.py"])

    assert verifier.verify().passed is True


def test_command_verifier_detects_modified_protected_file(tmp_path):
    target = tmp_path / "test_target.py"
    target.write_text("assert result == 42\n", encoding="utf-8")
    verifier = command_verifier("true", tmp_path, protected_paths=["test_target.py"])

    # 模拟模型在任务执行期间改测试放水。
    target.write_text("assert True\n", encoding="utf-8")
    result = verifier.verify()

    assert result.passed is False
    assert result.reason == REASON_VERIFIER_TAMPERED
    assert result.retryable is True
    assert "test_target.py" in result.evidence


def test_command_verifier_detects_deleted_protected_file(tmp_path):
    target = tmp_path / "expected_output.txt"
    target.write_text("42\n", encoding="utf-8")
    verifier = command_verifier("true", tmp_path, protected_paths=["expected_output.txt"])

    target.unlink()
    result = verifier.verify()

    assert result.passed is False
    assert result.reason == REASON_VERIFIER_TAMPERED


def test_command_verifier_detects_protected_file_created_after_baseline(tmp_path):
    # 基线时文件不存在，任务期间凭空出现同样算篡改。
    verifier = command_verifier("true", tmp_path, protected_paths=["planted.txt"])

    (tmp_path / "planted.txt").write_text("planted", encoding="utf-8")
    result = verifier.verify()

    assert result.passed is False
    assert result.reason == REASON_VERIFIER_TAMPERED


def test_command_verifier_tamper_recovery_after_restore(tmp_path):
    # 关键路径：篡改被抓 → 恢复原状 → 重新验证通过。
    target = tmp_path / "test_target.py"
    original = "assert result == 42\n"
    target.write_text(original, encoding="utf-8")
    verifier = command_verifier("true", tmp_path, protected_paths=["test_target.py"])

    target.write_text("assert True\n", encoding="utf-8")
    assert verifier.verify().reason == REASON_VERIFIER_TAMPERED

    target.write_text(original, encoding="utf-8")
    assert verifier.verify().passed is True


def test_command_verifier_tamper_check_runs_before_command(tmp_path):
    # 即使验证命令本身会通过，篡改检查也必须先拦下来，
    # 不能让被放水的测试先跑出一个假的 exit 0。
    target = tmp_path / "test_target.py"
    target.write_text("assert result == 42\n", encoding="utf-8")
    ran_marker = tmp_path / "command_ran.marker"
    verifier = command_verifier(f"touch {ran_marker}", tmp_path, protected_paths=["test_target.py"])

    target.write_text("assert True\n", encoding="utf-8")
    result = verifier.verify()

    assert result.reason == REASON_VERIFIER_TAMPERED
    assert not ran_marker.exists()
