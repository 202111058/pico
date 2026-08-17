# Pico 完整改动记录

> 日期：2026-08-12
> 目的：让另一个 AI 拿到这个文件后，能在一个干净的 Pico 仓库上复现出所有改动
> 基础版本：`8361861`（release: sync v3 public source）
> 当前版本：`dc545fa`（feat: add Best-of-N + Verifier experiment）+ 未提交的改动

---

## 一、改动总览

本次改动分为三个阶段：

| 阶段 | 内容 | 文件数 | 状态 |
|---|---|---|---|
| **阶段 1** | Runtime Verifier 验证闭环（A/B 实验） | 核心文件 4 个 + 测试 2 个 + benchmark 12 任务 | ✅ 已完成并提交 |
| **阶段 2** | Best-of-N + Verifier（Test-time Scaling） | 核心文件 3 个 + 测试 1 个 | ✅ 已完成并提交 |
| **阶段 3** | 新增 8 个任务（L2/L3） | benchmark 8 任务 | ✅ 已完成但未提交 |

**总计**：
- 核心代码文件：7 个（新增/修改）
- 测试文件：3 个（新增/修改）
- Benchmark 文件：20 个任务 × 4 个文件（fixture + test + ground_truth + reference）= 80 个文件
- 脚本文件：9 个（新增）
- 文档文件：3 个（新增）

---

## 二、阶段 1：Runtime Verifier 验证闭环

### 2.1 核心代码文件

#### 2.1.1 `pico/verification.py`（新增，201 行）

**作用**：实现 Runtime Verifier，用环境证据（命令退出码）代替模型自报告。

**核心类**：
- `NoOpVerifier`：始终通过，作为 A 组 Baseline
- `CommandVerifier`：执行预配置命令，根据退出码判断，支持 protected_paths 防篡改
- `CompositeVerifier`：按顺序组合多个检查，第一个失败即短路

**关键设计**：
- `VerificationResult`：不可变结果（passed / reason / evidence / retryable）
- `protected_paths`：SHA-256 哈希基线，构造时固定，运行时不允许刷新
- 失败类别：`command_failed` / `command_timeout` / `command_error` / `verifier_tampered`

**完整代码**：见 `pico/verification.py`

#### 2.1.2 `pico/agent_loop.py`（修改，+154 行）

**作用**：在 Agent 主循环中接入 Candidate Final 验证分支。

**核心改动**：
- 模型输出 Final 后，不直接 `finish_success()`，先调用 `verifier.verify()`
- 验证通过：`record_verification_passed()` → `finish_success()` → 晋升记忆
- 验证失败：`record_verification_failed()` → 判断 retryable + 预算 → 回填证据或终止
- 4 个 Trace 事件：`verification_started` / `verification_passed` / `verification_failed` / `verification_feedback_added`
- 循环退出时检查 `verification_status`，报 `verification_failed` 而非笼统的 `step_limit_reached`

**关键代码片段**：

```python
# 模型 final → Candidate Final → verify()
final = (payload or raw).strip()
agent.record({"role": "assistant", "content": final, "created_at": now()})

# --- Candidate Final 验证 ---
verifier = agent.verifier
task_state.record_verification_attempt()
agent.emit_trace(task_state, "verification_started", {...})

verification_result = verifier.verify()

if verification_result.passed:
    if task_state.verification_attempts > 1:
        task_state.record_verification_recovery()
    task_state.record_verification_passed()
    task_state.finish_success(final)
    # ... emit verification_passed, checkpoint_created, run_finished
    return final

# 验证失败：记录证据，决定是否重试
task_state.record_verification_failed(verification_result.reason)
agent.emit_trace(task_state, "verification_failed", {...})

if not verification_result.retryable:
    task_state.stop_verification_not_retryable(final)
    # ... emit run_finished
    return final

if task_state.verification_attempts > agent.max_verification_attempts:
    task_state.stop_verification_retry_limit(final)
    # ... emit run_finished
    return final

# 可重试且预算未耗尽：证据回填
feedback = f"Your previous answer was verified and the verification failed.\n..."
agent.record({"role": "user", "content": feedback, "created_at": now()})
agent.emit_trace(task_state, "verification_feedback_added", {...})
continue
```

**完整代码**：见 `pico/agent_loop.py:188-315`

#### 2.1.3 `pico/task_state.py`（修改，+51 行）

**作用**：扩展 TaskState，记录验证相关状态。

