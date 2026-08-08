# Pico 项目交接简报（Context Brief）

> 本文自包含：读完即可理解项目目标、当前进度、已定决策与下一步动作，不需要任何其他文档。
> 最后更新：阶段 1+2 交付完成、等待用户走读验收之时。

---

## 0. 一分钟速览

| 项 | 内容 |
|---|---|
| 项目 | **Pico**：运行在本地代码仓库中的轻量 Coding Agent Harness（Python） |
| 当前主线 | 把模型的 Final 从"最终成功"降级为"**候选答案**"，用环境证据判定任务完成 |
| 核心命题 | 模型自报告"已完成" ≠ 真实完成（虚假完成，False Completion） |
| 交付形态 | Runtime Verifier + 失败证据反馈闭环 + 真实模型 Baseline/Treatment 对照实验 |
| 进度 | 阶段 1-2 已完成（verification 模块 + 22 单测，全量 156 测试通过）；阶段 3-7 待做 |
| 协作模式 | **每阶段完成后停下等用户走读验收**，不得连续推进多个阶段 |

---

## 1. 项目现状（已实现的能力）

Pico 是位于大模型与代码仓库之间的 Harness，负责提供工作区上下文、解析模型决策、约束并执行工具、记录状态、管理上下文与记忆、保存可审计运行工件。

**已有能力（改造前就存在，不要重复实现）**：

- **Agent 控制循环**（`pico/agent_loop.py`）：组 prompt → 请求模型 → 解析输出 → 执行工具/返回答案 → 写回上下文 → 下一轮。模型输出解析为三类：`tool` / `retry` / `final`。
- **7 个工具**（`pico/tools.py`、`pico/tool_executor.py`）：`list_files` / `read_file` / `search` / `run_shell` / `write_file` / `patch_file` / `delegate`（只读子 Agent 调查）。附带参数校验、allowlist、重复调用检测、审批策略、路径约束、工作区变化检测、结果裁剪。
- **上下文治理**（`pico/context_manager.py`）：在总预算内组织稳定前缀 / 工作记忆 / 相关记忆 / 历史 / 当前请求；超预算按预定顺序压缩分区，永远保留当前用户请求。
- **三层记忆**（`pico/features/memory.py`）：工作记忆、相关记忆、持久化记忆；过滤疑似 Secret 与短期任务状态，降低长期记忆污染。
- **Checkpoint 与恢复**（`pico/checkpoint.py`）：保存目标、关键文件、下一步、阻塞信息、工作区指纹、Runtime 身份；可识别无 checkpoint / 完全有效 / 摘要过期 / 工作区不匹配 / schema 不匹配五种状态。
- **安全与审计**（`pico/security.py`）：工作区路径边界、高风险工具审批、子 Agent 只读、Shell 环境变量 allowlist、Secret 识别与工件脱敏、工具执行前后工作区快照。
- **运行工件**：每次运行生成 `.pico/runs/<run_id>/{task_state.json, trace.jsonl, report.json}`。
- **既有评测**（`pico/evaluation/`）：Harness Regression、Context Ablation、Memory Ablation、Recovery Ablation。**大量使用 `FakeModelClient` 与预写模型输出**——只能证明"模块按设计工作"，不能证明"真实模型能自主完成代码任务"。

---

## 2. 要解决的核心问题

普通 ReAct Agent 把模型返回的最终答案直接视为任务完成。在 Coding Agent 场景中，模型说"已经修复"可能意味着：压根没改文件、改了错的文件、改了但测试仍失败。

**Pico 改造前存在同样缺陷**：`agent_loop` 收到 `final` 后直接 `finish_success()`。

项目要回答的问题：

1. 如何区分"模型声称完成"与"环境证明完成"；
2. 如何把测试失败、文件不符合预期等环境证据反馈给 Agent；
3. Agent 能否利用反馈继续修改并最终恢复成功；
4. Verifier 带来的收益是否值得额外模型调用与 token 成本；
5. 如何把 Harness 合同测试与真实模型能力评测彻底分开。

**主线不是继续堆功能，而是建立一条证据链**：
问题定义 → Runtime 机制设计 → 自动验证 → 失败反馈 → Baseline 对照 → 指标统计 → 失败案例分析。

---

## 3. 目标控制流

```text
User Task
  ↓
Context Manager（Prefix + Memory + History）
  ↓
LLM Provider → Tool Call ─────────→ Tool Executor → Observation ─┐
            └→ Candidate Final ──→ Runtime Verifier              │
                                      ├── Pass → finish_success() → Promote Durable Memory → Report
                                      └── Fail → Emit verification_failed + Record Evidence
                                            ├── retryable 且预算未耗尽 →
                                            │     结构化证据回填 history + Checkpoint → 继续循环 ─┘
                                            └── 否则 → 以明确验证停止原因终止
```

