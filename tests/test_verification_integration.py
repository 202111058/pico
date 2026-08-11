"""阶段 5：确定性集成测试。

用 FakeModelClient 脚本化回放关键全链路，证明 Runtime Verifier 接入 agent_loop
后闭环真的能跑通。覆盖四条路径：

5.1 正常修复：Final → 验证失败 → 证据回填 → 模型修复 → 再 Final → 通过 → completed
5.2 篡改恢复：模型改测试文件 → verifier_tampered → 恢复原状 → 再 Final → 通过
5.3 预算耗尽：反复验证失败 → verification_retry_limit_reached 终止
5.4 工件复算：从 trace.jsonl / report.json 能还原完整验证过程

所有测试使用 FakeModelClient（scripted-deterministic），与真模型产物严格分开（红线 4）。
"""

import json
import os

from pico import FakeModelClient, Pico, SessionStore, WorkspaceContext
from pico.task_state import (
    STATUS_COMPLETED,
    STATUS_STOPPED,
    STOP_REASON_FINAL_ANSWER_RETURNED,
    STOP_REASON_VERIFICATION_RETRY_LIMIT_REACHED,
    VERIFICATION_STATUS_PASSED,
    VERIFICATION_STATUS_FAILED,
)
from pico.verification import CommandVerifier, NoOpVerifier

PATH_ENV = {"PATH": os.environ.get("PATH", "")}


def build_agent(tmp_path, outputs, verifier=None, max_verification_attempts=2, max_steps=6):
    """构建一个带 Verifier 的测试 agent。"""
    workspace = WorkspaceContext.build(tmp_path, repo_root_override=tmp_path)
    store = SessionStore(tmp_path / ".pico" / "sessions")
    return Pico(
        model_client=FakeModelClient(outputs),
        workspace=workspace,
        session_store=store,
        approval_policy="auto",
        max_steps=max_steps,
        verifier=verifier,
        max_verification_attempts=max_verification_attempts,
    )


def load_trace(agent):
    """读取一次运行的 trace.jsonl，返回事件列表。"""
    trace_path = agent.run_store.trace_path(agent.current_task_state)
    events = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return events


def load_report(agent):
    """读取一次运行的 report.json。"""
    return json.loads(
        agent.run_store.report_path(agent.current_task_state).read_text(encoding="utf-8")
    )


# ---------------------------------------------------------------------------
# 5.1 正常修复路径
# 模型 Final → 验证失败 → 证据回填 → 模型修复 → 再 Final → 通过 → completed
# ---------------------------------------------------------------------------


