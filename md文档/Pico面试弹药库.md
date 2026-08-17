# Pico 面试弹药库

> 项目：Pico — 面向 Coding Agent 的 Runtime 验证与离线评测系统
> 角色：独立开发者 / 完整负责架构设计、算法实现、实验验证
> 时间：2026.07—2026.08
> 核验日期：2026-08-12
> 打磨进度：核心实验已完成（A/B 验证 72 次 + Best-of-N 100 次），三张牌+弹药卡+追问树+口径清单+简历写法均已写入；2026-08-12 修复 Best-of-N 筛选逻辑偷看 Ground Truth 的设计缺陷，补充 Verifier precision/recall 指标

---

## 〇 项目背景

> 面试时被问"这个项目是做什么的""为什么要做这个项目"时用这部分回答。

### 问题定义

Coding Agent（如 Claude Code、Codex）在完成任务后会输出"我已完成"的声明，但这个声明**不等于任务真正完成**。模型可能：
- 只改了部分代码就说完成
- 改错了文件
- 通过了可见测试但没覆盖隐藏边界
- 甚至修改了测试文件来"通过验证"

这不是模型"诚实不诚实"的问题，而是**系统如何判定完成状态**的问题。

### 研究问题

> 在什么任务难度和失败风险下，强制 Runtime Verifier 带来的错误验收下降，值得它增加的模型调用、测试耗时和误拒绝成本？

这不是一个"验证器永远有用"的假设，而是一个**成本-收益权衡**的研究问题。

### 核心价值

Pico 构建了一套**离线评测基准 + 受控实验框架**，回答三个问题：
1. **虚假完成有多严重**？（A 组 FCR = 32.1%，分母 = 报告完成的运行数 28 次）
2. **验证器能拦截多少**？（B 组 FCR = 8.7%，分母 = 报告完成的运行数 23 次，降低 23.4pp）
3. **验证的收益边界在哪**？（L2/L3 FCR 降到 0%，L1 收益中等）

### 和现有工作的区别

| 工作 | 区别 |
|---|---|
| SWE-bench | 用真实 GitHub issue，评估是终态离线打分；公开评测普遍用仓库测试而非模型自然语言回复判定成功，这本身说明自报告不是充分证据 |
| Claude Code | 有验证机制，但没有公开的成本-收益分析 |
| RLVR | 训练时用验证器，但推理时的验证策略研究很少 |

Pico 的定位是**推理时的验证策略研究**，不是训练时的 reward shaping。

---

## 〇 应答地图

| 面试官问什么 | 用哪份材料 | 讲多久 |
|---|---|---|
| "项目背景是什么/解决了什么问题" | 〇 项目背景 | ~1 min |
| "介绍一下你的项目" | 一 全景版 | ~2 min |
| "架构/方案怎么设计的" | 二 设计版 | ~1 min |
| "具体流程走一遍" | 三 流程版 | ~80 s |
| "验证器怎么工作的" | 卡① Runtime Verifier | 2~3 min |
| "Best-of-N 是什么" | 卡② Best-of-N + Verifier | 2 min |
| "实验结果怎么样" | 卡③ 实验结果 | 2~3 min |
| "Verifier 本身的质量怎么评估" | 卡④ Verifier precision/recall | 2 min |
| "成本-收益怎么分析" | 卡⑤ 成本-收益分析 | 2 min |
| "项目最难的地方是什么" | 卡⑥ 技术难点 | 1~2 min |
| "有什么不足/重来一遍会怎么做" | 卡⑦ 不足与改进 | 1 min |

### 临场纪律

1. 先讲问题和约束，再讲组件——不要从"我用了什么框架"开始。
2. 数字全部用真实的，且能报出分子分母。FCR 32.1% = 9/28，TSR 52.8% = 19/36。
3. 被问到"还没做"的部分，主动说"这是接下来的改进方向"，然后给出方案思路——诚实边界是加分项。
4. 区分"已实现"和"规划中"：A/B 验证和 Best-of-N 已完成，C/D 旁路实验和 Adaptive Verification 是改进方向。
5. 不要把 Best-of-N 说成"训练算法"——它是 test-time scaling，不需要训练。
6. 小样本声明：+5pp = 1 个任务（13/20 vs 12/20），L3 +12.5pp = 1 个任务（4/8 vs 3/8）。这是存在性证明，不做显著性声明。
7. FCR 口径依赖任务集设计：一律说"在本任务集口径下"，不声称是模型普适属性。

---

## 一 三张牌 · 全景版（~2 min）

> 应对："介绍一下你的项目"

Coding Agent 说"我已完成"时，系统该不该直接相信它？这不是一个理论问题——在我的实验里，如果不加验证，模型的虚假完成率高达 32.1%（9/28）。Pico 解决的就是这个问题：它是一个面向 Coding Agent 的 Runtime 验证与离线评测系统。

我在这个项目里做了两个核心实验。第一个是 A/B 验证实验：A 组在模型输出 Final 后直接接受，B 组强制执行 Runtime Verifier（跑 pytest 检查工作区），只有通过才接受。在 12 个分层任务、72 次受控运行上，B 组的虚假完成率从 32.1% 降到 8.7%（下降 23.4 个百分点），任务成功率从 52.8% 提升到 63.9%（提升 11.1 个百分点）。第二个是 Best-of-N 实验：对同一任务生成 5 个候选（不同 temperature），用 Verifier 选出最优。在 20 个任务、100 次运行上，Pass@5 从 60% 提升到 65%（提升 5 个百分点，即 1 个任务），其中 L3 复杂任务提升 12.5 个百分点（也是 1 个任务）。

整个系统的核心抽象是"Candidate Final 验证闭环"——模型输出 Final 后，系统不直接接受，而是强制执行环境验证（命令退出码作为客观证据），验证失败则把结构化失败证据回填给模型继续修复。这不是简单的"跑测试"，而是一个完整的"声明—验证—恢复—终态评分"流程。

技术上，我实现了完整的 Agent Runtime（工具白名单、上下文预算、Memory、Session Resume）、双层验证机制（可见 Runtime Verifier + 隐藏 Ground Truth）、防篡改机制（SHA-256 哈希基线）、以及 20 个分层任务的离线评测基准。所有实验代码和测试 27 项全部通过。

### 讲完这段可能被问

**Q: 验证器怎么工作的？**
→ 卡① Runtime Verifier

**Q: Best-of-N 是什么？和训练有什么区别？**
→ 卡② Best-of-N + Verifier

**Q: 实验结果具体数字是多少？**
→ 卡③ 实验结果

**Q: Verifier 本身的质量怎么评估？**
→ 卡④ Verifier precision/recall

---

## 二 三张牌 · 设计版（~1 min）

> 应对："架构/方案怎么设计的"
> 与全景版重叠的段落一字不差，只掐掉背景、换掉结尾。