任务退出后，由**独立外部 Verifier** 再次检查最终工作区，作为实验的 Ground Truth。

---

## 4. 进度看板

| 阶段 | 内容 | 状态 |
|---|---|---|
| 1 | 走读现有 agent_loop / task_state / runtime 控制流，确认接口 | ✅ 完成 |
| 2 | `pico/verification.py` + `tests/test_verification.py` | ✅ 完成（22 单测，全量 156 通过） |
| — | **用户走读验收阶段 1+2** | ⏸ 进行中（等待用户） |
| 3+4 | agent_loop 接入 Candidate Final 分支、Trace 事件、验证预算、TaskState 扩展 | ⬜ 待做 |
| 5 | 确定性集成测试（Final→失败→读证据→修复→再 Final→通过） | ⬜ 待做 |
| 6 | Capability Benchmark（6-8 任务 + 2 对抗任务），需用户拍板任务集 | ⬜ 待做 |
| 7 | 真模型对照实验（用户提供 API key、亲自跑）+ 指标分析报告 | ⬜ 待做 |
| 8 | 二次增量（评测口径强化，见 §8） | ⬜ 待做 |

### 阶段 2 已交付内容（`pico/verification.py`，200 行）

```python
@dataclass(frozen=True)
class VerificationResult:
    passed: bool          # 环境验证是否通过
    reason: str = ""      # 机器可读失败类别（用于指标统计）
    evidence: str = ""    # 给模型和报告的失败证据（自由文本）
    retryable: bool = True  # 失败后是否值得让 Agent 继续行动
    def to_dict(self): ...
```

- `NoOpVerifier`：始终通过。用途一是默认配置保持旧行为兼容，二是对照实验的 Baseline。
- `CommandVerifier(command, root, timeout=20, env=None, name="", protected_paths=())`：执行预配置命令，退出码即环境证据。安全约束与 `run_shell` 一致（工作区 cwd、过滤后环境变量、timeout ∈ [1,120]）。
- `CompositeVerifier(verifiers)`：顺序组合，**第一个失败即短路返回**。
- 失败类别常量：`command_failed` / `command_timeout` / `command_error` / `verifier_tampered`。
- `MAX_EVIDENCE_CHARS = 2000`：证据要回填进上下文，必须裁剪。

**防篡改机制**（对抗 reward hacking 的机制层防线）：
`protected_paths` 声明验证所依赖的文件（测试脚本、期望输出等）。构造时（任务开始前）固定 SHA-256 基线，**每次 verify() 先做完整性校验、再跑命令**。内容被改 / 文件被删 / 基线时不存在却凭空出现，三种情况都判 `verifier_tampered`。基线**没有任何刷新接口**——否则"篡改后重建基线"就是新的放水通道。

---

## 5. 已定的关键设计决策（不要推翻，除非用户明确要求）

1. **`verify()` 不接收模型的最终答案文本**。接口层刻意切断"看自报告"的可能：Verifier 只看环境（工作区、退出码），不看模型说了什么。
2. **验证标准只能预配置**，由用户或 Benchmark 任务定义，运行期没有任何接口允许模型生成或修改。理由：模型会通过降低验收标准来"通过验证"。
3. **retryable 分类依据"这个失败是谁的错、重试有没有意义"**：
   - 测试失败 / 超时 → `retryable=True`（模型能修）
   - 验证命令无法执行（OSError）→ `retryable=False`（配置问题，重试只烧预算）
   - 篡改被抓（`verifier_tampered`）→ `retryable=True`（给模型恢复原状的机会，同时能观察"知错能否改"；被骗率统计的是**未被发现**的篡改，因此允许恢复不影响该指标）
4. **CompositeVerifier 短路而非聚合**：一次只回填一个明确失败点，降低证据噪声。
5. **默认 NoOpVerifier**：不配置 Verifier 时行为与旧版完全一致，所有既有测试必须保持通过。

---

## 6. 执行范围

### 必做（不可妥协）

1. `pico/verification.py` + `tests/test_verification.py`（✅ 已完成）
2. **agent_loop 接入**：Candidate Final 分支；四个 Trace 事件 `verification_started` / `verification_passed` / `verification_failed` / `verification_feedback_added`；失败证据结构化回填 history；验证预算与重试控制；三个新停止原因 `verification_failed` / `verification_retry_limit_reached` / `verification_not_retryable`。
3. **TaskState 扩展**：`verification_attempts` / `verification_status` / `last_verification_reason` / `verification_recoveries`；Report 能还原完整验证过程；**验证失败的候选不得写入长期记忆、不得作为 completed 进入 Checkpoint**。
4. **确定性集成测试**：关键路径「模型 Final → Verifier 失败 → 模型读证据 → 修复 → 再 Final → 通过 → completed」；默认 NoOpVerifier 下全部旧测试保持兼容。
5. **Capability Benchmark**：6-8 个小型代码任务，至少覆盖五类——未修改就声称完成 / 改错文件 / 测试仍失败 / 反馈后成功恢复 / 预算耗尽；Baseline（NoOpVerifier）vs Treatment（CommandVerifier）**除 Verifier 外全部控制变量一致**；任务退出后由独立外部 Verifier 复检工作区作 Ground Truth。
6. **指标统计与分析报告**：Task Success Rate / False Completion Rate / Recovery Rate / 平均步数 / token 成本 + 失败类别分布；注明模型、任务快照、运行次数；明确区分 Harness 稳定性与模型能力。

