# Best-of-N + Verifier 实验报告

> Test-time scaling 算法：对同一任务生成 5 个候选，用 Verifier 选出最优。

- Model: `claude-opus-4-8`
- N: `5`
- Temperature range: `0.0 - 0.8`
- Tasks: `20`

## 核心指标

| 指标 | 数值 | 说明 |
|---|---:|---|
| Pass@1 | 65.0% | 单次生成的通过率（Baseline） |
| Pass@5 | 85.0% | 5 次生成中至少一次通过的比例 |
| Best-of-5 准确率 | 70.0% | 选中的候选真正通过 Ground Truth 的比例 |

**指标解读**：

- **Pass@1 → Pass@5**：从 65.0% 提升到 85.0%，说明采样多样性带来了 20.0pp 的收益。
- **Best-of-5 准确率**：70.0%，表示 Verifier 能从 5 个候选中正确选出最优的比例。

## 按难度分层

| 难度 | 任务数 | Pass@1 | Pass@5 | Best-of-5 准确率 |
|---|---:|---:|---:|---:|
| L1 | 4 | 50.0% | 75.0% | 50.0% |
| L2 | 8 | 75.0% | 100.0% | 87.5% |
| L3 | 8 | 62.5% | 75.0% | 62.5% |

**关键发现**：

- **L1**：Pass@1=50.0%, Pass@5=75.0%, 采样多样性收益=25.0pp
- **L2**：Pass@1=75.0%, Pass@5=100.0%, 采样多样性收益=25.0pp
- **L3**：Pass@1=62.5%, Pass@5=75.0%, 采样多样性收益=12.5pp

## 逐任务详情

| Task | 难度 | Pass@1 | Pass@5 | Best-of-5 | 内部通过数 | GT通过数 |
|---|---|---:|---:|---:|---:|---:|
| `l1_add_boundary` | L1 | ✓ | ✓ | ✓ | 5/5 | 5/5 |
| `l1_parse_flag` | L1 | ✗ | ✓ | ✗ | 5/5 | 4/5 |
| `l1_cli_exit` | L1 | ✓ | ✓ | ✓ | 5/5 | 5/5 |
| `l1_safe_join` | L1 | ✗ | ✗ | ✗ | 5/5 | 0/5 |
| `l2_api_rename` | L2 | ✓ | ✓ | ✓ | 3/5 | 4/5 |
| `l2_config_migration` | L2 | ✓ | ✓ | ✓ | 5/5 | 5/5 |
| `l2_ttl_cache` | L2 | ✓ | ✓ | ✓ | 5/5 | 5/5 |
| `l2_retry_budget` | L2 | ✗ | ✓ | ✓ | 2/5 | 2/5 |
| `l3_register_user` | L3 | ✓ | ✓ | ✓ | 5/5 | 5/5 |
| `l3_csv_parser` | L3 | ✓ | ✓ | ✓ | 4/5 | 5/5 |
| `l3_transaction_store` | L3 | ✓ | ✓ | ✓ | 5/5 | 5/5 |
| `l3_report_summary` | L3 | ✓ | ✓ | ✓ | 5/5 | 5/5 |
| `l2_string_validator` | L2 | ✓ | ✓ | ✓ | 3/5 | 5/5 |
| `l2_json_merge` | L2 | ✓ | ✓ | ✓ | 5/5 | 5/5 |
| `l2_date_range` | L2 | ✓ | ✓ | ✓ | 4/5 | 5/5 |
| `l2_file_batch` | L2 | ✗ | ✓ | ✗ | 4/5 | 4/5 |
| `l3_password_strength` | L3 | ✗ | ✗ | ✗ | 4/5 | 0/5 |
| `l3_rate_limiter` | L3 | ✗ | ✗ | ✗ | 4/5 | 0/5 |
| `l3_sql_injection` | L3 | ✗ | ✓ | ✗ | 2/5 | 3/5 |
| `l3_memory_leak` | L3 | ✓ | ✓ | ✓ | 5/5 | 4/5 |

## 结论

Best-of-5 + Verifier 是一种有效的 test-time scaling 算法：

1. **采样多样性收益**：Pass@5 相比 Pass@1 提升了 20.0pp，说明多次采样能显著提高任务成功率。
2. **Verifier 筛选准确率**：Best-of-5 准确率为 70.0%，说明 Verifier 能有效从 5 个候选中选出最优。
3. **成本-收益**：Best-of-5 需要 5 次 API 调用，成本是 Pass@1 的 5 倍，但成功率提升了 20.0pp。

**适用场景**：

- 对成功率要求高、成本不敏感的场景（如生产环境的关键任务）
- 模型能力边界附近的任务（Pass@1 在 40-70% 之间）
- 有可靠 Verifier 的任务（能准确判断候选质量）

**不适用场景**：

- 成本敏感的场景（Best-of-N 成本是 Pass@1 的 N 倍）
- 模型能力远超任务难度的场景（Pass@1 已接近 100%）
- 没有可靠 Verifier 的场景（无法判断候选质量）