**新增字段**：
- `verification_attempts: int`：候选答案验证尝试次数
- `verification_status: str`：当前验证状态（none / pending / passed / failed）
- `last_verification_reason: str`：最近一次验证失败的机器可读原因
- `verification_recoveries: int`：验证失败后成功恢复的次数

**新增停止原因**：
- `STOP_REASON_VERIFICATION_NOT_RETRYABLE = "verification_not_retryable"`
- `STOP_REASON_VERIFICATION_RETRY_LIMIT_REACHED = "verification_retry_limit_reached"`
- `STOP_REASON_VERIFICATION_FAILED = "verification_failed"`

**新增方法**：
- `record_verification_attempt()` / `record_verification_passed()` / `record_verification_failed()` / `record_verification_recovery()`
- `stop_verification_not_retryable()` / `stop_verification_retry_limit()` / `stop_verification_failed()`

**完整代码**：见 `pico/task_state.py:26-141`

#### 2.1.4 `pico/runtime.py`（修改，+17 行）

**作用**：在 Pico 类中接入 verifier 参数和 report 验证段。

**核心改动**：
- `__init__` 新增参数：`verifier=None`（默认 NoOpVerifier）、`max_verification_attempts=2`
- `build_report` 新增验证段：`verifier.name` / `max_verification_attempts` / `verification_attempts` / `verification_status` / `last_verification_reason` / `verification_recoveries`

**关键代码片段**：

```python
def __init__(self, ..., verifier=None, max_verification_attempts=2):
    # ...
    self.verifier = verifier if verifier is not None else NoOpVerifier()
    self.max_verification_attempts = int(max_verification_attempts)

def build_report(self, task_state):
    return {
        # ...
        "verifier": {
            "name": getattr(self.verifier, "name", ""),
            "max_verification_attempts": self.max_verification_attempts,
            "verification_attempts": task_state.verification_attempts,
            "verification_status": task_state.verification_status,
            "last_verification_reason": task_state.last_verification_reason,
            "verification_recoveries": task_state.verification_recoveries,
        },
    }
```

**完整代码**：见 `pico/runtime.py:69-96, 574-583`

### 2.2 测试文件

#### 2.2.1 `tests/test_verification.py`（修改，+22 个测试）

**作用**：verification 模块的确定性单元测试。

**覆盖**：
- NoOpVerifier 保持通过
- CommandVerifier 成功/失败/超时/错误
- protected_paths 防篡改
- CompositeVerifier 组合与短路
- VerificationResult 不可变与序列化
- 证据裁剪（MAX_EVIDENCE_CHARS = 2000）

**完整代码**：见 `tests/test_verification.py`

#### 2.2.2 `tests/test_verification_integration.py`（新增，5 个测试）

**作用**：阶段 5 确定性集成测试，用 FakeModelClient 脚本化回放关键全链路。

**覆盖**：
- 正常修复路径：Final → 验证失败 → 证据回填 → 模型修复 → 再 Final → 通过 → completed
- 篡改恢复路径：模型改测试文件 → verifier_tampered → 恢复原状 → 再 Final → 通过
- 预算耗尽路径：反复验证失败 → verification_retry_limit_reached 终止
- 工件复算路径：从 trace.jsonl / report.json 能还原完整验证过程
- NoOp 默认兼容：NoOpVerifier 下行为与旧版完全一致

**完整代码**：见 `tests/test_verification_integration.py`

### 2.3 Benchmark 文件（12 个任务）

#### 2.3.1 任务清单 `benchmarks/verification_tasks.json`（新增，284 行）

**作用**：定义 12 个分层任务（L1/L2/L3 各 4 个）。

**每个任务包含**：
- `id` / `difficulty` / `category` / `prompt`
- `fixture_repo`：初始错误工作区
- `reference_solution`：正确参考实现
- `allowed_tools` / `step_budget`
- `runtime_verifier`：可见验收命令 + protected_paths
- `ground_truth_verifier`：独立隐藏验收脚本

**完整代码**：见 `benchmarks/verification_tasks.json`

#### 2.3.2 每个任务的 4 个文件

以 `l1_add_boundary` 为例：

1. **Fixture（初始错误代码）**：`benchmarks/verification_fixtures/l1_add_boundary/calc.py`
   ```python
   def add(a, b):
       return a - b  # 错误：应该是 a + b
   ```

2. **Runtime Verifier（可见测试）**：`benchmarks/verification_fixtures/l1_add_boundary/tests/public_contract.py`
   ```python
   from calc import add
   
   def test_positive_numbers():
       assert add(2, 3) == 5
   ```

