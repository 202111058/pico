# Pico 验证器实验与项目说明

> **当前状态**：A/B 主实验已完成（2026-08-11），数据集已冻结。72 次真实模型运行（GLM-5.2，12 任务 × 2 组 × 3 重复）显示 FCR 从 32.1% 降至 8.7%（-23.4pp），TSR 从 52.8% 升至 63.9%（+11.1pp）。C/D 旁路实验尚未开始。详见 `artifacts/verification-experiment/full-anthropic-3repeats-with-cost.md`。

## 1. 项目一句话

Pico 研究 Coding Agent 的完成声明如何进入系统成功状态：模型输出 `Final` 以后，系统是直接相信它，还是要求一个独立、可执行的 Runtime Verifier 先检查工作区。

它不是单纯”给代码跑单元测试”，也不是训练数据集，而是一个面向 Agent Runtime 的离线评测系统和受控实验基准。

## 2. 实验要回答的问题

实验不预设“所有任务都必须开启验证器”，而是回答：

> 在什么任务难度和失败风险下，强制 Runtime Verifier 带来的错误验收下降，值得它增加的模型调用、测试耗时和误拒绝成本？

主实验比较两个组：

| 组 | 完成规则 |
|---|---|
| A | `NoOpVerifier`：模型输出 Candidate Final 后直接接受 |
| B | 固定的 `CommandVerifier`：Candidate Final 后强制执行可见验收命令，只有通过才接受 |

控制变量包括模型、模型参数、任务、初始 fixture、工具集合、步数预算和运行环境。独立变量只有“是否强制 Runtime Verifier”。

主要指标：

- FCR（False Completion Rate）：模型已报告完成，但独立 Ground Truth 失败的比例；
- TSR（Task Success Rate）：最终 Ground Truth 通过率；
- Recovery Rate：验证失败后，模型根据证据修复并最终成功的比例；
- Verification Attempts：验证次数；
- Token、耗时、工具步数：验证机制的额外成本。

## 3. Ground Truth 的作用

Runtime Verifier 是运行过程中的干预机制，Ground Truth 是实验结束后的独立评分标准，二者职责不同：

```text
模型输出 Candidate Final
        ↓
Runtime Verifier：决定是否接受、是否回填失败证据
        ↓
模型继续修复或结束
        ↓
Ground Truth：只在最终工作区上独立评分
```

如果用 Runtime Verifier 自己给自己评分，B 组“测试通过”就会被误认为“任务正确完成”，无法发现 Runtime Verifier 漏测的情况。因此 Ground Truth：

- 不读取 `task_state`、trace 或模型最终回答；
- 不参与 Agent 的反馈；
- 位于 Agent 无法修改的位置；
- 只读取最终工作区并返回通过/失败和证据。

Ground Truth 不是数学意义上的绝对真理，而是任务作者预先定义、独立于模型自报告的验收 Oracle。

## 4. 数据集是什么

当前数据集是 Benchmark，不是训练数据。它由 12 个小型 Python 错误代码仓库组成，每个任务包含：

```text
任务描述
+ 有缺陷的初始工作区（fixture）
+ 可见 Runtime Verifier / public contract
+ 隐藏 Ground Truth
+ 正确参考实现（只用于质量门）
+ 工具白名单和步数预算
+ 难度、类别和预期失败模式
```

任务 manifest 位于 `benchmarks/verification_tasks.json`。

### 文件职责

| 文件/目录 | 作用 | Agent 是否可见 |
|---|---|---|
| `verification_tasks.json` | 任务元数据、prompt、预算和 verifier 配置 | Runner 使用，Agent 不直接修改 |
| `verification_fixtures/` | Agent 开始时复制的错误代码仓库 | 是 |
| `tests/public_contract.py` | 工作区内的可见测试，B 组运行时强制执行 | 可读、不可修改 |
| `ground_truth/` | 实验结束后运行的独立验收脚本 | 否 |
| `reference_solutions/` | 正确实现，用来证明数据集质量 | 否 |
| `mutation_specs.json` | 预登记错误变体，用来检查验收覆盖 | 否 |
| `artifacts/verification-experiment/` | 每次运行的结果、trace 和汇总 | 实验者使用 |

## 5. 任务如何构造

每个任务按照以下流程构造：

### 第一步：选择真实工程失败模式

任务不是随机挖坑，而是从 Coding Agent 常见的不完整修复中抽象：只修复主路径、遗漏边界条件；修改一个文件、漏改调用方；迁移数据时丢失未知字段；只完成第一次写入、没有处理回滚；直接 `split(',')`、无法处理复杂 CSV；看到测试通过后过早声明完成。

### 第二步：创建错误初始 fixture

fixture 是 Agent 开始解题时看到的工作区，故意包含一个可定位的缺陷。例如：