这个系统最核心的一个抽象是"Candidate Final 验证闭环"——模型输出 Final 后，系统不直接接受，而是强制执行环境验证，验证失败则把结构化失败证据回填给模型继续修复。围绕这个抽象，系统分成几个模块：Agent Runtime 负责工具调用和状态管理；Runtime Verifier 负责运行过程中的强制验证；Ground Truth 负责实验结束后的独立评分；评测基准负责分层任务和 mutation quality gate。

设计上最核心的取舍有两个：一是 Runtime Verifier 和 Ground Truth 必须独立——如果用 Runtime Verifier 自己给自己评分，就会出现循环论证（B 组"测试通过"被误认为"任务正确完成"）；二是验证标准必须冻结且防篡改——如果模型可以修改测试文件，验证就失去了意义。可以展开讲，我拿一个真实例子把流程走一遍。

### 讲完这段可能被问

**Q: Runtime Verifier 和 Ground Truth 为什么要独立？**
→ 卡① Runtime Verifier

**Q: 防篡改怎么做的？**
→ 卡⑥ 技术难点

---

## 三 三张牌 · 流程版（~80 s）

> 应对："具体流程走一遍"

进来的是一个任务定义（prompt + fixture + verifier + ground truth）。首先，Agent 在一个独立的工作区副本里执行任务——读取代码、调用工具修改文件、输出 Candidate Final。

关键卡点在 Candidate Final 验证。Agent 输出 Final 后，AgentLoop 不直接接受，而是调用 Runtime Verifier。Runtime Verifier 先检查 protected_paths 的文件哈希是否被篡改（SHA-256 基线对比），然后执行预配置的验证命令（比如 `python3 -m pytest -q tests/public_contract.py`），根据退出码判断是否通过。如果通过，任务完成；如果失败，把失败证据（exit code + stdout + stderr）回填给 Agent，让它继续修复。

收尾闭环是 Ground Truth 评分。Agent 解题结束后，运行独立的 Ground Truth 脚本（比如检查 `add(-2, -3) == -5` 这样的隐藏边界），它不读任何系统内部状态，只在最终工作区上复检。这样可以测出"模型只是通过了可见测试，但没有真正完成任务"的情况。

### 讲完这段可能被问

**Q: 验证预算怎么控制？**
→ 卡① Runtime Verifier

**Q: 失败证据回填具体怎么做？**
→ 卡① Runtime Verifier

---

## 四 弹药卡

### 卡① Runtime Verifier：Candidate Final 验证闭环

#### 已核实口径

- Runtime Verifier 实现在 `pico/verification.py`，3 个类（NoOpVerifier、CommandVerifier、CompositeVerifier）
- Agent Loop 集成在 `pico/agent_loop.py`，Candidate Final 分支约 100 行
- TaskState 扩展在 `pico/task_state.py`，4 个验证字段 + 3 个停止原因
- 验证预算控制：`max_verification_attempts=2`（默认）
- 防篡改机制：SHA-256 哈希基线，构造时固定，运行时不允许刷新
- 测试覆盖：22 个单元测试 + 5 个集成测试，全部通过

模块分工：

1. **Agent Runtime**（`pico/runtime.py`）：工具调用、上下文管理、Memory、Session Resume
2. **Agent Loop**（`pico/agent_loop.py`）：主控制循环，Candidate Final 验证分支
3. **Runtime Verifier**（`pico/verification.py`）：CommandVerifier 执行验证命令，NoOpVerifier 作为 Baseline
4. **TaskState**（`pico/task_state.py`）：记录验证状态、尝试次数、恢复次数
5. **评测基准**（`benchmarks/`）：20 个分层任务，每个任务有 fixture、verifier、ground truth、reference

#### QA 对

**Q: Runtime Verifier 具体怎么工作的？**

Runtime Verifier 的核心是**用环境证据（命令退出码）代替模型自报告**。具体流程：

1. 模型输出 Candidate Final（比如"我修复好了"）
2. AgentLoop 调用 `verifier.verify()`
3. CommandVerifier 执行预配置的验证命令（比如 `python3 -m pytest -q tests/public_contract.py`）
4. 根据退出码判断：
   - `returncode == 0` → 验证通过
   - `returncode != 0` → 验证失败，返回失败证据（exit code + stdout + stderr）
5. 如果验证失败，把证据回填给模型，让它继续修复

关键设计：验证命令在任务开始前就固定下来，运行过程中没有任何接口允许模型修改它。这是"验证标准必须冻结"原则的体现。

**Q: 为什么需要 protected_paths？**

防止模型通过改测试文件来"通过验证"。具体做法：

1. 构造 CommandVerifier 时，记录 protected_paths 里所有文件的 SHA-256 哈希基线
2. 每次验证前，重新计算这些文件的哈希，和基线对比
3. 如果哈希不一致（文件被改、被删、凭空出现），直接判 `verifier_tampered`，不执行验证命令

这个机制在构造时就固定，之后没有任何接口能刷新基线——否则"篡改后重建基线"就成了新的放水通道。

**Q: 验证预算怎么控制？**

验证预算是 `max_verification_attempts`（默认 2 次）。具体逻辑：

1. 每次 Candidate Final 被 Verifier 检查，`verification_attempts += 1`
2. 如果验证失败且可重试（比如测试失败），把证据回填给模型，继续循环
3. 如果验证失败且不可重试（比如验证命令本身无法执行），直接终止
4. 如果 `verification_attempts > max_verification_attempts`，终止并报 `verification_retry_limit_reached`

这个预算和工具预算（`max_steps`）是独立的，不会形成死循环。

**Q: 失败证据回填具体怎么做？**

验证失败后，AgentLoop 把结构化的失败证据作为 user message 回填给模型：

```
Your previous answer was verified and the verification failed.
Reason: command_failed
Evidence:
exit_code: 1
stdout:
FAILED tests/public_contract.py::test_positive_numbers - assert -1 == 5
stderr:
(empty)
Please fix the issue and provide a new final answer.
```

这个证据包含：
- `reason`：机器可读的失败类别（command_failed / command_timeout / verifier_tampered）
- `evidence`：给模型看的自由文本（exit code + stdout + stderr，裁剪到 2000 字符）

模型看到这个证据后，可以继续调用工具修复代码，然后再次输出 Candidate Final。

**Q: Runtime Verifier 和 Ground Truth 为什么要独立？**

如果用 Runtime Verifier 自己给自己评分，会出现循环论证：

```
B 组测试通过
→ 所以 B 组成功
→ 因为 B 组测试通过
```

Ground Truth 是独立的、隐藏的验收标准，它：
- 不读取 `task_state`、trace 或模型最终回答
- 不参与 Agent 的反馈
- 位于 Agent 无法修改的位置
- 只读取最终工作区并返回通过/失败和证据

比如 Runtime Verifier 只检查 `add(2, 3) == 5`，但 Ground Truth 还检查 `add(-2, -3) == -5`。如果模型只修复了正数情况，Runtime Verifier 会通过，但 Ground Truth 会失败。这就是"虚假完成"的检测机制。

---

### 卡② Best-of-N + Verifier：Test-time Scaling 算法

#### 已核实口径