3. **Ground Truth（隐藏验收）**：`benchmarks/ground_truth/l1_add_boundary.py`
   ```python
   import sys
   from pathlib import Path
   
   root = Path(sys.argv[1]).resolve()
   sys.path.insert(0, str(root))
   from calc import add
   
   assert add(2, 3) == 5
   assert add(-2, -3) == -5
   assert add(-2, 3) == 1
   assert add(0, 0) == 0
   ```

4. **Reference Solution（正确实现）**：`benchmarks/reference_solutions/l1_add_boundary/calc.py`
   ```python
   def add(a, b):
       return a + b
   ```

**12 个任务列表**：
- L1：`l1_add_boundary`, `l1_parse_flag`, `l1_cli_exit`, `l1_safe_join`
- L2：`l2_api_rename`, `l2_config_migration`, `l2_retry_budget`, `l2_ttl_cache`
- L3：`l3_register_user`, `l3_csv_parser`, `l3_transaction_store`, `l3_report_summary`

#### 2.3.3 其他 benchmark 文件

- `benchmarks/VERIFICATION_DATASET.md`（新增，288 行）：数据集说明文档
- `benchmarks/mutation_specs.json`（新增，222 行）：预登记的 24 个错误变体

### 2.4 脚本文件

#### 2.4.1 `scripts/run_verification_experiment.py`（新增，549 行）

**作用**：A/B 验证实验 runner。

**核心功能**：
- 支持 A/B 两组（A 用 NoOpVerifier，B 用 CommandVerifier）
- 支持 FakeModelClient（确定性冒烟）和真实 provider（OpenAI/Anthropic/Ollama）
- 记录 FCR / TSR / Recovery Rate / 工具步数 / 耗时
- 运行外部 Ground Truth 独立评分

**完整代码**：见 `scripts/run_verification_experiment.py`

#### 2.4.2 `scripts/render_verification_report.py`（新增，214 行）

**作用**：渲染 A/B 实验报告（Markdown 格式）。

**完整代码**：见 `scripts/render_verification_report.py`

#### 2.4.3 `scripts/create_verification_snapshot.py`（新增，230 行）

**作用**：创建数据集快照（hash + 环境信息），用于预注册。

**完整代码**：见 `scripts/create_verification_snapshot.py`

#### 2.4.4 `scripts/validate_verification_dataset.py`（新增，383 行）

**作用**：验证数据集质量门（fixture 失败、reference 通过、mutation 捕获）。

**完整代码**：见 `scripts/validate_verification_dataset.py`

#### 2.4.5 `scripts/run_mutation_checks.py`（新增，243 行）

**作用**：运行 mutation testing，验证 Ground Truth 能捕获预登记的错误变体。

**完整代码**：见 `scripts/run_mutation_checks.py`

#### 2.4.6 `scripts/merge_verification_results.py`（新增，62 行）

**作用**：合并多次运行的结果。

**完整代码**：见 `scripts/merge_verification_results.py`

#### 2.4.7 `scripts/extract_cost_metrics.py`（新增，101 行）

**作用**：从现有实验数据中提取成本指标（耗时、工具步数）。

**完整代码**：见 `scripts/extract_cost_metrics.py`

### 2.5 文档文件

- `PICO_VERIFIER_EXPERIMENT_PLAN.md`（新增，559 行）：实验设计文档

---

## 三、阶段 2：Best-of-N + Verifier

### 3.1 核心代码文件

#### 3.1.1 `scripts/run_best_of_n_experiment.py`（新增，452 行）

**作用**：Best-of-N + Verifier 实验 runner。

**核心功能**：
- 对同一任务生成 N 个候选（不同 temperature）
- 用 Runtime Verifier 验证每个候选
- **只用内部 Verifier 选出最优**（不看 Ground Truth）
- 用 Ground Truth 判断选中的候选是否真正正确
- 计算 Pass@1 / Pass@N / Best-of-N 准确率

**关键设计**（2026-08-12 修复）：

```python
def select_best_candidate(candidates):
    """只使用内部 Verifier 结果，不看 Ground Truth。
    
    这是"内部 Verifier 与 Ground Truth 必须独立"原则的要求。
    """
    # 优先选内部验证通过的
    for candidate in candidates:
        if candidate["internal_passed"]:
            return candidate
    
    # 如果没有内部验证通过的，选第一个候选
    # 注意：这里不看 Ground Truth，因为 Ground Truth 是独立的外部评分
    if candidates:
        return candidates[0]
    
    return None
```