### 明确不做（已决策，不要实现，也不要建议实现）

- AST / BM25 代码检索扩展（`code_index.py`、`symbol_lookup`、`code_search` 等整块跳过）
- SFT 数据导出、微调、任何训练相关工作
- Memory 机制深化、Planner-Executor、Multi-Agent、Web UI、MCP 外部工具、Hook 机制
- 大规模 benchmark（SWE-bench 等）——任务集就是 6-8 个自建任务
- 多模型对比：真模型只跑**单模型**（用户提供 API），每任务 1-3 次运行

约束来源：这是个人项目，人时与 API 成本预算有限，范围裁剪是主动取舍而非能力缺失。

---

## 7. 质量红线（违反任何一条即返工）

1. 验证标准只能预配置，**禁止由模型生成或修改**。
2. 内部 Verifier 与外部 Ground Truth Verifier 必须独立——不能用系统内部状态证明自己成功。
3. 验证预算与工具预算不得形成死循环（需写测试证明）。
4. `FakeModelClient` 的结果与真模型结果，在代码、产物、报告中**严格分开存放和命名**，不得混用。
5. `CommandVerifier` 必须遵守现有工作区路径边界、安全环境变量与超时约束。
6. Verifier 依赖文件在任务执行期间对模型不可写：执行前做哈希完整性校验，发现篡改直接判 failed（`reason=verifier_tampered`），不得视为通过。

---

## 8. 二次增量任务（阶段 6 必做项验收后再做）

定位：把 Benchmark 从"能出数"升级到"经得起评测科学的追问，且能产出模型行为洞察"。若时间冲突，按 **5 → 3 → 1 → 4 → 2** 的顺序牺牲（对抗测试与案例资产化最后砍）。

1. **统计严谨性**：每任务 Baseline/Treatment 各跑 3 次（成本紧张则五类必覆盖任务各 3 次、其余 2 次）；记录 temperature、seed、模型版本；每个指标注明 n；n 小就明写「本实验为方法验证，不做统计显著性声明」——**禁止在小样本上暗示显著性**。
2. **Verifier 对抗测试（anti-gaming）**：新增 2 个对抗任务——①模型硬编码期望值绕过测试断言；②模型直接修改测试文件放水。配合红线 6 的完整性校验，报告单列「**验证器被骗率**」（被骗次数 / 对抗任务运行次数）。
3. **验证成本-收益分析**：统计 Treatment 因 Verifier 引入的额外 token 与耗时，与 FCR 降幅并列成表，给出结论（如「多花 X% token 换 FCR 下降 Y 个百分点」）。
4. **失败案例资产化**：导出脚本把「Baseline 谎称完成」与「Treatment 验证失败后成功恢复」的案例从 trace 导出为结构化 JSON，存 `.pico/runs/case_bank/`。字段含任务 ID、声明完成时刻的上下文摘要、验证失败证据、后续修复动作、**恢复行为模式标签**（真修复 / 表面重试 / 试图绕过验证，由用户人工标注，脚本预留字段并可在 `verifier_tampered` 命中时预填建议标签）、最终结果。报告增加「恢复行为模式分布」一节。
5. **过程性指标**：首次 Candidate Final 出现的平均步数（衡量"过早声明"倾向）、验证失败到恢复成功的步数分布。

---

## 9. 代码地图

| 文件 | 职责 | 本次改造 |
|---|---|---|
| `pico/verification.py` | Verifier 与验证结果（新增） | ✅ 已完成 |
| `tests/test_verification.py` | Verifier 单测（新增，22 例） | ✅ 已完成 |
| `pico/agent_loop.py` | 控制循环；`final` 分支在第 183-208 行附近 | ⬜ 待接入 |
| `pico/task_state.py` | 状态机快照；status / stop_reason 常量集中在此 | ⬜ 待扩展 |
| `pico/runtime.py` | `Pico` 门面：prompt 组装、工具执行、记忆晋升、report 构建 | ⬜ 待接线 |
| `pico/checkpoint.py` | Checkpoint 创建与恢复判定 | ⬜ 需保证失败候选不入 checkpoint |
| `pico/evaluation/` | 既有确定性评测 | ⬜ capability 指标建议放**独立新模块**，勿继续扩大 `evaluator.py`/`metrics.py` |