- Best-of-N 实现在 `scripts/run_best_of_n_experiment.py`，约 400 行
- 核心逻辑：生成 N 个候选（不同 temperature）→ 逐个验证 → 只用内部 Verifier 选出最优
- **2026-08-12 修复**：删掉 Ground Truth 兜底分支，筛选只看内部 Verifier 结果
- 指标：Pass@1（单次通过率）、Pass@N（N 次至少一次通过）、Best-of-N 准确率（选中的候选真正通过 Ground Truth）
- 实验规模：20 个任务 × 5 个候选 = 100 次运行
- 结果：Pass@1 = 60%（12/20），Pass@5 = 65%（13/20），Best-of-5 准确率 = 65%（13/20）
- **注意**：+5pp = 1 个任务（13/20 vs 12/20），L3 +12.5pp = 1 个任务（4/8 vs 3/8）。这是存在性证明，不做显著性声明。

#### QA 对

**Q: Best-of-N 是什么？和训练有什么区别？**

Best-of-N 是一种 **test-time scaling**（推理时扩展）算法，核心思想：

1. 对同一个任务，让模型生成 N 个不同的候选答案（通过多次采样，不同 temperature）
2. 用 Verifier 对每个候选答案验证
3. 选出最优候选（第一个通过内部验证的）

和训练算法（SFT/RLHF/GRPO）的区别：

| | Best-of-N + Verifier | 训练算法 |
|---|---|---|
| 属于 | 推理时算法 | 训练算法 |
| 需要 GPU | 不需要 | 需要 |
| 代码量 | ~400 行 | 200+ 行 |
| 时间成本 | 4-6h | 10-26h |
| 失败风险 | 低 | 高（reward 稀疏） |

Best-of-N 的优势是**不需要训练、不需要 GPU、失败风险低**，但代价是**成本是 Pass@1 的 N 倍**。

**Q: 多次采样怎么做的？**

通过调整 temperature 生成不同的候选：

```python
temperatures = [0.0, 0.2, 0.4, 0.6, 0.8]  # N=5
for i, temp in enumerate(temperatures):
    candidate = model.generate(prompt, temperature=temp)
    candidates.append(candidate)
```

temperature 越高，生成的候选越多样化。但太高会导致质量下降，所以通常在 0.0-0.8 之间。

**注意**：这不是标准的 Pass@k（标准做法是固定 temperature 采 n 个）。我的实现是 temperature 递增，严格说是"多 temperature 采样"。Pass@1 = 60% 是 temp=0 那一个候选的通过率，不是 5 个候选的平均通过率。

**Q: Verifier 筛选策略是什么？**

当前实现是"选第一个通过内部验证的"：