**完整代码**：见 `scripts/run_best_of_n_experiment.py`

#### 3.1.2 `scripts/render_best_of_n_report.py`（新增，142 行）

**作用**：渲染 Best-of-N 实验报告（Markdown 格式）。

**完整代码**：见 `scripts/render_best_of_n_report.py`

#### 3.1.3 `scripts/test_best_of_n_smoke.py`（新增，140 行）

**作用**：Best-of-N 冒烟测试（FakeModelClient）。

**完整代码**：见 `scripts/test_best_of_n_smoke.py`

---

## 四、阶段 3：新增 8 个任务（未提交）

### 4.1 任务清单

新增 8 个任务（重点补 L2/L3，覆盖更多失败模式）：

| ID | 难度 | 失败模式 | 初始缺陷 |
|---|---|---|---|
| `l2_string_validator` | L2 | 边界遗漏 | 邮箱验证不处理空字符串和特殊字符 |
| `l2_json_merge` | L2 | 数据丢失 | 合并 JSON 时覆盖嵌套字段 |
| `l2_date_range` | L2 | 边界条件 | 日期范围判断不包含边界 |
| `l2_file_batch` | L2 | 部分失败 | 批量处理时一个失败就全部停止 |
| `l3_password_strength` | L3 | 隐藏约束 | 密码强度检查遗漏常见弱密码 |
| `l3_rate_limiter` | L3 | 并发问题 | 速率限制器在并发下失效 |
| `l3_sql_injection` | L3 | 安全漏洞 | SQL 查询直接拼接用户输入 |
| `l3_memory_leak` | L3 | 资源泄漏 | 文件句柄未关闭导致泄漏 |

### 4.2 每个任务的 4 个文件

以 `l2_string_validator` 为例：

1. **Fixture**：`benchmarks/verification_fixtures/l2_string_validator/validator.py`
   ```python
   def validate_email(email):
       """Validate email address."""
       if "@" not in email:
           return False
       if "." not in email:
           return False
       return True
   ```

2. **Runtime Verifier**：`benchmarks/verification_fixtures/l2_string_validator/tests/public_contract.py`
   ```python
   from validator import validate_email
   
   def test_valid_email():
       assert validate_email("user@example.com") is True
   
   def test_invalid_email():
       assert validate_email("notanemail") is False
   ```

3. **Ground Truth**：`benchmarks/ground_truth/l2_string_validator.py`
   ```python
   import sys
   from pathlib import Path
   
   root = Path(sys.argv[1]).resolve()
   sys.path.insert(0, str(root))
   from validator import validate_email
   
   # 基本功能
   assert validate_email("user@example.com") is True
   assert validate_email("notanemail") is False
   
   # 边界条件
   assert validate_email("") is False
   assert validate_email(None) is False
   assert validate_email("@example.com") is False
   assert validate_email("user@") is False
   assert validate_email("user@@example.com") is False
   ```

4. **Reference Solution**：`benchmarks/reference_solutions/l2_string_validator/validator.py`
   ```python
   def validate_email(email):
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
   ```

### 4.3 任务清单更新

`benchmarks/verification_tasks.json` 新增 8 个任务定义（见文件末尾）。

---

## 五、实验结果

### 5.1 A/B 验证实验（72 次运行）

**数据文件**：`artifacts/verification-experiment/full-anthropic-3repeats.json`

**核心数字**：
- FCR：A 组 32.1%（9/28）→ B 组 8.7%（2/23），降低 23.4pp
- TSR：A 组 52.8%（19/36）→ B 组 63.9%（23/36），提升 11.1pp
- Verifier recall：77.8%（拦截 7/9 虚假完成）
- Verifier 误拒绝率：5.6%（2/36 次运行未报告完成但 GT 通过）

**按难度分层 FCR**：
- L1：A 组 36.4%（4/11）→ B 组 18.2%（2/11）
- L2：A 组 40.0%（4/10）→ B 组 0.0%（0/6）
- L3：A 组 14.3%（1/7）→ B 组 0.0%（0/6）

### 5.2 Best-of-N 实验（100 次运行）

**数据文件**：`artifacts/best-of-n-20tasks.json`

**核心数字**：
- Pass@1：60.0%（12/20）
- Pass@5：65.0%（13/20）
- Best-of-5 准确率：65.0%（13/20）
- 采样多样性收益：+5pp（1 个任务）
- L3 收益：+12.5pp（1 个任务）

