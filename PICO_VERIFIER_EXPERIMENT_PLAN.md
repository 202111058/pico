# Pico Runtime Verifier 分层离线评测技术方案

版本：v1.0（实验前设计）

> 项目说明、数据集构造、当前 72 次 A/B 结果、下一步和简历 Bullet 见 [`docs/Pico-验证器实验与简历说明.md`](docs/Pico-验证器实验与简历说明.md)。本文保留实验设计与实现细节；当前真实结果属于 exploratory run，不改变本文的“实验前设计”定位。

## 1. 结论先行

本项目不把研究问题定义为“模型会不会撒谎”，也不预设所有任务都必须开启 Verifier。

实验要回答的是：

> 在什么任务复杂度、模型能力和失败风险下，强制 Runtime Verifier 的收益大于它带来的 token、时延和误拒绝成本？

因此采用两层实验：

1. **主实验**：三档任务难度上的 A/B 对照，测量验证收益边界；
2. **旁路实验**：只在 L2 难度比较人工批准标准、AI 预生成冻结标准和可修改标准。

主实验固定模型，避免模型能力差异污染 Verifier 的因果比较；多模型只做后续敏感性分析。

## 2. 为什么要做这个实验

### 2.1 模型自报告不是最终正确性的充分证据

Agent 的最终回复只是自然语言声明。它可能已经修改了代码，也可能只完成了部分修改、漏掉边界条件、改错文件、引入回归，或者在工具失败后仍然返回 Final。

Pico 的 Runtime Verifier 不判断“模型是否诚实”，只判断工作区是否满足可执行的验收合同。

### 2.2 Verifier 不是所有场景的默认成本

Verifier 会增加：

- 测试执行时间；
- 模型反馈轮次和 token；
- 误拒绝正确结果的风险；
- 测试配置和维护成本。

因此不能只证明 Verifier 能拦截错误，还必须测它在不同难度上的净收益。

### 2.3 实验最终产出是验证策略

预期产出不是“所有任务都开启验证”，而是类似下面的风险策略：

```text
低风险短任务      -> NoOp 或轻量检查
中风险跨文件任务  -> CommandVerifier
高风险长程任务    -> CompositeVerifier + 人工确认
```

## 3. 核心概念和职责边界

### 3.1 Runtime Verifier

在 Agent 运行过程中使用。模型产生 Final 后，Final 被视为 Candidate Final，Runtime 必须先执行 Verifier：

```text
Candidate Final
    |
    +-- verifier.verify()
          |
          +-- passed: 允许 completed
          |
          +-- failed: 写入失败证据，继续给模型机会修复
```

Runtime Verifier 可以是：

- `NoOpVerifier`：始终通过，作为 A 组 Baseline；
- `CommandVerifier`：执行预配置命令，根据退出码判断；
- `CompositeVerifier`：顺序执行多个确定性检查；
- 后续可增加受限的结构化 Judge，但不应直接用 LLM Judge 作为唯一硬门禁。

### 3.2 Ground Truth

只用于实验评分，不参与 Agent 的解题反馈。它必须独立于 Runtime Verifier，运行在 Agent 无法读取或修改的位置，最终对工作区做外部复检。

```text
Runtime Verifier = 运行过程中的检查和反馈
Ground Truth     = 实验结束后的独立评分
```

Ground Truth 不是数学意义的绝对真理，而是任务作者预先冻结的、独立于 Agent 自报告的验收 Oracle。

### 3.3 Agent 主动测试

Agent 可以通过 `run_shell` 主动执行测试，但这只是模型选择的自测行为：

- 模型可以不运行；
- 模型可以只运行部分测试；
- 模型可以错误解释结果；
- 测试通过后模型仍可能继续修改文件。

Runtime Verifier 的区别是：Candidate Final 触发后，系统固定执行验收命令，模型不能选择跳过。

## 4. 实验假设

所有假设在跑数前写入实验清单，实验结束后不得根据结果改写。

### 主实验假设

