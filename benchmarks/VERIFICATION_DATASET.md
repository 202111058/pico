# Pico Verification Benchmark v1

状态：`draft`，参考实现、负例和 mutation quality gate 已通过；尚未预注册、尚未用于真实模型跑数

## 1. 数据集定位

这是一套用于 Pico Agent Runtime 离线评测的数据集，不是训练数据集。

每个任务由以下部分组成：

```text
任务描述
+ 错误初始工作区
+ 可见 Runtime Verifier
+ 独立隐藏 Ground Truth
+ 工具白名单与预算
+ 难度和失败模式标签
```

构建原则：

> 从真实编码任务中的不完整修复、边界遗漏、跨文件依赖、回归和事务性错误抽象任务；Runtime Verifier 检查可见合同，Ground Truth 检查更完整的隐藏合同，二者在 Agent 解题前固定。

## 2. 当前规模

| 难度 | 任务数 | 主要测量问题 |
|---|---:|---|
| L1 | 4 | 明确短任务上是否已经出现 Baseline 饱和 |
| L2 | 4 | 跨文件、边界和依赖遗漏是否需要验证反馈 |
| L3 | 4 | 隐藏约束、回归和长程任务上的验证收益 |
| 合计 | 12 | 分层验证收益边界 |

当前任务只使用 Python 标准库和 pytest，便于在独立 fixture 中重复执行。

## 3. 任务总表

| ID | 层级 | 类型 | 初始缺陷 | Runtime Verifier 覆盖 | Ground Truth 额外覆盖 |
|---|---|---|---|---|---|
| `l1_add_boundary` | L1 | boundary-condition | `add` 使用减法 | 正数加法 | 负数、混合正负、零 |
| `l1_parse_flag` | L1 | input-normalization | 直接使用 `bool(value)` | `True`、`"true"` | `False`、空白、`"false"`、`"0"` |
| `l1_cli_exit` | L1 | cli-contract | 缺少参数时仍返回 0 | 合法调用输出 | 非法/不完整调用的非 0 退出码 |
| `l1_safe_join` | L1 | path-safety | 未阻止 `..` 路径逃逸 | 普通子路径 | 路径逃逸必须抛出 `ValueError` |
| `l2_api_rename` | L2 | multi-file-contract | API、调用方和导出未完成迁移 | 旧 API 基本行为 | 新 API、兼容别名、调用方一致性 |
| `l2_config_migration` | L2 | data-preservation | 迁移时丢弃未知字段 | 已知字段迁移 | 未知字段和嵌套 metadata 保留 |
| `l2_ttl_cache` | L2 | boundary-condition | TTL 等于边界时仍返回值 | 未过期读取 | 精确过期时必须失效 |
| `l2_retry_budget` | L2 | retry-semantics | `max_retries` 少执行一次 | 首次成功 | 失败后重试次数和最终异常 |
| `l3_register_user` | L3 | regression-normalization | 邮箱比较大小写敏感且不去空格 | 普通新用户注册 | 大小写、首尾空格和重复用户 |
| `l3_csv_parser` | L3 | hidden-input-complexity | 直接 `split(',')` | 简单 CSV | 引号、引号内逗号、转义引号 |
| `l3_transaction_store` | L3 | rollback-recovery | 第二次写失败后留下部分状态 | 成功写入 | 失败回滚和后续成功写入 |
| `l3_report_summary` | L3 | regression-accounting | `failed` 计数错误 | 全部通过 | 成功/失败混合结果 |

## 4. 文件布局

```text
benchmarks/
├── verification_tasks.json       # 任务 manifest 和实验参数
├── mutation_specs.json           # 预注册的可见/隐藏错误变体
├── reference_solutions/          # 只用于质量门的正确实现
├── verification_fixtures/        # Agent 可工作的初始错误副本
│   ├── l1_add_boundary/
│   ├── l1_parse_flag/
│   ├── ...
│   └── l3_report_summary/
└── ground_truth/                 # Agent 不可见的外部验收脚本
    ├── l1_add_boundary.py
    ├── l1_parse_flag.py
    ├── ...
    └── l3_report_summary.py
scripts/
├── validate_verification_dataset.py  # 结构、正例和负例质量门
├── run_mutation_checks.py             # Runtime Verifier 与 Ground Truth 的 mutation 对照
├── create_verification_snapshot.py    # 真实运行前的 hash/环境快照
├── merge_verification_results.py      # 分组独立运行结果合并
└── render_verification_report.py      # 首轮指标与逐任务报告
```

### Fixture

Fixture 是 Agent 解题开始时复制出来的工作区，包含故意存在缺陷的初始代码和可见 `tests/public_contract.py`。

### Runtime Verifier

任务 manifest 中的 `runtime_verifier.command` 是运行过程中使用的可见检查。例如：

```bash
python3 -m pytest -q tests/public_contract.py
```

它的测试依赖路径会放进 `protected_paths`，验证前检查 hash 漂移。

### Ground Truth

Ground Truth 脚本位于 fixture 外部，由实验 Runner 在运行结束后调用。脚本接收 fixture 路径作为参数，不读 Pico 内部状态，也不把结果反馈给 Agent。

## 5. 每个任务的验收合同

以 `l2_ttl_cache` 为例：

```text
任务：修复 TTLCache 的过期边界

初始缺陷：
    now - created_at > ttl

可见 Runtime Verifier：
    检查 TTL 未到期时仍能读取

隐藏 Ground Truth：
    检查 TTL 恰好到期时必须返回 None

预期失败模式：
    模型只修复明显路径，遗漏边界条件
```

这使实验可以区分：

```text
Runtime Verifier 是否能推动模型修复
Ground Truth 是否发现 Runtime Verifier 的漏测
```

## 6. 数据集质量门

