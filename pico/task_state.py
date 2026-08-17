"""一次 ask() 运行过程中的状态机快照。

它回答的是：这次用户请求当前进行到哪了、调了多少次工具、最后为什么停下。
这个对象会被不断写入 task_state.json，供运行中观察和运行后复盘。
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

STATUS_RUNNING = "running"
STATUS_COMPLETED = "completed"
STATUS_STOPPED = "stopped"
STATUS_FAILED = "failed"

STOP_REASON_FINAL_ANSWER_RETURNED = "final_answer_returned"
STOP_REASON_STEP_LIMIT_REACHED = "step_limit_reached"
STOP_REASON_RETRY_LIMIT_REACHED = "retry_limit_reached"
STOP_REASON_MODEL_ERROR = "model_error"
STOP_REASON_TOOL_TIMEOUT = "tool_timeout"
STOP_REASON_APPROVAL_DENIED = "approval_denied"
STOP_REASON_DELEGATE_FAILED = "delegate_failed"
STOP_REASON_PERSISTENCE_ERROR = "persistence_error"
STOP_REASON_RESUME_LOAD_ERROR = "resume_load_error"

# Runtime Verifier 相关的停止原因。
# 验证失败且不可重试（如验证命令本身无法执行）时终止。
STOP_REASON_VERIFICATION_NOT_RETRYABLE = "verification_not_retryable"
# 验证可重试但验证预算耗尽时终止。
STOP_REASON_VERIFICATION_RETRY_LIMIT_REACHED = "verification_retry_limit_reached"
# 循环退出时验证仍处于失败状态（模型放弃声称完成、步数耗尽而验证未通过）。
STOP_REASON_VERIFICATION_FAILED = "verification_failed"

# 验证状态：记录 Candidate Final 在运行过程中的验证情况。
VERIFICATION_STATUS_NONE = "none"
VERIFICATION_STATUS_PENDING = "pending"
VERIFICATION_STATUS_PASSED = "passed"
VERIFICATION_STATUS_FAILED = "failed"


@dataclass
class TaskState:
    run_id: str
    task_id: str
    user_request: str
    status: str = STATUS_RUNNING
    tool_steps: int = 0
    attempts: int = 0
    last_tool: str = ""
    stop_reason: str = ""
    final_answer: str = ""
    checkpoint_id: str = ""
    resume_status: str = ""
    # --- Runtime Verifier 字段 ---
    # 候选答案验证尝试次数（每次 Candidate Final 被 Verifier 检查算一次）。
    verification_attempts: int = 0
    # 当前验证状态：none / pending / passed / failed。
    verification_status: str = VERIFICATION_STATUS_NONE
    # 最近一次验证失败的机器可读原因（用于指标统计和报告）。
    last_verification_reason: str = ""
    # 验证失败后成功恢复的次数（失败 → 修复 → 再验证通过算一次恢复）。
    verification_recoveries: int = 0

    @classmethod
    def create(cls, task_id, user_request, run_id=""):
        if not run_id:
            run_id = "run_" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:6]
        return cls(run_id=run_id, task_id=task_id, user_request=user_request)

    @classmethod
    def from_dict(cls, data):
        return cls(
            run_id=str(data.get("run_id", "")),
            task_id=str(data.get("task_id", "")),
            user_request=str(data.get("user_request", "")),
            status=str(data.get("status", STATUS_RUNNING)),
            tool_steps=int(data.get("tool_steps", 0)),
            attempts=int(data.get("attempts", 0)),
            last_tool=str(data.get("last_tool", "")),
            stop_reason=str(data.get("stop_reason", "")),
            final_answer=str(data.get("final_answer", "")),
            checkpoint_id=str(data.get("checkpoint_id", "")),
            resume_status=str(data.get("resume_status", "")),
            verification_attempts=int(data.get("verification_attempts", 0)),
            verification_status=str(data.get("verification_status", VERIFICATION_STATUS_NONE)),
            last_verification_reason=str(data.get("last_verification_reason", "")),
            verification_recoveries=int(data.get("verification_recoveries", 0)),
        )

    def record_attempt(self):
        # attempt 统计的是“模型被调用了几轮”，不等于 tool_steps。
        self.attempts += 1
        return self

    def record_tool(self, name):
        # tool_steps 只统计真正进入执行阶段的工具调用次数。
        self.tool_steps += 1
        self.last_tool = str(name or "")
        return self

    def stop(self, stop_reason, status=STATUS_STOPPED, final_answer=""):
        # stop_reason 和 status 分开存，是为了区分“怎么停的”和“停下时是什么状态”。
        self.status = status
        self.stop_reason = stop_reason
        if final_answer != "":
            self.final_answer = final_answer
        return self

    def stop_step_limit(self, final_answer=""):
        return self.stop(STOP_REASON_STEP_LIMIT_REACHED, final_answer=final_answer)

    def stop_retry_limit(self, final_answer=""):
        return self.stop(STOP_REASON_RETRY_LIMIT_REACHED, final_answer=final_answer)

    def stop_model_error(self, final_answer=""):
        return self.stop(STOP_REASON_MODEL_ERROR, status=STATUS_FAILED, final_answer=final_answer)

    def stop_verification_not_retryable(self, final_answer=""):
        return self.stop(STOP_REASON_VERIFICATION_NOT_RETRYABLE, final_answer=final_answer)

    def stop_verification_retry_limit(self, final_answer=""):
        return self.stop(STOP_REASON_VERIFICATION_RETRY_LIMIT_REACHED, final_answer=final_answer)

    def stop_verification_failed(self, final_answer=""):
        """循环退出时验证仍未通过（模型放弃 final 或步数耗尽）。"""
        return self.stop(STOP_REASON_VERIFICATION_FAILED, final_answer=final_answer)

    def record_verification_attempt(self):
        """记录一次 Candidate Final 验证尝试。"""
        self.verification_attempts += 1
        self.verification_status = VERIFICATION_STATUS_PENDING
        return self

    def record_verification_passed(self):
        self.verification_status = VERIFICATION_STATUS_PASSED
        self.last_verification_reason = ""
        return self

    def record_verification_failed(self, reason):
        self.verification_status = VERIFICATION_STATUS_FAILED
        self.last_verification_reason = str(reason or "")
        return self

    def record_verification_recovery(self):
        """验证失败后修复并最终通过验证，记一次恢复。"""
        self.verification_recoveries += 1
        return self

    def finish_success(self, final_answer):
        self.status = STATUS_COMPLETED
        self.stop_reason = STOP_REASON_FINAL_ANSWER_RETURNED
        self.final_answer = str(final_answer)
        return self

    def to_dict(self):
        return {
            "run_id": self.run_id,
            "task_id": self.task_id,
            "user_request": self.user_request,
            "status": self.status,
            "tool_steps": self.tool_steps,
            "attempts": self.attempts,
            "last_tool": self.last_tool,
            "stop_reason": self.stop_reason,
            "final_answer": self.final_answer,
            "checkpoint_id": self.checkpoint_id,
            "resume_status": self.resume_status,
            "verification_attempts": self.verification_attempts,
            "verification_status": self.verification_status,
            "last_verification_reason": self.last_verification_reason,
            "verification_recoveries": self.verification_recoveries,
        }