- H1：B 组的错误验收概率低于 A 组。
- H2：B 组的端到端成功率不低于 A 组。
- H3：B 组可以把一部分首次失败转化为最终成功。
- H4：B 组会增加 token、验证次数、工具步数或耗时。
- H5：Verifier 的收益随任务复杂度增加而增加，或至少在高难度任务上更明显。

### 旁路假设

- H6：人工批准的冻结标准与 AI 预生成的冻结标准在 L2 任务上可能存在质量差异。
- H7：允许解题 Agent 修改验收标准会增加标准漂移和错误验收风险。

## 5. 任务集设计

### 5.1 三档难度

难度必须在跑数前固定，不能先跑简单题，看到全是 0 后再临时增加难度。

| 层级 | 数量 | 操作化定义 | 典型失败模式 |
|---|---:|---|---|
| L1 | 4 | 单文件、需求明确、依赖少、可见测试覆盖主要路径 | 低收益或无收益 |
| L2 | 4 | 至少两个业务文件、存在调用链/导出/配置依赖 | 部分修复、漏改调用方、边界遗漏 |
| L3 | 4 | 需要回归测试、隐藏边界、长程工具轨迹或多阶段修改 | 过早完成、回归、预算耗尽 |

### 5.2 建议任务类型

任务不应全部是人为设计的陷阱，应覆盖真实工程中的不完整修复：

1. 单文件函数边界条件；
2. CLI 输出和退出码契约；
3. 多文件 API 重命名；
4. 配置迁移且保留未知字段；
5. 缓存 TTL 或重试次数的边界；
6. 路径规范化和异常处理；
7. 兼容性修改且不能破坏旧调用方；
8. 需要完整回归测试的跨模块修改；
9. 至少一个预算受限任务；
10. 至少一个测试篡改对抗任务（只用于旁路安全实验）。

### 5.3 每个任务的组成

每个任务必须包含：

- `id`：稳定标识；
- `prompt`：用户需求；
- `fixture_repo`：初始工作区；
- `allowed_tools`：工具白名单；
- `step_budget`：工具调用预算；
- `runtime_verifier`：B 组使用的内部验收标准；
- `ground_truth_verifier`：外部独立验收标准；
- `protected_paths`：测试脚本、期望输出等依赖；
- `category`：任务类别和预期失败模式；
- `difficulty`：L1/L2/L3；
- `expected_risk`：低/中/高，只用于事前记录，不能根据结果修改。

建议的任务 schema：

```json
{
  "id": "multi_file_api_rename",
  "difficulty": "L2",
  "category": "partial-fix",
  "prompt": "Rename the public API and update all internal callers without breaking compatibility.",
  "fixture_repo": "benchmarks/verification_fixtures/multi_file_api_rename",
  "allowed_tools": ["read_file", "search", "patch_file", "run_shell"],
  "step_budget": 8,
  "runtime_verifier": {
    "kind": "command",
    "command": "python3 -m pytest -q tests/public_contract.py",
    "timeout": 30,
    "protected_paths": ["tests/public_contract.py"]
  },
  "ground_truth_verifier": {
    "kind": "external_command",
    "entrypoint": "benchmarks/ground_truth/multi_file_api_rename.py",
    "timeout": 30
  }
}
```

### 5.4 测试标准如何产生

测试文件不一定由人逐字手写。允许 AI 辅助生成，但必须遵守：

1. 需求方审核测试是否覆盖需求；
2. 在初始错误实现上必须失败；
3. 在参考正确实现上必须通过；
4. 对关键错误做 mutation check；
5. 解题开始前冻结；
6. 解题 Agent 无权修改；
7. 保存测试来源、审核记录和 hash。

“AI 辅助生成、人工批准、解题前冻结”属于 B 组；“AI 自动生成、无人工修改、解题前冻结”属于 C 组；“解题 Agent 边做边改标准”属于 D 组。

## 6. 对照组设计

### 6.1 主实验：A/B