```python
def select_best_candidate(candidates):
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

**2026-08-12 修复**：旧版本有一个 Ground Truth 兜底分支（如果内部验证都没通过，选第一个 GT 通过的）。这违背了"内部 Verifier 与 Ground Truth 必须独立"的原则，已删除。

**Q: Pass@N 和 Best-of-N 准确率有什么区别？**

- **Pass@N**：N 次生成中至少一次通过 Ground Truth 的比例。这是采样多样性的收益上限。
- **Best-of-N 准确率**：选中的候选真正通过 Ground Truth 的比例。这是 Verifier 筛选能力。

如果 Best-of-N 准确率 = Pass@N，说明 Verifier 筛选完美（没有选错）。
如果 Best-of-N 准确率 < Pass@N，说明 Verifier 选错了（选了一个没通过的候选）。

在我的实验里，Best-of-5 准确率 = Pass@5 = 65%（13/20），说明 Verifier 筛选完美。

**Q: Best-of-N 适用于什么场景？**

适用场景：
- 对成功率要求高、成本不敏感的场景（如生产环境的关键任务）
- 模型能力边界附近的任务（Pass@1 在 40-70% 之间）
- 有可靠 Verifier 的任务（能准确判断候选质量）

不适用场景：
- 成本敏感的场景（Best-of-N 成本是 Pass@1 的 N 倍）
- 模型能力远超任务难度的场景（Pass@1 已接近 100%）
- 没有可靠 Verifier 的场景（无法判断候选质量）

在我的实验里，L1/L2 任务（简单/中等）的 Pass@1 已经 75%，Best-of-N 无收益；L3 任务（复杂）的 Pass@1 只有 37.5%，Best-of-N 收益 +12.5pp。

---

### 卡③ 实验结果：A/B 验证 + Best-of-N

#### 已核实口径

**A/B 验证实验**：
- 任务数：12 个（L1/L2/L3 各 4 个）
- 运行次数：12 任务 × 2 组 × 3 重复 = 72 次
- 模型：GLM-5.2
- 结果：FCR 32.1% → 8.7%（-23.4pp），TSR 52.8% → 63.9%（+11.1pp）
- **分母说明**：FCR 分母 = 报告完成的运行数（A 组 28 次，B 组 23 次）；TSR 分母 = 全部运行数（36 次）

**Best-of-N 实验**：
- 任务数：20 个（L1 4 个 + L2 8 个 + L3 8 个）
- 运行次数：20 任务 × 5 候选 = 100 次
- 模型：GLM-5.2
- 结果：Pass@1 = 60%（12/20），Pass@5 = 65%（13/20），Best-of-5 准确率 = 65%（13/20）
- **小样本声明**：+5pp = 1 个任务，L3 +12.5pp = 1 个任务。这是存在性证明，不做显著性声明。

#### QA 对

**Q: A/B 验证实验的核心数字是什么？**

| 指标 | A 组（无验证） | B 组（强制验证） | 差异 |
|---|---|---|---|
| **FCR**（虚假完成率） | 32.1%（9/28） | 8.7%（2/23） | **-23.4pp** |
| **TSR**（任务成功率） | 52.8%（19/36） | 63.9%（23/36） | **+11.1pp** |
| **工具步数** | 4.1 | 4.7 | +13% |
| **耗时** | 24.9s | 21.8s | -12% |

关键发现：
- B 组 FCR 降到 8.7%，说明验证器能拦截大部分虚假完成
- B 组 TSR 提升到 63.9%，说明验证器不只是拦截，还能帮模型自纠
- B 组工具步数只增加 13%，耗时反而降低 12%

**注意**：耗时降低 12% 不能当收益。B 组多跑 pytest、多 1 次模型调用却更快，唯一合理解释是 API 延迟噪声（n=36、单次 20 多秒）。这个数字只能当"成本没有显著增加"的证据，不能当"验证器让任务更快"的证据。

**Q: 按难度分层的 FCR 是什么？**

| 难度 | A 组 FCR | B 组 FCR | 差异 |
|---|---|---|---|
| **L1** | 36.4%（4/11） | 18.2%（2/11） | -18.2pp |
| **L2** | 40.0%（4/10） | 0.0%（0/6） | -40.0pp |
| **L3** | 14.3%（1/7） | 0.0%（0/6） | -14.3pp |

关键发现：
- L2/L3 的 B 组 FCR 降到 0%，说明验证器在复杂任务上完全拦截了虚假完成
- L1 的验证收益中等（-18.2pp），说明简单任务上模型虚假完成率本来就不算太高

**Q: Best-of-N 实验的核心数字是什么？**

| 指标 | 数值 | 说明 |
|---|---|---|
| **Pass@1** | 60.0%（12/20） | 单次生成通过率（temp=0） |
| **Pass@5** | 65.0%（13/20） | 5 次生成至少一次通过 |
| **Best-of-5 准确率** | 65.0%（13/20） | Verifier 筛选正确率 |
| **采样多样性收益** | +5.0pp | Pass@5 - Pass@1 |

按难度分层：
- L1（简单）：Pass@1 = 75%（3/4），Pass@5 = 75%（3/4），无收益
- L2（中等）：Pass@1 = 75%（6/8），Pass@5 = 75%（6/8），无收益
- L3（复杂）：Pass@1 = 37.5%（3/8），Pass@5 = 50%（4/8），+12.5pp

关键发现：
- L1/L2 任务的 Pass@1 已经很高（75%），多次采样无额外收益
- L3 任务的 Pass@1 较低（37.5%），多次采样收益显著（+12.5pp）
- Best-of-5 准确率 = Pass@5，说明 Verifier 筛选完美

**Q: 两个实验的关系是什么？**

两个实验是**互补关系**：

- A/B 验证实验证明**验证器有效**（降低虚假完成率 23.4pp）
- Best-of-N 实验证明**采样多样性 + 验证**能进一步提升成功率（+5pp）

A/B 实验回答的是"要不要验证"，Best-of-N 回答的是"验证之后还能怎么提升"。

**Q: 为什么 L3 任务的收益更大？**

L3 任务的特点是：
- 跨文件、隐藏约束、回归、长程工具轨迹
- 模型容易"局部改对，但整体没完成"
- 单次生成成功率低（37.5%）

在这种任务上：
- 验证器能拦截"部分修复"的情况（FCR 从 40% 降到 0%）
- 多次采样能覆盖更多可能的修复路径（Pass@5 从 37.5% 提升到 50%）

L1/L2 任务太简单，模型单次就能通过，验证和采样都无收益。

---

### 卡④ Verifier precision/recall：评估验证器本身的质量

#### 已核实口径

- Verifier recall：A 组虚假完成 9 次，B 组拦截住 7 次，recall = 7/9 = 77.8%
- Verifier 误拒绝率：B 组有 2 次运行未报告完成但 GT 通过，误拒绝率 = 2/36 = 5.6%
- 误拒绝案例：`l2_api_rename` repeat=2（stop=verification_failed）和 repeat=3（stop=step_limit_reached）

#### QA 对

**Q: Verifier 的 precision 和 recall 是什么？**

这是评估验证器本身质量的指标，不是评估模型的。

- **Verifier recall**（拦截率）：A 组有 9 次虚假完成（模型说完成但 GT 不通过），B 组拦截住了 7 次（B 组只有 2 次虚假完成），recall = 7/9 = 77.8%
- **Verifier 误拒绝率**：B 组有 2 次运行未报告完成但 GT 其实通过了（撞到验证预算上限或步数上限终止，工作区实际已经修好），误拒绝率 = 2/36 = 5.6%

这两个指标说明：
- 验证器能拦截 77.8% 的虚假完成（recall 较高）
- 验证器误拒绝率只有 5.6%（precision 较高）

**Q: 误拒绝的 2 次运行具体是什么情况？**

两次都是 `l2_api_rename` 任务：
- repeat=2：stop_reason = verification_failed（验证失败，预算耗尽）
- repeat=3：stop_reason = step_limit_reached（步数耗尽）

这两次运行的共同特点：模型在验证失败后继续修复，但还没修复完就撞到了预算上限。工作区实际上已经接近正确，但没有来得及通过验证。

**Q: 这个指标有什么意义？**

这把"我评了模型"升级成"我还评了我的评测工具"：
- FCR 32.1% → 8.7% 说明验证器对模型有效
- Verifier recall 77.8% 说明验证器本身拦截能力较强
- 误拒绝率 5.6% 说明验证器不会过度拦截

这是评测岗的母语——不只是报 FCR，而是报验证器的 precision/recall。

---

### 卡⑤ 成本-收益分析

#### 已核实口径

**A/B 验证实验的成本**：
- 工具步数：A 组 4.1，B 组 4.7（+13%）
- 模型调用次数：A 组 8.8，B 组 9.6（+9%）
- 耗时：A 组 24.9s，B 组 21.8s（-12%）

**Best-of-N 实验的成本**：
- API 调用次数：5 倍（N=5）
- 验证次数：5 倍
- 总耗时：5 倍

**注意**：耗时降低 12% 不能当收益，唯一合理解释是 API 延迟噪声（n=36、单次 20 多秒）。

#### QA 对

**Q: 验证器的成本是多少？**

从 A/B 实验看：
- 工具步数增加 13%（从 4.1 到 4.7）
- 模型调用次数增加 9%（从 8.8 到 9.6）
- 耗时反而降低 12%（从 24.9s 到 21.8s）

耗时降低的原因可能是 API 延迟噪声（n=36、单次 20 多秒），不能当收益。这个数字只能当"成本没有显著增加"的证据。

**Q: Best-of-N 的成本是多少？**

Best-of-N 的成本是 Pass@1 的 N 倍：
- N=5 时，API 调用次数是 5 倍
- 验证次数是 5 倍
- 总耗时是 5 倍

但收益是：
- Pass@5 从 60% 提升到 65%（+5pp，即 1 个任务）
- L3 任务从 37.5% 提升到 50%（+12.5pp，即 1 个任务）

**Q: 成本-收益怎么权衡？**

关键问题是：**验证收益是否大于成本？**

从实验数据看：
- A/B 验证：FCR 降低 23.4pp，TSR 提升 11.1pp，成本只增加 13%（工具步数）
- Best-of-N：Pass@5 提升 5pp（L3 +12.5pp），成本是 5 倍

结论：
- **验证器在 L2/L3 复杂任务上收益显著**（FCR 降到 0%），在 L1 简单任务上收益中等（FCR 降 18.2pp）
- **Best-of-N 只在 L3 复杂任务值得**（收益 12.5pp，成本 5 倍）

**Q: 什么场景用什么策略？**

基于实验数据，我建议的启用策略：

```
低风险任务（L1，Pass@1 > 70%）
  → 轻量验证或 NoOp
  → 不需要 Best-of-N

中风险任务（L2，Pass@1 在 50-70%）
  → 强制 CommandVerifier
  → 可选 Best-of-N（如果对成功率要求高）

高风险任务（L3，Pass@1 < 50%）
  → 强制 CommandVerifier + Best-of-N
  → 可能需要更强反馈机制