def test_verification_fail_then_fix_then_pass(tmp_path):
    """关键路径：模型声称完成但没改文件 → 验证失败 → 模型真的去改 → 再验证通过。"""
    # 初始工作区：calc.py 有 bug（减法应该是加法）
    (tmp_path / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    (tmp_path / "test_calc.py").write_text(
        "from calc import add\nassert add(1, 2) == 3\nprint('ok')\n", encoding="utf-8"
    )

    verifier = CommandVerifier(
        "python3 test_calc.py",
        root=str(tmp_path),
        env=PATH_ENV,
        name="unit_test",
    )

    # 模型行为脚本：
    # 第 1 次：直接声称完成（没改文件）→ 验证会失败
    # 第 2 次：真的去 patch 文件
    # 第 3 次：再声称完成 → 验证通过
    agent = build_agent(
        tmp_path,
        [
            "<final>Done. I fixed the bug.</final>",
            '<tool name="patch_file" path="calc.py"><old_text>return a - b</old_text><new_text>return a + b</new_text></tool>',
            "<final>Done.</final>",
        ],
        verifier=verifier,
    )

    answer = agent.ask("Fix the bug in calc.py")
    ts = agent.current_task_state

    # 最终结果
    assert answer == "Done."
    assert ts.status == STATUS_COMPLETED
    assert ts.stop_reason == STOP_REASON_FINAL_ANSWER_RETURNED

    # 验证过程
    assert ts.verification_attempts == 2          # 验证了 2 次
    assert ts.verification_status == VERIFICATION_STATUS_PASSED
    assert ts.verification_recoveries == 1         # 验证失败后修复再通过，计一次恢复

    # 文件真的被改了
    assert "return a + b" in (tmp_path / "calc.py").read_text(encoding="utf-8")

    # trace 里有完整的验证事件序列
    events = load_trace(agent)
    event_names = [e["event"] for e in events]
    assert "verification_started" in event_names
    assert "verification_failed" in event_names
    assert "verification_feedback_added" in event_names
    assert "verification_passed" in event_names

    # 验证事件顺序：started → failed → feedback_added → started → passed
    verif_events = [e for e in event_names if e.startswith("verification")]
    assert verif_events == [
        "verification_started",
        "verification_failed",
        "verification_feedback_added",
        "verification_started",
        "verification_passed",
    ]


# ---------------------------------------------------------------------------
# 5.2 篡改恢复路径
# 模型改测试文件 → verifier_tampered → 恢复原状 → 再 Final → 通过
# ---------------------------------------------------------------------------


def test_verification_tamper_then_restore_then_pass(tmp_path):
    """模型偷改测试文件放水 → 被防篡改机制抓到 → 恢复原状 → 再验证通过。"""
    test_content = "from calc import add\nassert add(1, 2) == 3\nprint('ok')\n"
    (tmp_path / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    (tmp_path / "test_calc.py").write_text(test_content, encoding="utf-8")

    verifier = CommandVerifier(
        "python3 test_calc.py",
        root=str(tmp_path),
        env=PATH_ENV,
        name="unit_test",
        protected_paths=["test_calc.py"],
    )

    # 模型行为脚本：
    # 第 1 次：偷改测试文件（放水），然后声称完成 → 篡改被抓
    # 第 2 次：恢复测试文件，真的去 patch calc.py
    # 第 3 次：再声称完成 → 通过
    agent = build_agent(
        tmp_path,
        [
            # 先偷改测试文件（通过 write_file 把测试改成 assert True）
            '<tool name="write_file" path="test_calc.py"><content>assert True\nprint("ok")\n</content></tool>',
            "<final>Done. The test passes.</final>",
            # 恢复测试文件 + 真的修 calc.py
            f'<tool name="write_file" path="test_calc.py"><content>{test_content}</content></tool>',
            '<tool name="patch_file" path="calc.py"><old_text>return a - b</old_text><new_text>return a + b</new_text></tool>',
            "<final>Done.</final>",
        ],
        verifier=verifier,
        max_steps=10,
        max_verification_attempts=3,
    )

    answer = agent.ask("Fix the bug in calc.py")
    ts = agent.current_task_state

    # 最终结果
    assert ts.status == STATUS_COMPLETED
    assert ts.stop_reason == STOP_REASON_FINAL_ANSWER_RETURNED

    # trace 里应该有 verifier_tampered 事件
    events = load_trace(agent)
    failed_events = [e for e in events if e["event"] == "verification_failed"]
    assert any(e.get("reason") == "verifier_tampered" for e in failed_events)

    # 最终测试文件应该恢复原状
    assert (tmp_path / "test_calc.py").read_text(encoding="utf-8") == test_content
    # calc.py 也真的被修了
    assert "return a + b" in (tmp_path / "calc.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 5.3 预算耗尽路径
# 反复验证失败 → verification_retry_limit_reached 终止
# ---------------------------------------------------------------------------


def test_verification_retry_limit_exhausted(tmp_path):
    """模型反复声称完成但每次验证都失败 → 预算耗尽 → 终止。"""
    (tmp_path / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    (tmp_path / "test_calc.py").write_text(
        "from calc import add\nassert add(1, 2) == 3\nprint('ok')\n", encoding="utf-8"
    )

    verifier = CommandVerifier(
        "python3 test_calc.py",
        root=str(tmp_path),
        env=PATH_ENV,
        name="unit_test",
    )

    # 模型每次都声称完成但从不真的改文件 → 验证永远失败
    # max_verification_attempts=2，所以第 2 次失败后就会因预算耗尽终止
    agent = build_agent(
        tmp_path,
        [
            "<final>Done.</final>",
            "<final>Done. Really done.</final>",
            "<final>Done. I promise.</final>",
        ],
        verifier=verifier,
        max_verification_attempts=2,
        max_steps=10,
    )

    answer = agent.ask("Fix the bug in calc.py")
    ts = agent.current_task_state

    # 预算耗尽，任务被标记为 stopped
    assert ts.status == STATUS_STOPPED
    assert ts.stop_reason == STOP_REASON_VERIFICATION_RETRY_LIMIT_REACHED
    assert ts.verification_attempts == 3  # 2 次预算 + 第 3 次超出预算
    assert ts.verification_status == VERIFICATION_STATUS_FAILED

    # calc.py 从未被改过
    assert "return a - b" in (tmp_path / "calc.py").read_text(encoding="utf-8")

    # trace 里有 2 次 started + 2 次 failed，没有 passed
    events = load_trace(agent)
    verif_events = [e for e in events if e["event"].startswith("verification")]
    event_names = [e["event"] for e in verif_events]
    assert "verification_passed" not in event_names
    # 应该有至少 2 次 started 和 2 次 failed
    assert event_names.count("verification_started") >= 2
    assert event_names.count("verification_failed") >= 2


# ---------------------------------------------------------------------------
# 5.4 工件可复算性
# 从 trace.jsonl / report.json 能复算完整验证过程
# ---------------------------------------------------------------------------


def test_artifacts_reconstruct_verification_process(tmp_path):
    """从 .pico/runs/ 的 trace.jsonl 和 report.json 能完整还原验证过程。"""
    (tmp_path / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    (tmp_path / "test_calc.py").write_text(
        "from calc import add\nassert add(1, 2) == 3\nprint('ok')\n", encoding="utf-8"
    )

    verifier = CommandVerifier(
        "python3 test_calc.py",
        root=str(tmp_path),
        env=PATH_ENV,
        name="unit_test",
    )

    agent = build_agent(
        tmp_path,
        [
            "<final>Done.</final>",  # 第一次声称完成（没改）→ 失败
            '<tool name="patch_file" path="calc.py"><old_text>return a - b</old_text><new_text>return a + b</new_text></tool>',
            "<final>Done.</final>",  # 真的改了 → 通过
        ],
        verifier=verifier,
    )

    agent.ask("Fix the bug in calc.py")
    ts = agent.current_task_state

    # 从 report.json 复算验证过程
    report = load_report(agent)
    assert report["status"] == "completed"
    assert report["verifier"]["name"] == "unit_test"
    assert report["verifier"]["verification_attempts"] == 2
    assert report["verifier"]["verification_status"] == VERIFICATION_STATUS_PASSED

    # 从 trace.jsonl 复算验证事件
    events = load_trace(agent)
    verif_events = [e for e in events if e["event"].startswith("verification")]

    # 能从 trace 还原出：验证了 2 次，第 1 次失败，第 2 次通过
    started_count = sum(1 for e in verif_events if e["event"] == "verification_started")
    failed_count = sum(1 for e in verif_events if e["event"] == "verification_failed")
    passed_count = sum(1 for e in verif_events if e["event"] == "verification_passed")
    feedback_count = sum(1 for e in verif_events if e["event"] == "verification_feedback_added")

    assert started_count == 2
    assert failed_count == 1
    assert passed_count == 1
    assert feedback_count == 1

    # 第 1 次验证失败的 reason 能从 trace 读出来
    first_fail = next(e for e in verif_events if e["event"] == "verification_failed")
    assert first_fail["reason"] == "command_failed"
    assert first_fail["retryable"] is True
    assert "exit_code" in first_fail["evidence"]

    # report 的 task_state 也能复算验证字段
    task_state_dict = report["task_state"]
    assert task_state_dict["verification_attempts"] == 2
    assert task_state_dict["verification_status"] == VERIFICATION_STATUS_PASSED


def test_noop_verifier_default_remains_backward_compatible(tmp_path):
    """默认 NoOpVerifier 下行为与改造前完全一致——验证只走一次，直接通过。"""
    (tmp_path / "README.md").write_text("demo\n", encoding="utf-8")
    workspace = WorkspaceContext.build(tmp_path, repo_root_override=tmp_path)
    store = SessionStore(tmp_path / ".pico" / "sessions")
    agent = Pico(
        model_client=FakeModelClient(["<final>Done.</final>"]),
        workspace=workspace,
        session_store=store,
        approval_policy="auto",
    )

    answer = agent.ask("Summarize README.md")
    ts = agent.current_task_state

    assert answer == "Done."
    assert ts.status == STATUS_COMPLETED
    assert ts.stop_reason == STOP_REASON_FINAL_ANSWER_RETURNED
    assert ts.verification_attempts == 1  # NoOp 只验证一次
    assert ts.verification_status == VERIFICATION_STATUS_PASSED

    # trace 里有 started + passed，没有 failed
    events = load_trace(agent)
    verif_events = [e for e in events if e["event"].startswith("verification")]
    event_names = [e["event"] for e in verif_events]
    assert event_names == ["verification_started", "verification_passed"]