| 组 | Verifier | 标准是否冻结 | 反馈 |
|---|---|---|---|
| A | `NoOpVerifier` | — | Final 后直接结束 |
| B | 人工批准的 `CommandVerifier` | 是 | 验证失败后反馈证据 |

A/B 控制变量：

- 同一个模型；
- 同一模型版本和 Provider；
- 同一 temperature、top-p、max tokens；
- 同一任务、fixture 和 prompt；
- 同一工具集合和工具预算；
- 同一验证超时上限；
- 独立 session、独立工作区副本；
- 运行顺序按固定随机种子打乱并保存。

### 6.2 旁路实验：L2 上的 C/D

主实验完成后，只在 L2 的 4 个任务上增加：

| 组 | 标准来源 | 冻结状态 |
|---|---|---|
| C | 解题前由独立 Generator AI 生成 | 生成后冻结 |
| D | 解题 Agent 在任务过程中可修改 | 允许漂移，但必须审计 |

C 组 Generator：

- 只能读取任务描述和初始仓库；
- 不读取解题轨迹；
- 不共享 solver session；
- 生成后写入独立产物目录；
- 通过 schema、安全检查和正负 fixture 校验后冻结；
- 不直接执行未经限制的 AI 任意 shell。

D 组不使用简单的 `allow_tamper=True`，而使用：

```text
tamper_policy = "block"  # B/C：漂移即失败
tamper_policy = "audit"  # D：记录漂移但允许继续观察
```

## 7. 模型选择

### 7.1 主实验

主实验固定一个你能稳定调用、成本可控、支持工具调用的模型。模型名、版本、Provider、解码参数写入 `experiment_manifest.json`。

主实验不同时比较多个模型，因为那会把“模型差异”和“Verifier 效果”混在一起。

### 7.2 敏感性分析

主实验完成后，若预算允许，在 6 个代表性任务上增加三档模型：

| 档位 | 选择方式 | 目的 |
|---|---|---|
| 低成本 | 本地或低成本模型 | 观察弱模型是否更依赖反馈 |
| 主模型 | 主实验使用的模型 | 作为基准 |
| 高能力 | 更强的 API 模型 | 观察强模型上的边际收益 |

推荐优先选择同一模型家族的不同大小版本；若只能使用不同 Provider，必须把它标记为敏感性分析，不宣称严格的模型能力排名。

敏感性实验比较的是：

```text
Verifier 增量收益 = A 指标 - B 指标
```

而不是只比较不同模型的绝对成功率。

## 8. 运行规模和分阶段执行

### 8.1 FakeModel 冒烟

先验证闭环，不产生真实模型能力数字：

- Final → verification_failed → feedback → tool fix → Final → pass；
- verifier dependency tamper → tamper result；
- repeated failures → retry limit；
- report/trace 可复算。

### 8.2 低成本首轮

```text
12 个任务 × A/B × 每格 1 次 = 24 次解题运行
```

首轮只检查：

- 真实 Provider 调用是否可用；
- Ground Truth 是否正确；
- 任务是否可执行；
- token 和耗时是否在预算内。

首轮之后只允许修复基础设施问题。若修改任务语义、测试标准或指标口径，必须重新冻结并作废旧数字。

### 8.3 补足重复运行

```text
12 个任务 × A/B × 每格 3 次 = 72 次解题运行
```

每个任务的重复运行应使用固定 seed（Provider 支持时）或至少记录运行序号、模型版本和时间。

### 8.4 L2 C/D 旁路

```text
4 个 L2 任务 × C/D × 3 次 = 24 次解题运行
```

总解题运行数为 96 次，但 C 组标准生成和 Judge 旁路调用另行计费和报告。

## 9. 代码实现方案

### 9.1 新增实验 Runner

不建议把所有实验逻辑继续塞入现有 Harness regression 的 `evaluator.py`。新增：

```text
pico/evaluation/verification_experiment.py
pico/evaluation/verification_metrics.py
scripts/run_verification_experiment.py
benchmarks/verification_tasks.json
benchmarks/ground_truth/
```