```

---

### 卡⑥ 技术难点

#### QA 对

**Q: 项目最难的地方是什么？**

最难的是**防篡改**和**循环论证**。

防篡改：模型可能会改测试文件来"通过验证"。我用 SHA-256 哈希基线来防止这个：在任务开始前记录测试文件的哈希，每次验证前检查是否被改。如果被改，直接判失败。这个机制在构造时就固定，之后没有任何接口能刷新基线——否则"篡改后重建基线"就成了新的放水通道。

循环论证：如果用 Runtime Verifier 自己给自己评分，那 B 组"测试通过"就会被误认为"任务正确完成"。所以我加了独立的 Ground Truth，它不读任何系统内部状态，只在最终工作区上复检。这样可以测出"模型只是通过了可见测试，但没有真正完成任务"的情况。

这两个设计都是为了保证实验的可信度。如果验证器可以被篡改，或者评估标准和训练信号混在一起，那实验结果就没有意义。

**Q: 验证预算和工具预算怎么避免死循环？**

验证预算（`max_verification_attempts`）和工具预算（`max_steps`）是独立的：

- 工具预算控制的是"模型最多调用多少次工具"
- 验证预算控制的是"模型最多声称完成多少次"

死循环的场景是：模型声称完成 → 验证失败 → 继续修复 → 再次声称完成 → 再次验证失败 → ...

避免死循环的方法：
1. 验证预算独立于工具预算（默认 2 次）
2. 验证失败后，模型必须调用工具修复代码，不能只是再次声称完成
3. 如果验证预算耗尽，任务终止并报 `verification_retry_limit_reached`

**Q: 为什么用退出码而不是解析输出？**

退出码是**环境证据**，不是模型的自报告。模型可以说"测试通过了"，但退出码不会撒谎。

具体来说：
- `returncode == 0` → 测试通过
- `returncode != 0` → 测试失败

这是"环境证据是外部信源"原则的体现。如果解析输出（比如检查 stdout 里有没有 "PASSED"），模型可以通过输出特定的文本来"骗过"验证器。

---

### 卡⑦ 不足与改进

#### QA 对

**Q: 项目有什么不足？**

三个主要不足：

1. **样本量偏小**：20 个任务对面试够用，但对学术论文不够。+5pp = 1 个任务，L3 +12.5pp = 1 个任务。这是存在性证明，不做显著性声明。如果要发论文，需要 50+ 任务和多个模型。
2. **Best-of-N 筛选策略简单**：当前是"选第一个通过内部验证的"，可以更复杂（按得分排序选最优）。
3. **没有 Adaptive Verification**：所有任务用同样的验证强度，可以根据任务难度动态调整。

**Q: FCR 32.1% 是不是你设计的可见/隐藏差距决定的？**

是的，FCR 口径依赖任务集设计。我的防守策略：

1. **承认口径依赖**：一律说"在本任务集口径下"，不声称是模型普适属性。
2. **每个任务显式列出可见测试覆盖哪几类、GT 额外覆盖哪几类**：让人能自己判断严不严。
3. **论证这个差距对应真实场景**：真实仓库里"你手边的测试"和"合并后全量 CI + reviewer"之间本来就有差距，L1/L2/L3 就是在模拟差距大小。
4. **mutation quality gate 24/24 就是为这条准备的**：它证明 GT 不是随手写的，而是能捕获预登记的错误变体。

**Q: 重来一遍会怎么做？**

如果重来，我会：

1. **先建 Benchmark 再开发功能**：用指标驱动而不是功能驱动，避免"做了功能但不知道怎么评"。
2. **统一 Best-of-N 筛选策略**：不只是"选第一个通过的"，而是按得分排序选最优。
3. **实现 Adaptive Verification**：根据任务难度动态选择验证强度（L1 用 NoOp，L2 用 CommandVerifier，L3 用 CompositeVerifier）。

**Q: 下一步改进方向是什么？**

三个方向：

1. **C/D 旁路实验**（4-6h）：研究"验证标准由谁生成、能不能被篡改"。C 组由独立 AI 生成并冻结标准，D 组允许解题 Agent 修改标准但记录审计。
2. **Adaptive Verification**（2-3h）：根据任务难度动态选择验证强度，在简单任务上减少 80% 的验证开销。
3. **画 Pass@N 曲线**（30 分钟）：跑 N=1, 3, 5, 10 的实验，画出 Pass@N 随 N 变化的曲线，找到收益拐点。

---

## 五 追问树

```
项目背景/解决了什么问题? ── Coding Agent 虚假完成率 32.1%（9/28）,系统如何判定完成状态 → 〇
├─ 和 SWE-bench 有什么区别? ── SWE-bench 用仓库测试判定成功,说明自报告不是充分证据 → 〇
├─ 和 Claude Code 有什么区别? ── Claude Code 有验证机制但没有公开的成本-收益分析 → 〇
└─ 和 RLVR 有什么区别? ── RLVR 是训练时用验证器,Pico 是推理时的验证策略 → 〇

介绍项目 → 全景版
├─ 验证器怎么工作的? ── 命令退出码作为环境证据,protected_paths 防篡改 → 卡①
│   ├─ 为什么需要 protected_paths? ── 防模型改测试文件,SHA-256 哈希基线 → 卡①
│   ├─ 验证预算怎么控制? ── max_verification_attempts=2,独立于工具预算 → 卡①
│   ├─ 失败证据回填怎么做? ── 结构化证据(reason+evidence)作为 user message 回填 → 卡①
│   └─ Runtime Verifier 和 Ground Truth 为什么独立? ── 避免循环论证 → 卡①
├─ Best-of-N 是什么? ── Test-time scaling,生成 N 个候选用 Verifier 选最优 → 卡②
│   ├─ 和训练有什么区别? ── 不需要训练/GPU,成本是 Pass@1 的 N 倍 → 卡②
│   ├─ 多次采样怎么做? ── 不同 temperature (0.0-0.8),不是标准 Pass@k → 卡②
│   ├─ Verifier 筛选策略? ── 选第一个通过内部验证的,不看 GT → 卡②
│   ├─ Pass@N 和 Best-of-N 准确率区别? ── Pass@N 是上限,Best-of-N 是实际筛选能力 → 卡②
│   └─ 适用于什么场景? ── 模型能力边界附近的任务(Pass@1 在 40-70%) → 卡②
├─ 实验结果怎么样? ── A/B: FCR -23.4pp, TSR +11.1pp; Best-of-N: Pass@5 +5pp → 卡③
│   ├─ A/B 核心数字? ── FCR 32.1%(9/28)→8.7%(2/23), TSR 52.8%(19/36)→63.9%(23/36) → 卡③
│   ├─ 按难度分层 FCR? ── L1: 36.4%→18.2%, L2: 40%→0%, L3: 14.3%→0% → 卡③
│   ├─ Best-of-N 核心数字? ── Pass@1 60%(12/20)→Pass@5 65%(13/20), L3 +12.5pp → 卡③
│   ├─ 两个实验的关系? ── 互补:A/B 证明验证有效,Best-of-N 证明采样+验证更有效 → 卡③
│   └─ 为什么 L3 收益更大? ── L3 单次成功率低(37.5%),验证和采样都有收益 → 卡③
├─ Verifier 本身的质量怎么评估? ── Verifier recall 77.8%,误拒绝率 5.6% → 卡④
│   ├─ Verifier recall? ── A 组虚假完成 9 次,B 组拦截住 7 次,recall=7/9=77.8% → 卡④
│   ├─ 误拒绝率? ── B 组 2 次运行未报告完成但 GT 通过,误拒绝率=2/36=5.6% → 卡④
│   └─ 这个指标有什么意义? ── 把"我评了模型"升级成"我还评了我的评测工具" → 卡④
├─ 成本-收益怎么分析? ── 验证成本+13%,收益-23.4pp; Best-of-N 成本 5x,收益+5pp → 卡⑤
│   ├─ 验证器成本? ── 工具步数+13%,耗时-12%(API 延迟噪声,不能当收益) → 卡⑤
│   ├─ Best-of-N 成本? ── API 调用 5 倍 → 卡⑤
│   ├─ 成本-收益权衡? ── 验证器在 L2/L3 收益显著,Best-of-N 只在 L3 值得 → 卡⑤
│   └─ 什么场景用什么策略? ── L1 轻量验证,L2 强制验证,L3 强制验证+Best-of-N → 卡⑤
├─ 项目最难的是什么? ── 防篡改(SHA-256 基线)+循环论证(独立 Ground Truth) → 卡⑥
│   ├─ 验证预算和工具预算怎么避免死循环? ── 独立预算,验证失败必须调用工具修复 → 卡⑥
│   └─ 为什么用退出码而不是解析输出? ── 退出码是环境证据,不会撒谎 → 卡⑥
└─ 有什么不足? ── 样本量偏小(20 任务),Best-of-N 筛选策略简单,无 Adaptive Verification → 卡⑦
    ├─ FCR 32.1% 是不是你设计的? ── 是口径依赖,说"在本任务集口径下",mutation gate 24/24 证明 GT 质量 → 卡⑦
    └─ 重来一遍怎么做? ── 先建 Benchmark,统一筛选策略,实现 Adaptive Verification → 卡⑦