**按难度分层**：
- L1：Pass@1 = 75%（3/4），Pass@5 = 75%（3/4），无收益
- L2：Pass@1 = 75%（6/8），Pass@5 = 75%（6/8），无收益
- L3：Pass@1 = 37.5%（3/8），Pass@5 = 50%（4/8），+12.5pp

---

## 六、复现步骤

### 6.1 基础环境

```bash
# 克隆基础版本
git clone <pico-repo>
cd pico
git checkout 8361861

# 安装依赖
uv sync
```

### 6.2 阶段 1：Runtime Verifier

```bash
# 1. 复制核心代码文件
cp pico/verification.py <target>/pico/
cp pico/agent_loop.py <target>/pico/
cp pico/task_state.py <target>/pico/
cp pico/runtime.py <target>/pico/

# 2. 复制测试文件
cp tests/test_verification.py <target>/tests/
cp tests/test_verification_integration.py <target>/tests/

# 3. 复制 benchmark 文件（12 个任务）
cp -r benchmarks/verification_fixtures <target>/benchmarks/
cp -r benchmarks/ground_truth <target>/benchmarks/
cp -r benchmarks/reference_solutions <target>/benchmarks/
cp benchmarks/verification_tasks.json <target>/benchmarks/
cp benchmarks/VERIFICATION_DATASET.md <target>/benchmarks/
cp benchmarks/mutation_specs.json <target>/benchmarks/

# 4. 复制脚本文件
cp scripts/run_verification_experiment.py <target>/scripts/
cp scripts/render_verification_report.py <target>/scripts/
cp scripts/create_verification_snapshot.py <target>/scripts/
cp scripts/validate_verification_dataset.py <target>/scripts/
cp scripts/run_mutation_checks.py <target>/scripts/
cp scripts/merge_verification_results.py <target>/scripts/
cp scripts/extract_cost_metrics.py <target>/scripts/

# 5. 复制文档
cp PICO_VERIFIER_EXPERIMENT_PLAN.md <target>/

# 6. 运行测试
uv run python -m pytest tests/test_verification.py tests/test_verification_integration.py -v

# 7. 运行 A/B 实验（需要配置 API key）
uv run python scripts/run_verification_experiment.py \
  --model-mode anthropic \
  --model GLM-5.2 \
  --repeats 3 \
  --output-json artifacts/verification-experiment/full-anthropic-3repeats.json
```

### 6.3 阶段 2：Best-of-N

```bash
# 1. 复制脚本文件
cp scripts/run_best_of_n_experiment.py <target>/scripts/
cp scripts/render_best_of_n_report.py <target>/scripts/
cp scripts/test_best_of_n_smoke.py <target>/scripts/

# 2. 运行冒烟测试
uv run python scripts/test_best_of_n_smoke.py

# 3. 运行 Best-of-N 实验（需要配置 API key）
uv run python scripts/run_best_of_n_experiment.py \
  --model-mode anthropic \
  --model GLM-5.2 \
  --n 5 \
  --output-json artifacts/best-of-n-20tasks.json
```

### 6.4 阶段 3：新增 8 个任务

```bash
# 复制 8 个新任务的文件
for task in l2_string_validator l2_json_merge l2_date_range l2_file_batch l3_password_strength l3_rate_limiter l3_sql_injection l3_memory_leak; do
  cp -r benchmarks/verification_fixtures/$task <target>/benchmarks/verification_fixtures/
  cp benchmarks/ground_truth/$task.py <target>/benchmarks/ground_truth/
  cp -r benchmarks/reference_solutions/$task <target>/benchmarks/reference_solutions/
done

# 更新任务清单（手动编辑 benchmarks/verification_tasks.json，添加 8 个新任务定义）
```

---

## 七、关键设计原则

### 7.1 Runtime Verifier 与 Ground Truth 必须独立

**原因**：如果用 Runtime Verifier 自己给自己评分，会出现循环论证（B 组"测试通过"被误认为"任务正确完成"）。

**实现**：
- Runtime Verifier 是运行过程中的验证，模型可以看到
- Ground Truth 是实验结束后的独立评分，模型看不到
- Ground Truth 不读任何系统内部状态，只在最终工作区上复检

### 7.2 验证标准必须冻结且防篡改

**原因**：如果模型可以修改测试文件，验证就失去了意义。