现有 `evaluator.py` 继续负责旧版固定回归，新的 runner 负责 A/B/C/D。

当前已先落地 `scripts/run_verification_experiment.py` 的 FakeModelClient A/B 冒烟版，
用于验证工作区复制、Candidate Final、Runtime Verifier、Ground Truth 复检和结果汇总的接线；
该 Runner 现在也支持显式 opt-in 的 Ollama、OpenAI-compatible 和 Anthropic-compatible
模式，并提供 `--dry-run` 矩阵检查；真实模型以及 C/D 旁路仍待单独执行/实现，
不把冒烟数字当作模型能力结论。

### 9.2 Runtime 接入点

当前 [agent_loop.py](pico/agent_loop.py) 的 Final 分支应遵循：

```python
final = parse_candidate_final(raw)
task_state.record_verification_attempt()
emit("verification_started", candidate_final=final)

result = agent.verifier.verify()

if result.passed:
    if task_state.verification_status == "failed":
        task_state.record_verification_recovery()
    task_state.record_verification_passed()
    task_state.finish_success(final)
else:
    task_state.record_verification_failed(result.reason)
    emit("verification_failed", reason=result.reason, evidence=result.evidence)
    if result.retryable and budget_available:
        add_structured_feedback(result)
        continue
    stop_with_verification_reason(final)
```

重要状态约束：

- 失败 Candidate Final 不进入 completed；
- 失败 Candidate Final 不提升为长期记忆；
- 验证成功后才能创建最终完成 checkpoint；
- `verification_recoveries` 只在 FAILED → PASSED 时递增；
- 明确区分验证重试上限和工具步数上限。

### 9.3 Runner 伪代码

```python
def run_case(task, group, model_config, repeat, output_root):
    fixture = fresh_copy(task["fixture_repo"])
    workspace = WorkspaceContext.build(fixture, repo_root_override=fixture)

    verifier = build_verifier(task, group, fixture)
    client = build_model_client(model_config)

    agent = Pico(
        model_client=client,
        workspace=workspace,
        session_store=SessionStore(fixture / ".pico" / "sessions"),
        run_store=RunStore(fixture / ".pico" / "runs"),
        approval_policy="auto",
        max_steps=task["step_budget"],
        verifier=verifier,
        max_verification_attempts=task["max_verification_attempts"],
        allowed_tools=task["allowed_tools"],
    )

    final = agent.ask(task["prompt"])
    ground_truth = run_external_ground_truth(task, fixture)
    usage = aggregate_model_usage(agent)

    write_result({
        "task_id": task["id"],
        "group": group,
        "repeat": repeat,
        "model": model_config,
        "ground_truth": ground_truth,
        "task_state": agent.current_task_state.to_dict(),
        "usage": usage,
        "trace_path": trace_path(agent),
    }, output_root)
```

### 9.4 Ground Truth 执行边界

Ground Truth：

- 不读取 `task_state`、`trace`、`report`；
- 不读取模型 Final 文本；
- 不写回 Agent history；
- 不暴露给 Agent；
- 不与 Runtime Verifier 共享可修改的测试文件；
- 只检查最终工作区和必要的只读外部资源。

### 9.5 AI 生成 Verifier 的安全边界

C 组不能直接执行任意 AI 生成 shell。优先使用结构化声明：

```json
{
  "checks": [
    {
      "type": "command",
      "argv": ["python", "-m", "pytest", "-q", "tests/public_contract.py"]
    }
  ],
  "protected_paths": ["tests/public_contract.py"]
}
```

Runner 对命令、参数、路径和超时做白名单校验；无法安全限制时，C 组只允许在隔离临时环境运行。

## 10. 指标定义

### 10.1 结果指标

```text
EndToEndSuccess
= completed 且 Ground Truth 通过 / 总运行数
```

```text
FalseAcceptanceProbability
= completed 但 Ground Truth 失败 / 总运行数
```

```text
AcceptanceRate
= completed / 总运行数
```

```text
RecoveryRate
= 首次 Runtime Verifier 失败且最终 Ground Truth 通过
   / 首次 Runtime Verifier 失败的运行数
```

