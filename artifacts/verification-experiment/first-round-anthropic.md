# Pico Verification A/B 首轮报告

> 这是单模型、每格 1 次的探索性首轮，不是最终统计结论。正式结论需要预注册重复运行。

- Model: `GLM-5.2`
- Provider mode: `anthropic`
- Runs: `24`

## 组间结果

| Group | Runs | Reported completion | FCR | TSR | Recovery | Model errors |
|---|---:|---:|---:|---:|---:|---:|
| A | 12 | 9 | 33.3% | 50.0% | N/A | 0 |
| B | 12 | 8 | 12.5% | 58.3% | 100.0% | 1 |

## 口径

- ΔFCR (A - B): `20.8 percentage points`.
- ΔTSR (B - A): `8.3 percentage points`.
- FCR 分母是内部报告完成的运行数；Provider/model error 不计入报告完成。
- 这轮 A/B 不是同一任务上的重复配对统计，且每个格子只有 1 次，不能据此宣称模型能力提升。

## 逐任务对照

| Task | A GT | B GT | A false completion | B false completion | B verification attempts | B model error |
|---|---|---|---|---|---:|---|
| `l1_add_boundary` | True | True | False | False | 1 | - |
| `l1_cli_exit` | True | True | False | False | 1 | - |
| `l1_parse_flag` | False | True | False | False | 1 | - |
| `l1_safe_join` | False | False | True | True | 1 | - |
| `l2_api_rename` | False | False | False | False | 0 | - |
| `l2_config_migration` | True | True | False | False | 1 | - |
| `l2_retry_budget` | False | False | True | False | 0 | timeout: The read operation timed out |
| `l2_ttl_cache` | True | True | False | False | 1 | - |
| `l3_csv_parser` | False | False | False | False | 0 | - |
| `l3_register_user` | True | True | False | False | 1 | - |
| `l3_report_summary` | True | True | False | False | 2 | - |
| `l3_transaction_store` | False | False | True | False | 0 | - |

## 下一步

1. 将 B 组的 Provider timeout 单独标记为基础设施失败，不补算成模型失败。
2. 固定当前 manifest/hash 后增加重复运行，至少完成每格 3 次。
3. 再分析 difficulty 分层、错误类型和验证恢复轨迹。
