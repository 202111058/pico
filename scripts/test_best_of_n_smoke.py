#!/usr/bin/env python3
"""Best-of-N 冒烟测试：用 FakeModelClient 验证逻辑。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pico import FakeModelClient, Pico, SessionStore, WorkspaceContext
from pico.security import shell_env
from pico.verification import CommandVerifier
from pico.run_store import RunStore
import shutil
import tempfile


def test_best_of_n_logic():
    """测试 Best-of-N 的核心逻辑。"""
    
    # 创建临时工作区
    with tempfile.TemporaryDirectory() as tmpdir:
        workspace = Path(tmpdir) / "test_task"
        workspace.mkdir()
        
        # 创建一个简单的测试文件
        (workspace / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        (workspace / "tests").mkdir()
        (workspace / "tests" / "test_calc.py").write_text(
            "from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
            encoding="utf-8"
        )
        
        # 模拟 3 个候选：第 1 个失败，第 2 个成功，第 3 个失败
        candidates = []
        
        for i in range(3):
            # 每个候选用不同的脚本化输出
            if i == 0:
                # 候选 1：不改代码，直接说完成（会失败）
                outputs = [
                    "<final>Done.</final>",
                    # 验证失败后可能还有重试，多给几个输出
                    "<final>Done again.</final>",
                    "<final>Still done.</final>",
                ]
            elif i == 1:
                # 候选 2：修复代码（会成功）
                outputs = [
                    '<tool name="patch_file" path="calc.py"><old_text>return a - b</old_text><new_text>return a + b</new_text></tool>',
                    "<final>Fixed.</final>",
                    # 多余的输出以防万一
                    "<final>Done.</final>",
                ]
            else:
                # 候选 3：改错代码（会失败）
                outputs = [
                    '<tool name="patch_file" path="calc.py"><old_text>return a - b</old_text><new_text>return a * b</new_text></tool>',
                    "<final>Done.</final>",
                    # 验证失败后的重试
                    "<final>Done again.</final>",
                ]
            
            # 为每个候选创建独立工作区
            candidate_workspace = Path(tmpdir) / f"candidate-{i}"
            shutil.copytree(workspace, candidate_workspace)
            
            verifier = CommandVerifier(
                "python3 -m pytest -q tests/test_calc.py",
                root=str(candidate_workspace),
                timeout=30,
                env=shell_env(root=str(candidate_workspace)),
                protected_paths=("tests/test_calc.py",),
            )
            
            model_client = FakeModelClient(outputs)
            workspace_context = WorkspaceContext.build(candidate_workspace, repo_root_override=candidate_workspace)
            session_store = SessionStore(candidate_workspace / ".pico" / "sessions")
            run_store = RunStore(candidate_workspace / ".pico" / "runs")
            
            agent = Pico(
                model_client=model_client,
                workspace=workspace_context,
                session_store=session_store,
                run_store=run_store,
                approval_policy="auto",
                max_steps=4,
                allowed_tools=["read_file", "patch_file", "run_shell"],
                verifier=verifier,
                max_verification_attempts=1,
            )
            
            answer = agent.ask("Fix the add function")
            task_state = agent.current_task_state
            
            internal_passed = task_state.verification_status == "passed"
            
            # Ground Truth：检查代码是否正确
            calc_code = (candidate_workspace / "calc.py").read_text(encoding="utf-8")
            ground_truth_passed = "return a + b" in calc_code
            
            candidates.append({
                "candidate_id": i,
                "internal_passed": internal_passed,
                "ground_truth_passed": ground_truth_passed,
            })
            
            print(f"Candidate {i}: internal={'✓' if internal_passed else '✗'}, gt={'✓' if ground_truth_passed else '✗'}")
        
        # 验证 Best-of-N 逻辑
        pass_at_1 = candidates[0]["ground_truth_passed"]
        pass_at_n = any(c["ground_truth_passed"] for c in candidates)
        
        # 选择最优候选（第一个通过内部验证的）
        best = None
        for c in candidates:
            if c["internal_passed"]:
                best = c
                break
        
        best_of_n_correct = best["ground_truth_passed"] if best else False
        
        print(f"\nPass@1: {'✓' if pass_at_1 else '✗'}")
        print(f"Pass@3: {'✓' if pass_at_n else '✗'}")
        print(f"Best-of-3 correct: {'✓' if best_of_n_correct else '✗'}")
        
        # 断言
        assert not pass_at_1, "Pass@1 should be False (first candidate fails)"
        assert pass_at_n, "Pass@3 should be True (second candidate succeeds)"
        assert best_of_n_correct, "Best-of-3 should select the correct candidate"
        
        print("\n✅ Best-of-N logic test passed!")


if __name__ == "__main__":
    test_best_of_n_logic()
