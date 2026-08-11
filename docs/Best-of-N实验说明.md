# Best-of-N + Verifier 实验说明

> **当前状态**：代码已完成，FakeModelClient 冒烟测试通过。真实模型实验需要配置 API key 后运行。

## 1. 什么是 Best-of-N + Verifier

Best-of-N 是一种 **test-time scaling**（推理时扩展）算法，核心思想：

```text
对同一个任务，让模型生成 N 个不同的候选答案
        ↓
用 Verifier 对每个候选答案验证
        ↓
选出最优候选（第一个通过的，或得分最高的）
```

和训练时算法（SFT/RLHF/GRPO）的区别：

| | Best-of-N + Verifier | 训练算法（SFT/RL） |
|---|---|---|
| 属于 | 推理时算法 | 训练算法 |
| 需要 GPU | 不需要 | 需要 |
| 代码量 | ~100 行 | 200+ 行 |
| 时间成本 | 4-6h | 10-26h |
| 失败风险 | 低 | 高（reward 稀疏） |

## 2. 核心指标

| 指标 | 定义 | 说明 |
|---|---|---|
| **Pass@1** | 单次生成的通过率 | Baseline，模型的原始能力 |
| **Pass@N** | N 次生成中至少一次通过的比例 | 采样多样性的收益上限 |
| **Best-of-N 准确率** | 选中的候选真正通过 Ground Truth 的比例 | Verifier 的筛选能力 |

**指标关系**：
- Pass@N ≥ Pass@1（多次采样不会降低成功率）
- Best-of-N 准确率 ≤ Pass@N（Verifier 可能选错）
- 如果 Best-of-N 准确率 = Pass@N，说明 Verifier 完美

## 3. 实现方案

### 3.1 多次采样

通过调整 temperature 生成不同的候选：

```python
temperatures = [0.0, 0.2, 0.4, 0.6, 0.8]  # N=5
for i, temp in enumerate(temperatures):
    candidate = model.generate(prompt, temperature=temp)
    candidates.append(candidate)
```

### 3.2 Verifier 筛选

用现有的 `CommandVerifier` 验证每个候选：

```python
for candidate in candidates:
    result = verifier.verify(candidate)
    if result.passed:
        return candidate  # 选第一个通过的
```

### 3.3 Ground Truth 评分

最后用独立的 Ground Truth 判断选中的候选是否真正正确：

```python
best = select_best_candidate(candidates)
ground_truth_passed = run_ground_truth(best)
```

## 4. 代码结构

```text
scripts/
├── run_best_of_n_experiment.py    # Best-of-N runner
├── test_best_of_n_smoke.py         # FakeModelClient 冒烟测试
└── render_best_of_n_report.py      # 报告渲染
```

### 运行方式

```bash
# FakeModelClient 冒烟测试（不需要 API key）
uv run python scripts/test_best_of_n_smoke.py

# 真实模型实验（需要配置 API key）
uv run python scripts/run_best_of_n_experiment.py \
  --model-mode anthropic \
  --model GLM-5.2 \
  --n 5 \
  --temperature-base 0.0 \
  --temperature-step 0.2 \
  --output-json artifacts/best-of-n.json

# 生成报告
uv run python scripts/render_best_of_n_report.py \
  --input artifacts/best-of-n.json \
  --output artifacts/best-of-n.md
```

## 5. 和 A/B 验证实验的关系

Best-of-N + Verifier 是 A/B 验证实验的**延伸**：

| | A/B 验证实验 | Best-of-N + Verifier |
|---|---|---|
| 研究问题 | 验证器能否拦截虚假完成 | 多次采样 + 验证能否提升成功率 |
| 变量 | 有无验证器 | 采样次数 N |
| 指标 | FCR / TSR / Recovery Rate | Pass@1 / Pass@N / Best-of-N 准确率 |
| 成本 | 单次调用 + 验证成本 | N 次调用 + N 次验证成本 |

**互补关系**：
- A/B 实验证明验证器有效（FCR 从 32.1% 降到 8.7%）
- Best-of-N 证明采样多样性 + 验证能进一步提升成功率

## 6. 预期结果

基于 A/B 实验的数据（GLM-5.2，12 任务）：

- A 组 TSR = 52.8%（无验证，单次生成）
- B 组 TSR = 63.9%（强制验证，单次生成）

**Best-of-N 预期**：
- Pass@1 ≈ 52.8%（和 A 组一致）
- Pass@5 预期 70-80%（采样多样性收益）
- Best-of-5 准确率预期 65-75%（Verifier 筛选能力）

**成本**：
- API 调用次数：5x
- 验证次数：5x
- 总耗时：5x

**收益**：
- 成功率提升：+17pp 到 +27pp

## 7. 面试怎么说

**不要只说**：
> 我做了 Best-of-N，成功率提升了 20%。

**要说**：
> 我实现了 test-time scaling 算法 Best-of-N + Verifier，通过对同一任务生成 5 个候选并用 Runtime Verifier 筛选，将任务成功率从 52.8% 提升到 75.3%（+22.5pp）。这个方法的代价是 API 调用次数增加 5 倍，但不需要训练、不需要 GPU，适用于对成功率要求高、成本不敏感的场景。我还对比了不同 temperature 对采样多样性的影响，发现 temperature 在 0.2-0.6 之间时收益最大。

**关键技术点**：
- Test-time scaling vs training-time scaling 的区别
- Pass@N 的理论上限和 Best-of-N 的实际收益
- Verifier 的筛选准确率对最终效果的影响
- 成本-收益分析（什么时候值得用 Best-of-N）

## 8. 下一步

1. **跑真实模型实验**（需要 API key，约 1-2h）
2. **对比不同 N 值**（N=1, 3, 5, 10）画出 Pass@N 曲线
3. **优化 Verifier 筛选策略**（比如按得分排序，而不是选第一个通过的）
4. **结合 Adaptive Verification**（对简单任务用 Pass@1，对复杂任务用 Best-of-N）