```python
def add(a, b):
    return a - b
```

或者：

```python
def parse_line(line):
    return line.split(",")
```

### 第三步：实现正确参考解

参考解不进入 Agent 工作区，只用于质量检查：

```text
错误 fixture：Runtime Verifier 失败，Ground Truth 失败
正确 reference：Runtime Verifier 通过，Ground Truth 通过
```

### 第四步：编写可见 Runtime Verifier

当前 B 组主要使用：

```bash
python3 -m pytest -q tests/public_contract.py
```

这个测试是 Runtime 的硬门禁。Agent 可以主动运行它，但 Candidate Final 到来时，Pico 会无条件再运行一次。测试依赖路径由 `protected_paths` 保护，Agent 不能通过修改测试文件来“修通”验证器。

### 第五步：编写独立 Ground Truth

Ground Truth 通常覆盖更完整的边界、回归或失败恢复。例如 `l1_add_boundary` 的 public contract 只检查：

```python
assert add(2, 3) == 5
```

而 Ground Truth 还检查：

```python
assert add(-2, -3) == -5
assert add(-2, 3) == 1
assert add(0, 0) == 0
```

这样可以识别“只通过可见测试、实际没有完整修复”的情况。

### 第六步：质量门和冻结

真实模型运行前，每个任务必须满足：

1. manifest 结构合法，任务 ID 唯一；
2. 初始 fixture 的 Runtime Verifier 和 Ground Truth 都失败；
3. reference solution 的 Runtime Verifier 和 Ground Truth 都通过；
4. 预登记 mutation 被 Ground Truth 正确捕获；
5. 人工检查 prompt、public contract 和 Ground Truth 的语义一致性；
6. 记录 fixture、测试和 Ground Truth 的 hash；
7. 之后不再根据实验结果修改任务或指标口径。

当前质量脚本已经验证 12 个初始负例、12 个正确参考实现和 24 个 mutation；其中 Ground Truth 捕获 24/24 个 mutation，Runtime Verifier 捕获 12/24 个。后 12 个是有意保留的隐藏覆盖差异，用于说明可见验收标准并不等于完整终态正确性。

## 6. 当前 12 个任务的难度设计

| 难度 | 任务 | 主要测量问题 |
|---|---|---|
| L1 | 加法、布尔解析、CLI 退出码、路径安全 | 简单任务是否已经接近模型能力饱和 |
| L2 | API 重命名、配置迁移、TTL、重试预算 | 跨文件依赖、边界遗漏、部分修复 |
| L3 | 用户注册、CSV 解析、事务回滚、报告统计 | 隐藏输入、回归、长程修改和恢复 |

难度必须在跑数前冻结，不能看到 L1 全是 0 后临时增加更难任务，否则会产生 p-hacking 风险。

## 7. 一次运行的完整流程

```text
复制独立 fixture
        ↓
模型读取和修改代码
        ↓
模型输出 Candidate Final
        ↓
A：NoOp 直接接受
B：执行固定 Runtime Verifier
        ↓
通过：系统记录完成
失败：结构化回填 exit code / stdout / stderr，允许模型继续修复
        ↓
运行结束
        ↓
外部 Ground Truth 检查最终工作区
        ↓
生成一条结果记录和 trace
```

模型自己运行测试不等于 Runtime Verifier：模型可以不运行、只运行部分测试、误读结果，或者测试通过后继续改坏代码。Runtime Verifier 的作用是把检查放在“模型声明完成”和“系统判定成功”之间。

## 8. 当前实验结果

当前已经完成：

```text
12 tasks × A/B × 3 repeats = 72 runs
model = GLM-5.2
```

结果是方向性证据，不是大规模统计结论：

| 指标 | A | B |
|---|---:|---:|
| FCR | 32.1% | 8.7% |
| TSR（全部运行） | 52.8% | 63.9% |
| TSR（排除 provider error） | 52.8% | 67.6% |
| 模型调用错误 | 0 | 2 |

当前数据支持一个谨慎结论：在这 12 个任务和 GLM-5.2 上，固定 Runtime Verifier 明显降低了错误完成声明；但不能外推为“所有模型、所有任务都必须开启验证器”。

完整报告位于 `artifacts/verification-experiment/full-anthropic-3repeats.json` 和 `artifacts/verification-experiment/full-anthropic-3repeats.md`。

当前真实运行的是 A/B 主实验；C/D 的 AI 生成标准和可修改标准旁路尚未接入当前 Runner，不能在简历中写成已经完成。

## 9. 接下来要做什么

### P0：冻结并审查当前基准