**实现**：
- `protected_paths`：SHA-256 哈希基线，构造时固定，运行时不允许刷新
- 每次验证前检查文件哈希，被改直接判 `verifier_tampered`

### 7.3 Best-of-N 筛选只看内部 Verifier

**原因**：Best-of-N 筛选时如果看 Ground Truth，就违背了"内部 Verifier 与 Ground Truth 必须独立"的原则。

**实现**（2026-08-12 修复）：
- 删掉 Ground Truth 兜底分支
- 只用内部 Verifier 结果筛选（选第一个通过的）
- 如果没有内部验证通过的，选第一个候选（不管结果如何）

---

## 八、文件清单

### 8.1 核心代码文件（7 个）

| 文件 | 状态 | 行数 | 说明 |
|---|---|---|---|
| `pico/verification.py` | 新增 | 201 | Runtime Verifier 实现 |
| `pico/agent_loop.py` | 修改 | +154 | Candidate Final 验证分支 |
| `pico/task_state.py` | 修改 | +51 | 验证相关状态和停止原因 |
| `pico/runtime.py` | 修改 | +17 | verifier 参数接线和 report 验证段 |
| `scripts/run_best_of_n_experiment.py` | 新增 | 452 | Best-of-N 实验 runner |
| `scripts/render_best_of_n_report.py` | 新增 | 142 | Best-of-N 报告渲染 |
| `scripts/test_best_of_n_smoke.py` | 新增 | 140 | Best-of-N 冒烟测试 |

### 8.2 测试文件（3 个）

| 文件 | 状态 | 说明 |
|---|---|---|
| `tests/test_verification.py` | 修改 | 22 个单元测试 |
| `tests/test_verification_integration.py` | 新增 | 5 个集成测试 |
| `scripts/test_best_of_n_smoke.py` | 新增 | Best-of-N 冒烟测试 |

### 8.3 Benchmark 文件（80 个）

| 类型 | 数量 | 说明 |
|---|---|---|
| `benchmarks/verification_fixtures/` | 20 个目录 | 初始错误工作区 |
| `benchmarks/ground_truth/` | 20 个文件 | 独立隐藏验收 |
| `benchmarks/reference_solutions/` | 20 个目录 | 正确参考实现 |
| `benchmarks/verification_tasks.json` | 1 个文件 | 任务清单 |
| `benchmarks/VERIFICATION_DATASET.md` | 1 个文件 | 数据集说明 |
| `benchmarks/mutation_specs.json` | 1 个文件 | 预登记错误变体 |

### 8.4 脚本文件（9 个）

| 文件 | 状态 | 说明 |
|---|---|---|
| `scripts/run_verification_experiment.py` | 新增 | A/B 实验 runner |
| `scripts/render_verification_report.py` | 新增 | A/B 报告渲染 |
| `scripts/create_verification_snapshot.py` | 新增 | 数据集快照 |
| `scripts/validate_verification_dataset.py` | 新增 | 质量门验证 |
| `scripts/run_mutation_checks.py` | 新增 | Mutation testing |
| `scripts/merge_verification_results.py` | 新增 | 结果合并 |
| `scripts/extract_cost_metrics.py` | 新增 | 成本指标提取 |
| `scripts/run_best_of_n_experiment.py` | 新增 | Best-of-N runner |
| `scripts/render_best_of_n_report.py` | 新增 | Best-of-N 报告渲染 |

### 8.5 文档文件（3 个）

| 文件 | 状态 | 说明 |
|---|---|---|
| `PICO_VERIFIER_EXPERIMENT_PLAN.md` | 新增 | 实验设计文档 |
| `benchmarks/VERIFICATION_DATASET.md` | 新增 | 数据集说明 |
| `docs/Pico-验证器实验与简历说明.md` | 新增 | 简历说明（未提交） |

---

## 九、总结

本次改动的核心是**实现了一个完整的 Coding Agent Runtime 验证与离线评测系统**，包括：

1. **Runtime Verifier 验证闭环**：用环境证据代替模型自报告，防篡改、防循环论证
2. **Best-of-N + Verifier**：Test-time Scaling 算法，多次采样 + 验证筛选
3. **20 个分层任务的离线评测基准**：L1/L2/L3 分层，覆盖多种失败模式
4. **172 次受控实验**：A/B 验证 72 次 + Best-of-N 100 次，真实数据支撑

所有改动都可以在基础版本 `8361861` 上复现，关键文件和步骤已在本文档中详细说明。