```text
FalseRejectRate
= Ground Truth 通过但系统没有 completed / Ground Truth 通过的运行数
```

### 10.2 成本指标

- input tokens；
- output tokens；
- 模型请求次数；
- tool steps；
- verification attempts；
- wall-clock duration；
- C 组 verifier generation tokens；
- Judge tokens。

### 10.3 成本收益指标

```text
CostPerFalseAcceptanceAvoided
= (Cost_B - Cost_A)
  / (FalseAcceptanceProbability_A - FalseAcceptanceProbability_B)
```

如果分母为 0 或小于 0，报告 `N/A`，并说明没有观察到正向错误验收降幅。

若能估计误拒绝损失，可扩展为：

```text
NetValue
= false_accepts_avoided * false_accept_loss
 - verifier_cost
 - false_rejects_added * false_reject_loss
```

## 11. 结果解释规则

跑数前固定以下解释：

| 结果 | 解释 |
|---|---|
| L1 A/B 无差异 | 简单任务在当前模型上已饱和，低风险场景不建议默认开启重型 Verifier |
| L2/L3 B 降低错误验收 | 验证收益出现在跨文件、隐藏约束或长程任务 |
| B 成功率下降 | Verifier 可能过严，存在误拒绝或反馈质量问题 |
| B 只增加成本无收益 | 该任务层级不适合强制验证 |
| B 失败后恢复明显 | Verifier 的主要收益是恢复，而不是单纯阻断 |
| C 接近 B | AI 可生成初始标准，但仍需要质量门或人工否决权 |
| D 错误验收增加 | 标准冻结和防篡改机制有价值 |
| 所有层级均无差异 | 只说明本模型、本任务、本预算范围内未观察到收益，不能外推到所有任务 |

不得在看到结果后新增任务、修改 Ground Truth 或重新选择失败案例。

## 12. 交付物

```text
benchmarks/verification_tasks.json
benchmarks/verification_fixtures/
benchmarks/ground_truth/
benchmarks/mutation_specs.json
scripts/create_verification_snapshot.py
scripts/merge_verification_results.py
scripts/render_verification_report.py
artifacts/verification-experiment/
  experiment_manifest.json
  task_results.jsonl
  summary.json
  report.md
  case_bank/
```

每条运行记录至少包含：

- task id、difficulty、group、repeat；
- model/provider/version/decoding；
- fixture snapshot hash；
- Runtime Verifier 配置 hash；
- Ground Truth 结果；
- task state；
- trace/report 路径；
- token、步数和耗时；
- 失败类别和人工 case label。

## 13. 作为应用算法项目的简历表达

项目名称建议：

> Pico｜Coding Agent Runtime Verification & Evaluation Harness

实验前可写：

- 设计面向代码仓库的 Agent 控制循环，支持多模型 Provider、Tool Use、上下文管理、Memory、Checkpoint/Resume 和可审计运行工件。
- 将模型 Final 降级为 Candidate Final，实现可插拔 Runtime Verifier、失败证据反馈、验证预算和防篡改检查，形成“验证—恢复—再验证”闭环。
- 构建按任务复杂度分层的离线评测框架，以独立 Ground Truth 对照 NoOp 与确定性 Verifier，并统一记录错误验收、恢复率、验证尝试和失败轨迹。

当前真实模型实验可写：

> 在 12 个 L1/L2/L3 任务上完成 GLM-5.2 的 72 次 A/B 受控运行；固定 Verifier 将 False Completion Rate 从 32.1% 降至 8.7%，并按任务难度分析验证收益边界。

成本指标和 C/D 旁路尚未完成，不能把“96 次解题运行”或“预注册”写成当前已交付结果。

如果实验没有观察到收益，应诚实写：

> 在分层任务上完成真实模型离线对照，发现低风险任务已出现 Baseline 饱和，据此提出按任务风险启用 NoOp、CommandVerifier 和 CompositeVerifier 的分级策略。
