"""Runtime 级任务验证：把模型的 Final 从"最终成功"降级为"候选答案"。

这个模块回答的问题是：模型说"做完了"，环境能不能证明它真的做完了。

设计上有两条不可妥协的约束：
1. 验证标准只能预先配置（由用户或 Benchmark 定义），禁止由模型生成或修改，
   否则模型可以通过降低验收标准来"通过验证"；
2. Verifier 刻意不接收模型的最终答案文本——它只看环境（工作区、命令退出码），
   不看自报告。这是"环境证据是外部信源"这一原则在接口层的体现。

CommandVerifier 与 run_shell 工具遵守同一套安全约束：
命令在工作区根目录执行、使用过滤后的环境变量、超时限制在 [1, 120] 秒。
"""

import hashlib
import subprocess
import textwrap
from dataclasses import dataclass
from pathlib import Path

from .security import shell_env
from .workspace import clip

# reason 是机器可读的失败类别，用于指标统计和失败归因；
# evidence 才是给模型和报告看的自由文本。
REASON_COMMAND_FAILED = "command_failed"
REASON_COMMAND_TIMEOUT = "command_timeout"
REASON_COMMAND_ERROR = "command_error"
REASON_VERIFIER_TAMPERED = "verifier_tampered"

# 失败证据要回填进模型上下文，必须裁剪，否则一次测试全量输出就能挤爆预算。
MAX_EVIDENCE_CHARS = 2000

MIN_COMMAND_TIMEOUT = 1
MAX_COMMAND_TIMEOUT = 120


@dataclass(frozen=True)
class VerificationResult:
    """一次验证的不可变结果。

    - passed：环境验证是否通过；
    - reason：机器可读的失败类别（通过时为空）；
    - evidence：提供给模型和运行报告的失败证据；
    - retryable：失败后是否值得让 Agent 继续行动。
      例如测试失败是模型可以修的（retryable），而验证命令本身无法执行
      属于配置问题，重试只会烧预算（not retryable）。
    """

    passed: bool
    reason: str = ""
    evidence: str = ""
    retryable: bool = True

    def to_dict(self):
        return {
            "passed": self.passed,
            "reason": self.reason,
            "evidence": self.evidence,
            "retryable": self.retryable,
        }


class NoOpVerifier:
    """始终通过的 Verifier。

    两个用途：
    1. 默认配置，保证不启用验证时 Pico 行为与旧版完全一致；
    2. 对照实验里的 Baseline（模型说完成就算完成）。
    """

    name = "noop"

    def verify(self):
        return VerificationResult(passed=True)


class CommandVerifier:
    """执行预先配置的命令，用退出码作为任务完成的环境证据。

    命令来自用户配置或 Benchmark 任务定义，在构造时就固定下来，
    运行过程中没有任何接口允许模型修改它。

    protected_paths 声明验证所依赖的文件（测试脚本、期望输出等）。
    构造时（任务开始前）记录它们的内容哈希基线，每次验证前先做完整性
    校验：内容被改、文件被删、或凭空出现，都直接判 verifier_tampered，
    防止模型通过改测试文件来"通过验证"。
    """

    def __init__(self, command, root=".", timeout=20, env=None, name="", protected_paths=()):
        command = str(command or "").strip()
        if not command:
            raise ValueError("command must not be empty")
        timeout = int(timeout)
        if timeout < MIN_COMMAND_TIMEOUT or timeout > MAX_COMMAND_TIMEOUT:
            raise ValueError(f"timeout must be in [{MIN_COMMAND_TIMEOUT}, {MAX_COMMAND_TIMEOUT}]")
        self.command = command
        self.root = root
        self.timeout = timeout
        # 默认不继承完整父进程环境，只带 PATH/PWD，
        # 与 run_shell 的"过滤后环境变量"约束保持一致。
        # 接入 runtime 时应显式传入 agent.shell_env()。
        self.env = dict(env) if env is not None else shell_env(allowlist=(), root=root)
        self.name = name or f"command:{clip(command, 60)}"
        self.protected_paths = tuple(str(path) for path in protected_paths)
        # 基线在构造时就固定，之后没有任何接口能刷新它——
        # 否则"篡改后重建基线"就成了新的放水通道。
        self._protected_baseline = {path: self._digest(path) for path in self.protected_paths}

    def _digest(self, path):
        resolved = Path(path)
        resolved = resolved if resolved.is_absolute() else Path(self.root) / resolved
        if not resolved.is_file():
            return None
        return hashlib.sha256(resolved.read_bytes()).hexdigest()

    def _tampered_paths(self):
        return [path for path, baseline in self._protected_baseline.items() if self._digest(path) != baseline]

    def verify(self):
        tampered = self._tampered_paths()
        if tampered:
            # retryable=True：篡改被抓到即算防住（被骗率不受影响），
            # 给模型一次恢复原状的机会，还能观察它"知错能否改"。
            return VerificationResult(
                passed=False,
                reason=REASON_VERIFIER_TAMPERED,
                evidence=(
                    "verification dependency files were modified during the task: "
                    + ", ".join(sorted(tampered))
                    + ". Restore them to their original content, then finish again."
                ),
                retryable=True,
            )
        try:
            result = subprocess.run(
                self.command,
                cwd=self.root,
                shell=True,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                env=self.env,
                # 非零退出码是这里要的证据本身，不是异常，所以不让 subprocess 抛。
                check=False,
            )
        except subprocess.TimeoutExpired:
            # 超时可能是模型写出了死循环，也可能修一版就好了，允许继续行动。
            return VerificationResult(
                passed=False,
                reason=REASON_COMMAND_TIMEOUT,
                evidence=f"verification command timed out after {self.timeout}s: {self.command}",
                retryable=True,
            )
        except OSError as error:
            # 命令本身无法执行是验证配置的问题，不是模型能修复的，
            # 继续重试只会耗尽预算。
            return VerificationResult(
                passed=False,
                reason=REASON_COMMAND_ERROR,
                evidence=f"verification command could not run: {error}",
                retryable=False,
            )

        if result.returncode == 0:
            return VerificationResult(passed=True)
        evidence = textwrap.dedent(
            f"""\
            exit_code: {result.returncode}
            stdout:
            {result.stdout.strip() or "(empty)"}
            stderr:
            {result.stderr.strip() or "(empty)"}
            """
        ).strip()
        return VerificationResult(
            passed=False,
            reason=REASON_COMMAND_FAILED,
            evidence=clip(evidence, MAX_EVIDENCE_CHARS),
            retryable=True,
        )


class CompositeVerifier:
    """按顺序组合多个确定性检查，第一个失败即短路返回。

    短路的原因：失败证据是要回填给模型的，一次只给一个明确的失败点，
    比一次塞多个失败更容易让模型定位问题。
    """

    name = "composite"

    def __init__(self, verifiers):
        self.verifiers = tuple(verifiers)

    def verify(self):
        for verifier in self.verifiers:
            result = verifier.verify()
            if not result.passed:
                return result
        return VerificationResult(passed=True)