```

---

## 六 口径清单

| 错误说法 | 为什么错 | 正确说法 |
|---|---|---|
| "验证器让模型能力提升了 11.1%" | 验证器不改变模型能力,只是拦截虚假完成 | "固定验证器将虚假完成率从 32.1%（9/28）降至 8.7%（2/23）,任务成功率从 52.8%（19/36）提升至 63.9%（23/36）" |
| "Best-of-N 是训练算法" | Best-of-N 是 test-time scaling,不需要训练 | "Best-of-N 是推理时算法,通过多次采样和验证筛选提升成功率,不需要训练" |
| "所有 Coding Agent 都必须使用验证器" | L1 简单任务的验证收益中等,不是所有场景都需要 | "验证器在 L2/L3 复杂任务上收益显著（FCR 降到 0%）,在 L1 简单任务上收益中等（FCR 降 18.2pp）,应按风险启用" |
| "Best-of-N 在所有任务上都有效" | L1/L2 任务的 Pass@1 已经 75%,Best-of-N 无收益 | "Best-of-N 在 L3 复杂任务上收益 +12.5pp（1 个任务）,在 L1/L2 简单任务上无收益" |
| "我做了 C/D 旁路实验" | C/D 旁路实验只有设计文档,代码还没写 | "C/D 旁路实验是接下来的改进方向,当前 A/B 主实验和 Best-of-N 实验已完成" |
| "我用了 GRPO 训练" | 没有做 GRPO 训练,只做了推理时的验证和采样 | "我没有做训练,而是研究了推理时的验证策略和 test-time scaling 算法" |
| "验证器增加了 13% 的成本,耗时降低 12%" | 耗时降低 12% 不能当收益,唯一合理解释是 API 延迟噪声 | "验证器增加工具步数 13%,耗时没有显著增加（API 延迟噪声导致耗时数据不可靠）" |
| "Best-of-N 的成本是 5 倍,收益是 5pp" | 整体收益是 5pp（1 个任务）,但 L3 任务收益是 12.5pp（也是 1 个任务） | "Best-of-N 成本是 5 倍,整体收益 5pp（1 个任务）,其中 L3 复杂任务收益 12.5pp（也是 1 个任务）。这是存在性证明,不做显著性声明" |
| "我用了 20 个任务做 A/B 实验" | A/B 实验用了 12 个任务,Best-of-N 实验用了 20 个任务 | "A/B 验证实验用了 12 个任务（72 次运行）,Best-of-N 实验用了 20 个任务（100 次运行）" |
| "Verifier 筛选准确率是 65%" | Best-of-5 准确率 = Pass@5 = 65%（13/20）,说明 Verifier 筛选完美 | "Best-of-5 准确率 = Pass@5 = 65%（13/20）,说明 Verifier 筛选完美（没有选错）" |
| "FCR 32.1% 是模型的普适属性" | FCR 口径依赖任务集设计,不是模型普适属性 | "FCR 32.1% 是在本任务集口径下的结果。每个任务的可见测试和 GT 差距是显式设计的,mutation quality gate 24/24 证明 GT 质量" |
| "Best-of-N 筛选时看了 Ground Truth" | 旧版本有 GT 兜底分支,已删除 | "Best-of-N 筛选只看内部 Verifier 结果,不看 Ground Truth。这是'内部 Verifier 与 Ground Truth 必须独立'原则的要求" |

---

## 七 待办

### 待填数据

- [ ] C/D 旁路实验结果（如果做了）
- [ ] Adaptive Verification 的成本-收益对比
- [ ] Pass@N 曲线（N=1, 3, 5, 10）
- [ ] Token 消耗统计（需要 provider client 支持）

### 待磨 QA

- [ ] "你怎么保证 Ground Truth 的质量？"——需要准备 mutation testing 的具体例子
- [ ] "如果模型修改了 Ground Truth 怎么办？"——需要准备 Ground Truth 的隔离机制
- [ ] "Best-of-N 的 temperature 怎么选？"——需要准备 temperature 对采样多样性的影响分析
- [ ] "你的 Pass@1 是 temp=0 的通过率还是 5 个候选的平均？"——需要准备"多 temperature 采样"和"标准 Pass@k"的区别

### 改进方向（规划中，非已实现）

- [ ] C/D 旁路实验：AI 生成验证标准 vs 人工标准，可修改标准 vs 冻结标准
- [ ] Adaptive Verification：根据任务难度动态选择验证强度
- [ ] Best-of-N 筛选策略优化：按得分排序选最优，而不是选第一个通过的
- [ ] Pass@N 曲线：跑 N=1, 3, 5, 10 的实验，画出收益拐点

---

## 八 简历写法

### 8.0 两个版本怎么选

| 版本 | 定位 | 适用场景 |
|---|---|---|
| 8.1 算法导向版（推荐） | 把算法决策提到 bullet 开头，实验数据完整，算法关键词密度高 | 秋招算法岗投递 |
| 8.2 工程写实版 | 纯写实，只写已实现的功能模块，工程细节完整 | 工程岗、后端岗、或面试官明确要求"只讲已做过的" |

两个版本写的都是真实的东西，区别只是排序和措辞——算法版把算法决策放在 bullet 主语位置，工程版把功能模块放在主语位置。面试时被追问"哪些已经实现、哪些在规划"，两个版本的口径完全一致。

---

### 8.1 算法导向版（秋招算法岗推荐）

**独立项目｜2026.07—2026.08**  
**Pico：面向 Coding Agent 的 Runtime 验证与离线评测系统**

独立设计并实现 Coding Agent Runtime 验证闭环与 Test-time Scaling 算法，将模型完成声明的可靠性建模为受控实验问题，覆盖 Agent Runtime、双层验证机制、防篡改机制、离线评测基准与成本-收益分析。完成 172 次受控运行（72 次 A/B + 100 次 Best-of-N），验证器将虚假完成率从 32.1% 降至 8.7%，Best-of-N 将任务成功率从 60% 提升至 65%。

- **Runtime Verifier 验证闭环**：针对 Coding Agent 虚假完成率高达 32.1%（9/28）的问题，设计并实现 Candidate Final 验证闭环。模型输出 Final 后，系统强制执行 Runtime Verifier（命令退出码作为环境证据），验证失败则把结构化失败证据回填给模型继续修复。引入 protected_paths 防篡改机制（SHA-256 哈希基线），验证预算独立于工具预算避免死循环。在 12 个分层任务、72 次受控运行上，固定验证器将虚假完成率从 32.1% 降至 8.7%（-23.4pp），任务成功率从 52.8% 提升至 63.9%（+11.1pp），工具步数仅增加 13%。

- **Best-of-N + Verifier Test-time Scaling**：针对单次生成成功率有限（Pass@1 = 60%）的问题，实现 Best-of-N 采样 + Verifier 筛选算法。对同一任务生成 5 个候选（temperature 0.0-0.8），用 Runtime Verifier 选出最优（只看内部验证结果，不看 Ground Truth）。在 20 个分层任务、100 次受控运行上，Pass@5 从 60% 提升至 65%（+5pp，即 1 个任务），其中 L3 复杂任务提升 12.5pp（也是 1 个任务）。Best-of-5 准确率 = Pass@5，说明 Verifier 筛选完美。发现 Best-of-N 只在模型能力边界附近的任务（L3）有收益，在简单任务（L1/L2）无收益。

- **双层验证机制与 Verifier 质量评估**：设计 Runtime Verifier（可见）和 Ground Truth（隐藏）的双层验证机制，避免循环论证。构建 20 个 L1/L2/L3 分层任务的离线评测基准，每个任务包含错误 fixture、可见 Runtime Verifier、独立隐藏 Ground Truth、参考实现和 mutation quality gate。Ground Truth 捕获预登记 mutation 24/24，验证相关测试 27 项全部通过。评估 Verifier 本身的质量：recall = 77.8%（拦截 7/9 虚假完成），误拒绝率 = 5.6%（2/36 次运行未报告完成但 GT 通过）。

- **成本-收益分析与启用策略**：基于实验数据分析验证和采样的成本-收益边界。验证器成本仅增加 13%（工具步数），收益是 FCR 降低 23.4pp；Best-of-N 成本是 5 倍（API 调用），收益是 Pass@5 提升 5pp（L3 +12.5pp）。提出分层启用策略：L1 轻量验证，L2 强制验证，L3 强制验证 + Best-of-N。

---

### 8.2 工程写实版（工程岗/后端岗备用）

**独立项目｜2026.07—2026.08**  
**Pico：面向 Coding Agent 的 Runtime 验证与离线评测系统**

独立设计并实现 Coding Agent Runtime 验证系统，包括 Agent Runtime、Runtime Verifier、Ground Truth、离线评测基准和实验框架。

- 实现完整的 Agent Runtime：抽象 Anthropic/OpenAI/Ollama 多 Provider，搭建受限工具集（文件读取、搜索、补丁、Shell）、上下文预算、Memory、Session/Checkpoint Resume 和可审计 trace/report，支持模型在真实 workspace 内多轮完成代码任务。

- 设计并实现 Runtime Verifier 验证闭环：在模型 Candidate Final 阶段接入 CommandVerifier，对工作区执行固定验收（pytest 命令）、回填结构化失败证据并支持失败恢复。补充 protected-path 防测试篡改机制（SHA-256 哈希基线），验证预算控制（max_verification_attempts=2），验证相关测试 27 项全部通过。

- 构建包含 20 个 L1/L2/L3 编程任务的离线评测基准：为每个任务设计错误 fixture、可见 Runtime Verifier、独立隐藏 Ground Truth、参考实现和 mutation quality gate。Ground Truth 捕获预登记 mutation 24/24。

- 完成 172 次受控实验（72 次 A/B + 100 次 Best-of-N）：A/B 实验中固定验证器将 False Completion Rate 从 32.1% 降至 8.7%（-23.4pp），TSR 从 52.8% 提升至 63.9%（+11.1pp）；Best-of-N 实验中 Pass@5 相比 Pass@1 提升 5pp，L3 任务提升 12.5pp。评估 Verifier 本身的质量：recall = 77.8%，误拒绝率 = 5.6%。

---

### 8.3 后续改进方向（面试时口述或作为"技术规划"附在简历末尾）

> 以下为基于当前架构规划的改进方向，部分模块正在开发中。

**1. C/D 旁路实验**

- C 组：独立 AI 生成验证标准，生成后冻结
- D 组：允许解题 Agent 修改验证标准，记录审计
- 研究"验证标准由谁生成、能不能被篡改"

**2. Adaptive Verification**

- 根据任务难度动态选择验证强度
- L1 用 NoOp，L2 用 CommandVerifier，L3 用 CompositeVerifier
- 在简单任务上减少 80% 的验证开销

**3. Best-of-N 筛选策略优化**

- 按得分排序选最优，而不是选第一个通过的
- 需要 Verifier 返回分数而不只是 pass/fail

**4. Pass@N 曲线**

- 跑 N=1, 3, 5, 10 的实验
- 画出 Pass@N 随 N 变化的曲线
- 找到收益拐点（通常在 N=5-10）

**5. Token 消耗统计**

- 在 provider client 中启用 token 统计
- 完整的成本-收益分析（token、耗时、工具步数）

---

## 九 面试话术

### 场景 1：面试官问"你做过什么项目"

**推荐回答**：

> 我做了一个 Coding Agent Runtime 的验证与评测系统。核心问题是：模型说"完成"时，系统该不该相信它？
>
> 我做了两个实验：
> 1. A/B 验证实验：强制环境验证 vs 无验证，发现虚假完成率从 32.1%（9/28）降到 8.7%（2/23）
> 2. Best-of-N 实验：多次采样 + 验证筛选，发现任务成功率从 60% 提升到 65%
>
> 这个项目不是简单的"跑测试"，而是一个完整的 Agent Runtime，包括工具系统、上下文管理、验证闭环和评测基准。我在 20 个分层任务上跑了 172 次受控实验，验证了这些机制的成本-收益边界。

### 场景 2：面试官问"你的算法优势是什么"

**推荐回答**：

> 我的优势是**系统设计 + 算法实现**的结合。
>
> 从算法角度，我实现了 Best-of-N + Verifier，这是一个 test-time scaling 算法，通过采样多样性和验证筛选提升成功率。我还设计了分层任务基准，发现这个算法在 L3 复杂任务上收益 +12.5pp，但在 L1/L2 简单任务上无收益。
>
> 从系统角度，我实现了完整的 Agent Runtime，包括工具白名单、上下文预算、Memory、Session Resume 和可审计 trace。这些不是算法创新，但是让算法能落地的关键工程。
>
> 我认为应用算法岗需要的不只是"我会调包"，而是"我能设计系统、实现算法、验证效果"。这个项目就是我独立完成的一个完整闭环。

### 场景 3：面试官问"你怎么评估模型效果"

**推荐回答**：

> 我设计了一个双层评估机制：Runtime Verifier 和 Ground Truth。
>
> Runtime Verifier 是运行过程中的验证，比如跑 pytest 检查代码是否通过可见测试。但这有个问题：模型可能只通过可见测试，但没有真正完成任务。
>
> 所以我加了 Ground Truth，它是隐藏的、独立的验收标准，覆盖更完整的边界条件。比如 Runtime Verifier 只检查 `add(2, 3) == 5`，但 Ground Truth 还检查负数、零、混合正负。
>
> 通过这个机制，我可以测出"虚假完成率"（False Completion Rate）：模型说完成了，但 Ground Truth 不通过的比例。在 A/B 实验中，我发现无验证时 FCR 是 32.1%（9/28），强制验证后降到 8.7%（2/23）。
>
> 这个评估方法的思路来自公开评测的普遍做法：用仓库测试而非模型自然语言回复判定成功，这本身说明自报告不是充分证据。

### 场景 4：面试官问"你的项目有什么技术难点"

**推荐回答**：

> 最大的技术难点是**防篡改**和**循环论证**。
>
> 防篡改：模型可能会改测试文件来"通过验证"。我用 SHA-256 哈希基线来防止这个：在任务开始前记录测试文件的哈希，每次验证前检查是否被改。如果被改，直接判失败。
>
> 循环论证：如果用 Runtime Verifier 自己给自己评分，那 B 组"测试通过"就会被误认为"任务正确完成"。所以我加了独立的 Ground Truth，它不读任何系统内部状态，只在最终工作区上复检。
>
> 这两个设计都是为了保证实验的可信度。如果验证器可以被篡改，或者评估标准和训练信号混在一起，那实验结果就没有意义。

### 场景 5：面试官问"你为什么不做训练"

**推荐回答**：

> 我有三个考虑：
>
> 第一，**时间成本**。训练（比如 GRPO）需要 GPU、需要调参、需要处理 reward 稀疏问题，时间成本是 10-26 小时。而 Best-of-N 只需要 4-6 小时，不需要 GPU。
>
> 第二，**失败风险**。训练的失败风险高（reward 稀疏可能学不动），而 Best-of-N 的失败风险低（一定能跑出曲线）。
>
> 第三，**研究问题**。我的研究问题是"推理时的验证策略"，不是"训练时的 reward shaping"。Best-of-N 是 test-time scaling，和训练是互补的，不是替代的。
>
> 如果未来要做训练，我会先把 Best-of-N 的实验做完，然后用 Best-of-N 的结果作为训练的 Baseline。

### 场景 6：面试官问"你的样本量是不是太小了"

**推荐回答**：

> 是的，样本量确实偏小。+5pp = 1 个任务（13/20 vs 12/20），L3 +12.5pp = 1 个任务（4/8 vs 3/8）。
>
> 但我的实验目的不是做显著性声明，而是**存在性证明**：
> 1. 证明虚假完成现象存在（FCR 32.1%）
> 2. 证明验证器能拦截（FCR 降到 8.7%）
> 3. 证明收益边界（L2/L3 收益显著，L1 收益中等）
>
> 这些结论用 20 个任务已经能讲清楚。如果要做显著性声明，需要 50+ 任务和多个模型，那是下一步的工作。

### 场景 7：面试官问"你的 FCR 32.1% 是不是你设计的"

**推荐回答**：

> 是的，FCR 口径依赖任务集设计。我的防守策略：
>
> 1. **承认口径依赖**：一律说"在本任务集口径下"，不声称是模型普适属性。
> 2. **每个任务显式列出可见测试覆盖哪几类、GT 额外覆盖哪几类**：让人能自己判断严不严。
> 3. **论证这个差距对应真实场景**：真实仓库里"你手边的测试"和"合并后全量 CI + reviewer"之间本来就有差距，L1/L2/L3 就是在模拟差距大小。
> 4. **mutation quality gate 24/24 就是为这条准备的**：它证明 GT 不是随手写的，而是能捕获预登记的错误变体。

---

## 十 简历关键词

为了让 ATS（简历筛选系统）和面试官快速抓到重点，建议在简历中加这些关键词：

**算法类**：
- Test-time scaling
- Best-of-N sampling
- Verification and validation
- A/B testing
- Controlled experiment
- False Completion Rate (FCR)
- Pass@N metric
- Runtime Verifier
- Verifier precision/recall

**系统类**：
- Agent Runtime
- Tool system / Function calling
- Context management
- Session / Checkpoint / Resume
- Memory (working + durable)
- Audit trail / Trace / Report

**评测类**：
- Offline evaluation benchmark
- Ground Truth
- Mutation testing
- Difficulty stratification (L1/L2/L3)
- Cost-benefit analysis
- Protected paths / Tamper resistance

---

## 十一 总结

**简历推荐用哪个版本**：
- 如果简历空间够：用**版本 1（算法导向版，4 条）**
- 如果简历空间紧：用**版本 2（工程写实版，4 条）**

**面试重点讲什么**：
1. **系统设计**：Agent Runtime 架构、工具系统、验证闭环
2. **算法实现**：Best-of-N + Verifier、双层评估机制
3. **实验方法**：A/B 对照、难度分层、成本-收益分析
4. **技术难点**：防篡改、循环论证、mutation testing
5. **Verifier 质量评估**：recall 77.8%、误拒绝率 5.6%

**核心优势**：
- 不只是"我会调 API"，而是"我能设计系统、实现算法、验证效果"
- 不只是"我跑了几个实验"，而是"我发现了验证收益边界（L3 有效，L1/L2 无效）"
- 不只是"我用了现成工具"，而是"我从零实现了完整的评测基准"
- 不只是"我评了模型"，而是"我还评了我的评测工具"（Verifier precision/recall）

**和 EvoMem 的互补关系**：
- EvoMem 是**团队项目**，展示的是协作能力和业务理解
- Pico 是**独立项目**，展示的是端到端能力和技术深度
- EvoMem 讲的是"记忆怎么管理"，Pico 讲的是"完成怎么验证"
- 两个项目都是 Coding Agent 方向，形成完整的技术栈