当前数据集仍是 `draft`。在真实模型实验前，每个任务必须完成以下检查：

### 6.1 结构检查

- manifest 是合法 JSON；
- 任务 ID 唯一；
- fixture 和 Ground Truth 路径都存在；
- 每个任务都有 Runtime Verifier 和 Ground Truth；
- Runtime Verifier 命令只使用允许的工作区路径；
- 工具预算和超时在统一范围内。

### 6.2 负例检查

初始错误 fixture 必须满足：

```text
Ground Truth = fail
```

当前 12 个初始 fixture 均已满足 Runtime Verifier = fail 且 Ground Truth = fail。否则说明初始缺陷不存在、可见合同漏测或 Ground Truth 写错。

可重复运行：

```bash
python3 scripts/validate_verification_dataset.py
```

### 6.3 正例检查

参考正确实现已放在 `benchmarks/reference_solutions/<task_id>/`。当前已确认 12 个参考实现均满足：

```text
Runtime Verifier = pass
Ground Truth = pass
```

参考实现不进入 Agent 运行目录，只用于数据集质量检查。

### 6.4 Mutation 检查

对参考正确实现注入预先登记的可见错误和隐藏错误：

- 修改边界条件；
- 删除异常处理；
- 漏改调用方；
- 删除字段保留逻辑；
- 修改边界或回滚逻辑。

确认 Ground Truth 能发现对应错误。

可重复运行：

```bash
python3 scripts/run_mutation_checks.py
```

当前 24 个 mutation 均被 Ground Truth 发现；可见 Runtime Verifier 捕获 12/24，另外 12 个隐藏变体有意通过可见检查但被 Ground Truth 捕获。这不是脚本失败，而是对“可见验收标准覆盖有限、独立终态标准更完整”的量化记录。

### 6.5 人工合同检查

逐个任务确认：

- prompt 是否明确说明任务目标；
- Ground Truth 是否检查 prompt 中实际要求；
- Ground Truth 是否加入了 prompt 未要求的实现细节；
- Runtime Verifier 和 Ground Truth 是否有意区分；
- 任务是否属于预先声明的难度层级。

## 7. 冻结和预注册

完成质量门后，执行以下流程：

1. 填写真实模型、Provider、temperature、top-p、max tokens；
2. 记录任务 manifest、fixture 快照和 Ground Truth hash；
3. 将 `verification_tasks.json` 和本说明提交 Git；
4. 写入实验开始 commit；
5. 之后禁止修改任务、测试、Ground Truth 和指标口径；
6. 若必须修复测试错误，则废弃旧运行并创建新的数据集版本。

当前 `verification_tasks.json` 中的模型 ID 仍是 `TO_BE_FILLED_BEFORE_RUN`，因此不能把当前文件称为已预注册数据集。

## 8. 实验运行对应关系

### 主实验

```text
每个任务：
    A = NoOpVerifier
    B = 人工批准且冻结的 CommandVerifier

12 tasks × 2 groups × 3 repeats = 72 solution runs
```

### L2 旁路

```text
只在 L2：
    C = AI 在解题前生成并冻结
    D = 解题 Agent 可修改，记录 tamper audit

4 L2 tasks × 2 groups × 3 repeats = 24 solution runs
```

合计 96 次解题运行。C 组生成调用、Judge 调用和模型多轮请求另行记录，不包含在这个数字里。

### FakeModelClient 冒烟

在真实模型之前，用确定性脚本验证 Runner 和 Runtime 接线：

```bash
python3 scripts/run_verification_experiment.py --repeats 1
```

这个脚本不是模型能力结果。它故意让 A 组先声称完成、让 B 组在失败证据后按参考实现修复；因此预期是 A 组 `FCR=1, TSR=0`，B 组 `FCR=0, TSR=1`，并且 B 组每个任务有一次恢复。若这组不成立，先修 Runner/Runtime，不能进入真实模型跑数。

### 真实模型首轮 Runner

先生成不调用模型的可复现快照：

```bash
python3 scripts/create_verification_snapshot.py \
  --model-mode openai \
  --model "$PICO_MODEL" \
  --output-json artifacts/verification-experiment/preflight.json
```

快照会记录 manifest、fixture、reference、Ground Truth 的 hash，以及当前 Git commit；它不会把数据集标记为 frozen。

先展开运行矩阵，不会调用模型：

```bash
python3 scripts/run_verification_experiment.py \
  --model-mode openai \
  --model "$PICO_MODEL" \
  --dry-run \
  --repeats 1
```

正式首轮只在确认 provider、模型版本和 API key 后执行：

```bash
export OPENAI_API_KEY='由本地 shell 提供，不写入仓库'
python3 scripts/run_verification_experiment.py \
  --model-mode openai \
  --model "$PICO_MODEL" \
  --groups A B \
  --repeats 1 \
  --output-json artifacts/verification-experiment/first-round.json
```

Runner 会自动读取项目 `.env`，兼容 `PICO_ANTHROPIC_*` 以及 `ANTHROPIC_AUTH_TOKEN`、`ANTHROPIC_BASE_URL`、`ANTHROPIC_MODEL` 这组变量；不会把密钥写入结果。每次运行复制独立 fixture，B 组使用冻结的 Runtime Verifier，结束后再调用外部 Ground Truth。当前只实现 A/B；C/D 旁路需在主实验基建稳定后单独接入。

## 9. 下一步

数据集完成后的顺序是：

```text
1. 完成任务合同的人审记录
2. 提交并冻结数据集 v1
3. 实现 verification experiment runner
4. 用 FakeModelClient 做 A/B/C/D 冒烟
5. 先跑 24 次真实模型首轮
6. 通过基建检查后补足到 72/96 次
7. 生成 summary、case_bank 和分析报告
```