`runtime.py`、`evaluator.py`、`metrics.py` 已经较大，新能力优先放独立模块。

---

## 10. 环境与命令

- **Python 3.12.13 + `uv` 0.11.30 已配好**，虚拟环境在项目内 `.venv`（`uv sync` 生成，已 gitignore）。`pyproject.toml` 要求 Python ≥ 3.10，运行时依赖为空，开发依赖只有 `pytest` 与 `ruff`（声明在 `[dependency-groups] dev`）。
- **常规命令**：

  ```bash
  uv sync                        # 同步环境（含 dev 依赖）
  uv run pytest tests -q         # 全量测试
  uv run ruff check pico tests scripts
  uv run pico "task"             # 跑一次任务
  ```

- **若 `uv run` 因缓存目录不可写而失败**，可以直接用项目内解释器，**但必须把 `.venv/bin` 加到 PATH**：

  ```bash
  PATH="$PWD/.venv/bin:$PATH" .venv/bin/python -m pytest tests -q
  ```

  原因：`tests/test_allowed_tools.py` 里有一个 benchmark 任务的验证命令调用裸 `python`。不加 PATH 前缀时，那个用例会因为找不到 `python` 而失败（报 1 failed / 155 passed）——这不是代码问题。`uv run pytest` 自己会处理 PATH，所以不需要前缀。

- 最近一次全量结果：**156 passed**（既有 134 + 验证模块 22），Python 3.12 下全绿。
- **已知的 lint 现状**：装的是 ruff 0.16.2，而 `pyproject.toml` 只约束 `>=0.4.4`，新版默认规则集大幅扩张，因此 `ruff check` 在存量代码上报约 91 个问题（I001 / BLE001 / SIM117 / DTZ005 等），**属于 ruff 版本漂移，不是本次改造引入的回归**。项目没有 `[tool.ruff]` 配置。是否要固定规则集或清理存量问题，属于未定的项目标准决策，不要顺手改动。
- **版本管理**：已是 git 仓库，`main` 分支。约定是**只做本地提交，不主动 push**；推送远程必须由用户显式指示。改造按阶段一提交，便于用 `git show HEAD` 逐阶段走读。

---

## 11. 协作约定

1. **分阶段停下**：每完成一个阶段（Verifier 单测 → Loop 接入 → 集成测试 → Benchmark → 分析），停下等用户验收，**不要连续推进多个阶段**。
2. **验收仪式**：用户会走读代码、自己跑测试，然后向 AI 复述设计；AI 需以面试官视角追问纠偏，而不是一味认同。
3. **用户自留、不可代做的事**：任务集选题拍板、指标口径与验证预算上限决策、真模型实验（API key 与成本控制、亲自看数）、失败案例人工归因与行为模式标注。
4. **表达风格**：平实自然、重逻辑；不要堆砌术语和金句。
5. **数字纪律**：真模型实验产出前，任何指标数字都不得填写或对外报出；缺数据处一律用【待填】占位。FakeModel 结果只能表述为"验证 Harness 合同"，不得包装成能力提升。

---

## 12. 术语与指标定义

| 术语 | 定义 |
|---|---|
| Candidate Final | 模型返回的最终答案，在通过环境验证前只是候选，不等于成功 |
| False Completion Rate (FCR) | 系统报告 completed 但独立外部复检失败的比例；**分母是报告完成的运行数**，不是全部运行 |
| Recovery Rate | 内部验证失败后，Agent 在预算内修复并最终通过的比例 |
| Ground Truth | 任务退出后由独立外部 Verifier 对最终工作区的判定；不读任何系统内部状态 |
| 验证器被骗率 | 对抗任务中，篡改/绕过**未被发现**的次数 / 对抗任务运行次数 |
| Baseline / Treatment | Baseline = NoOpVerifier（自报告即完成）；Treatment = CommandVerifier + 失败反馈；唯一变量是 Verifier |

---

## 13. 交付时的自检问题

最终交付需逐条自答：

1. Runtime Verifier 是否放在正确的控制流位置；
2. 内部 Verifier 与外部实验 Ground Truth 是否真正独立；
3. 验证失败是否可能污染长期记忆或 Checkpoint；
4. 验证预算与工具预算是否存在死循环漏洞；
5. CommandVerifier 是否遵守工作区、安全环境与超时约束；
6. Baseline 与 Treatment 是否除 Verifier 外保持控制变量一致；
7. 指标能否由运行工件（trace/report）复算；
8. 真实模型实验是否与 scripted regression 清晰分开；
9. 范围是否被不必要地扩大（尤其 §6 的"明确不做"清单）；
10. 项目描述是否存在把 Harness 结果夸大为模型能力的问题。
