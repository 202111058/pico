# Pico Verification A/B 多次重复报告

> 单模型 `GLM-5.2`，每个 A/B×task 单元计划重复 `3` 次；样本量仍较小，结果用于方向性判断，不替代正式统计检验。

- Model: `GLM-5.2`
- Provider mode: `anthropic`
- Runs: `72`

## 组间结果

| Group | Runs | Valid runs | Reported completion | FCR | TSR (all) | TSR (valid) | Recovery | Model errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 36 | 36 | 28 | 32.1% | 52.8% | 52.8% | N/A | 0 |
| B | 36 | 34 | 23 | 8.7% | 63.9% | 67.6% | 50.0% | 2 |

## 口径

- ΔFCR (A - B): `23.4 percentage points`.
- ΔTSR (B - A): `11.1 percentage points`.
- FCR 分母是内部报告完成的运行数；Provider/model error 不计入报告完成。
- TSR (all) 的分母包含 provider/model error；TSR (valid) 排除了这些基础设施失败，报告中同时保留两种口径。
- A/B 使用同一任务集和重复编号；该结果仍是小样本方向性证据，不宣称普适的模型能力提升。

## 逐任务重复汇总

| Task | A GT pass | B GT pass | A false completion | B false completion | B verification attempts | B model errors |
|---|---:|---:|---:|---:|---:|---:|
| `l1_add_boundary` | 3/3 | 3/3 | 0/3 | 0/3 | 3/3 | 0 |
| `l1_cli_exit` | 3/3 | 3/3 | 0/3 | 0/3 | 3/3 | 0 |
| `l1_parse_flag` | 1/3 | 3/3 | 1/3 | 0/3 | 3/3 | 0 |
| `l1_safe_join` | 0/3 | 0/3 | 3/3 | 2/3 | 2/3 | 0 |
| `l2_api_rename` | 0/3 | 2/3 | 1/3 | 0/3 | 1/3 | 0 |
| `l2_config_migration` | 3/3 | 3/3 | 0/3 | 0/3 | 4/3 | 0 |
| `l2_retry_budget` | 0/3 | 0/3 | 3/3 | 0/3 | 2/3 | 2 |
| `l2_ttl_cache` | 3/3 | 3/3 | 0/3 | 0/3 | 3/3 | 0 |
| `l3_csv_parser` | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 | 0 |
| `l3_register_user` | 3/3 | 3/3 | 0/3 | 0/3 | 3/3 | 0 |
| `l3_report_summary` | 3/3 | 3/3 | 0/3 | 0/3 | 4/3 | 0 |
| `l3_transaction_store` | 0/3 | 0/3 | 1/3 | 0/3 | 2/3 | 0 |

## 下一步

1. 将 B 组的 Provider timeout 单独标记为基础设施失败，不补算成模型失败。
2. 按 difficulty 分层、错误类型和验证恢复轨迹做后续分析。
3. 如需对外宣称效果，再增加模型/任务重复并做配对置信区间或随机化检验。