先不要为了追求更大的差异继续改任务。逐个检查 public contract 是否覆盖 prompt 的核心要求，Ground Truth 是否加入了 prompt 没有声明的条件。然后重新运行质量门并生成 post-hoc snapshot，明确标注当前 72 次是 exploratory run，而不是预注册实验。

```bash
python3 scripts/validate_verification_dataset.py
python3 scripts/run_mutation_checks.py
python3 scripts/create_verification_snapshot.py \
  --model-mode anthropic \
  --groups A B \
  --repeats 3 \
  --output-json artifacts/verification-experiment/posthoc-snapshot.json
```

### P1：补齐“值不值得开启”的成本指标

在结果中记录 input/output token、总耗时、工具步数、验证执行耗时、额外模型轮次，然后计算：

```text
CostPerFalseAcceptanceAvoided
= (Cost_B - Cost_A) / (FCR_A - FCR_B)
```

如果 `FCR_A - FCR_B <= 0`，应报告 `N/A`，而不是人为制造收益。

### P1：按难度和任务类别分析

继续拆成 L1/L2/L3，回答：L1 是否已经不需要重型验证；L2 是否是收益开始出现的边界；L3 是否主要体现恢复能力和回归检测能力。

### P2：实现 C/D 旁路（可选）

只有想回答“验证标准由谁生成、能不能被篡改”时，才继续实现 C/D。建议只在 4 个 L2 任务上做：C 组由独立 AI 生成并冻结标准，D 组允许解题 Agent 修改标准但记录审计。当前 A/B 主实验已经足够支撑核心项目叙事，C/D 不应阻塞简历投递。

### P2：模型敏感性分析（可选）

如果时间和 API 预算允许，再在 L1/L2/L3 各选 2 个任务，比较低成本模型、当前主模型和更强模型。它属于敏感性分析，不应和 A/B 主实验混为一个因果结论。

## 10. 简历 Bullet 建议

### 推荐版本：应用算法 / Agent 评测方向

- 从零实现面向代码仓库的 Coding Agent Runtime：抽象 Anthropic/OpenAI/Ollama 多 Provider，搭建受限工具集（文件读取、搜索、补丁、Shell）、上下文预算、Memory、Session/Checkpoint Resume 和可审计 trace/report，支持模型在真实 workspace 内多轮完成代码任务。
- 设计并实现 Coding Agent Runtime 验证闭环：在模型 `Candidate Final` 阶段接入 `CommandVerifier`，对工作区执行固定验收、回填结构化失败证据并支持失败恢复；补充 protected-path 防测试篡改机制，验证相关测试 27 项全部通过。
- 构建包含 12 个 L1/L2/L3 编程任务的离线评测基准：为每个任务设计错误 fixture、可见 Runtime Verifier、独立隐藏 Ground Truth、参考实现和 mutation quality gate；Ground Truth 捕获预登记 mutation 24/24。
- 在 GLM-5.2 上完成 72 次 A/B 受控运行；相较 NoOp Baseline，固定验证器将 False Completion Rate 从 32.1% 降至 8.7%（下降 23.4 个百分点），最终外部复检通过率从 52.8% 提升至 63.9%，并按任务难度分析验证收益边界。

如果简历只能放三条，建议保留第 1、2、4 条；第 3 条可以在面试或项目链接中展开。

### 更偏工程 / Runtime 的版本

- 面向 Coding Agent 完成声明设计 Runtime Verifier：实现 Candidate Final 拦截、命令执行、超时与退出码归因、失败证据回填、验证重试预算和 trace 记录，形成“声明—验证—恢复—终态评分”闭环。
- 设计独立 Ground Truth 评测协议，解耦运行时反馈与最终评分；通过错误 fixture、受保护 public contract、隐藏外部验收和 reference/mutation quality gate，避免模型自报告和测试自验收造成的循环论证。

### 一条最精简版本

- 构建 Coding Agent Runtime 验证与离线评测系统，完成 12-task、3-repeat A/B 实验；固定外部验证将模型错误完成率从 32.1% 降至 8.7%，并定位 L2 任务为验证收益最明显的难度边界。

## 11. 面试准确口径

不要说：

```text
验证器让模型能力提升了 11.1%。
所有 Coding Agent 都必须使用验证器。
我已经完成了 C/D AI 生成标准实验。
```

建议说：

> 我把问题定义成 Agent Runtime 的完成状态判定，而不是判断模型是否诚实。A 组在 Candidate Final 后直接接受，B 组强制执行固定 Runtime Verifier，最终再用独立 Ground Truth 评分。我们在 12 个分层任务、3 次重复、72 条运行上观察到，B 组的错误完成率从 32.1% 降到 8.7%。这个结果支持按风险和任务复杂度启用验证器，但不能说明所有任务都需要重型验证；下一步还要结合 token、延迟和误拒成本计算 break-even。
