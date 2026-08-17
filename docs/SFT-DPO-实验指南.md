# pico 后训练实验指南（SFT → DPO →可选 RLVR）

> 目标：用 pico 自己产出的、被 verifier 标注过的轨迹，做一轮后训练，训完装回 pico
> 跑同一批 benchmark 比 FCR / TSR。这份指南自包含，可直接拷到有 GPU 的机器执行。
>
> 数据来源：`artifacts/` 下已提交的 Best-of-N 与 A/B 实验产物，每个运行目录含
> `.pico/runs/<run_id>/{trace.jsonl, task_state.json, report.json}`。

---

## 0. 可用数据盘点（2026-08-17 从 origin/main 实测）

| 目录 | trace 数 | 归属 | 实验 |
|---|---|---|---|
| `artifacts/best-of-n-workspaces/` | 100 | **Kimi-K3** | Best-of-N |
| `artifacts/best-of-n-opus-4-8-workspaces/` | 100 | claude-opus-4-8 | Best-of-N |
| `artifacts/opus-4-8-ab-workspaces/` | 120 | claude-opus-4-8 | A/B（A 组 + B 组） |
| `artifacts/glm-5.2-recheck-workspaces/` | 72 | GLM-5.2 | A/B 原始 12 任务 |
| `artifacts/glm-5.2-ab-workspaces/` | 48 | GLM-5.2 | A/B 补跑 8 任务 |
| **合计** | **440** | | |

### 三个已知限制（务必先读）

1. **GLM 的 Best-of-N 轨迹已丢失**：它与 Kimi 共用 `best-of-n-workspaces/` 目录，
   Kimi（2026-08-14）覆盖了 GLM（2026-08-11）的运行产物。json 里 GLM 的 `answer`
   字段仍在，但中间工具轨迹没有了。Best-of-N 侧只有 Kimi + opus 的 200 条可用。
   → 后续再跑实验时，每个模型必须用独立 `--workspace-root`。
2. **json 里的 `workspace` 是原机器绝对路径**（`/Users/xiha/pico/pico/artifacts/...`），
   在别的机器上必然失效。抽取脚本用 `--workspace-root` 重映射到本仓库 `artifacts/`。
3. **A/B 的 240 条轨迹比 Best-of-N 更值得用**：B 组里含「验证失败 → 读证据 → 修复
   成功」的恢复轨迹（GLM Recovery 40%、opus 66.7%、Kimi 100%）。这类轨迹教模型
   「被拒绝后如何依据证据修好」，是 agent 最核心的能力，优先作为 SFT 正样本。

### 数据规模与叙事口径

440 条轨迹、三个模型、20 个分层任务，对 LoRA 微调够用（相当于几百条多轮对话样本），
但仍属小样本。口径按此说，不夸大：

- 定位是 **闭环打通 + 方法验证**，不是"训出一个更强的模型"。
- 价值在能力链：**agent 自产数据 → verifier 自动标注 → 训练 → 回原 benchmark 复检**。
- 结论一律注明 n，不做统计显著性声明（沿用 A/B 实验的既有纪律）。
- 三模型混训时要在样本里保留模型来源字段，便于后续按来源做消融。

### 训练集 / 测试集划分（必须遵守）

20 个任务按 12:8 划分，**测试集不参与任何训练**。否则 train=test，指标涨的是记忆
不是能力，面试一问就穿。

| 用途 | 任务 ID | 数量 |
|---|---|---|
| **训练集**（SFT/DPO/GRPO 用） | l1_add_boundary, l1_parse_flag, l1_cli_exit, l1_safe_join, l2_config_migration, l2_ttl_cache, l2_retry_budget, l2_string_validator, l2_json_merge, l2_date_range, l2_file_batch, l3_register_user | 12 |
| **测试集**（只用于回测） | l3_csv_parser, l3_transaction_store, l3_report_summary, l3_password_strength, l3_rate_limiter, l3_sql_injection, l3_memory_leak, l2_api_rename | 8 |

划分逻辑：

- 训练集含全部 L1（让模型能学到正样本）+ 大部分 L2 + 1 个 L3
- 测试集偏难（7 个 L3 + 1 个 L2 多文件）——真正衡量泛化
- `l2_api_rename` 放测试集而不放训练集，因为 GRPO 会自动排除它（多文件），
  但 A/B 回测仍可以包含它

**所有命令**的基本原则：
- 产数据 / 训练 → 只跑训练集 12 个（用 `--task-ids` 限定）
- 回测 → 只跑测试集 8 个（用 `--task-ids` 限定）
- baseline → 全跑 20 个（作为对照，不带 `--task-ids`）

---

## 1. 数据源结构（已从代码与真实产物核实）

### 1.1 Best-of-N 输出 json

三个文件（GLM 那份只能用 `answer`，见上文限制 1）：

| 文件 | 模型 | workspaces 目录 |
|---|---|---|
| `artifacts/best-of-n-20tasks.json` | GLM-5.2 | （已被覆盖） |
| `artifacts/best-of-n-kimi-k3-20tasks.json` | Kimi-K3 | `best-of-n-workspaces/` |
| `artifacts/best-of-n-opus-4-8-20tasks.json` | claude-opus-4-8 | `best-of-n-opus-4-8-workspaces/` |

顶层结构：

```
{
  "schema_version": ...,
  "experiment": ...,
  "n": 5,
  "model": {"mode": "anthropic", "model": "Kimi-K3", "temperature_base": 0.0,
            "temperature_step": 0.2, "top_p": 1.0},
  "summary": {...},
  "results": [ per-task 对象 × 20 ]
}
```

每个 task 对象字段：

```
task_id, difficulty, n, candidates[], best_candidate,
pass_at_1, pass_at_n, best_of_n_correct,
num_internal_passed, num_ground_truth_passed
```

每个 candidate 对象字段（这是训练数据的原子单位）：

```
candidate_id        采样序号（对应一个温度）
temperature         该候选的采样温度
task_id             任务 ID
workspace           该候选运行后的工作区路径（改完的代码在这）
answer              模型最终输出文本（Candidate Final）
internal_passed     verifier（退出码）是否通过  ← 用它做 chosen/rejected 划分
ground_truth_passed 隐藏 GT 是否通过           ← 用它做质量校验
stop_reason         停止原因
tool_steps          工具步数
verification_attempts
```

标签语义见下文 1.3。

### 1.2 轨迹：**两个文件合并才能重建对话**（已实测踩坑）

这里有个容易搞错的地方：

- **`.pico/runs/<run_id>/trace.jsonl` 是审计事件流，不是对话消息**。每行一个事件，
  `event` 字段取值：`run_started` / `prompt_built` / `model_requested` /
  `model_parsed` / `tool_executed` / `checkpoint_created` / `verification_started` /
  `verification_passed` / `verification_failed` / `run_finished`。
- **`.pico/sessions/*.json` 的 `history` 里没有 assistant 的工具调用原文**，
  只有 `user` → `tool`（结果）→ `tool` → `assistant`（最终答案）。

所以对话序列靠两边拼：

| 需要的东西 | 从哪拿 |
|---|---|
| 任务描述 | trace 的 `run_started.user_request` |
| 模型每一步动作 | trace 的 `tool_executed.name` + `.args`（重建成 `<tool>{...}</tool>`） |
| 工具返回 | trace 的 `tool_executed.result` |
| 验证失败证据 | trace 的 `verification_failed.evidence` ← **恢复轨迹的关键** |
| 最终答案 | trace 的 `run_finished.final_answer`（session 兜底） |

两个抽取脚本已按此实现并用真实数据验证过。

### 1.3 标签语义（决定 chosen/rejected 如何划分）

| internal_passed | ground_truth_passed | 含义 | 训练用途 |
|---|---|---|---|
| True | True | 真做对了 | **SFT 正样本 / DPO chosen** |
| True | False | **假完成**：verifier 被骗过或漏测 | **DPO rejected（最有价值）** |
| False | False | 明确失败 | DPO rejected |
| False | True | verifier 误拒（少见） | 单独看，不入训练 |

「internal_passed=True 但 ground_truth_passed=False」这一格就是 FCR 的来源，
把它当 rejected，正是 DPO 要压制的行为——这是整条叙事的核心。

---

## 2. 抽数据（已在真实数据上跑通）

两个脚本都用 `--source <json>:<workspaces 目录>`，可重复传多个模型。
路径会自动从原机器绝对路径重映射到你给的目录。

```bash
TRAIN_TASKS="l1_add_boundary l1_parse_flag l1_cli_exit l1_safe_join l2_config_migration l2_ttl_cache l2_retry_budget l2_string_validator l2_json_merge l2_date_range l2_file_batch l3_register_user"

# SFT：只收 ground_truth_passed 的轨迹（拒绝采样）
python scripts/posttrain/build_sft_from_traces.py \
  --source artifacts/best-of-n-kimi-k3-20tasks.json:artifacts/best-of-n-workspaces \
  --source artifacts/best-of-n-opus-4-8-20tasks.json:artifacts/best-of-n-opus-4-8-workspaces \
  --output data/sft/agent_sft.jsonl \
  --task-ids $TRAIN_TASKS

# DPO：同任务同模型内配对，假完成样本优先当 rejected
python scripts/posttrain/build_dpo_pairs.py \
  --source artifacts/best-of-n-kimi-k3-20tasks.json:artifacts/best-of-n-workspaces \
  --source artifacts/best-of-n-opus-4-8-20tasks.json:artifacts/best-of-n-opus-4-8-workspaces \
  --output data/dpo/pairs.jsonl \
  --task-ids $TRAIN_TASKS \
  --max-pairs-per-task 4
```

**已验证的实际产出**（在 origin/main 的真实 artifacts 上跑的）：

```
SFT: 83 样本（Kimi-K3 33 + claude-opus-4-8 50）
DPO: 19 对（Kimi 11 + opus 8），其中 9 对的 rejected 是假完成样本
     另有 6 对因长度比超阈（1.8）被丢
```

这些数字只统计训练集 12 个任务。旧的 130 条 SFT / 36 对 DPO 是未过滤 20 个任务的
口径，包含测试集泄漏，不能用于本轮训练。

想要更多数据的两个口子：

- SFT 加 `--include-failed` 也收失败轨迹（不建议直接用于 SFT，但可用于分析）
- DPO 调大 `--max-pairs-per-task` 或放宽 `--length-ratio-cap`（放宽会引入长度偏置，慎用）
- 把 A/B 实验的 240 条轨迹也接进来（需少量适配，A/B 产物结构与 Best-of-N 不完全同）

---

## 3. 环境准备（GPU 机器）

```bash
# Python 3.10+，单卡 4090 (24G)
conda create -n pico_posttrain python=3.10 -y
conda activate pico_posttrain

# 先按服务器 CUDA/驱动安装 PyTorch，再装固定的后训练依赖
pip install -r requirements-posttrain.txt
python -c "import torch; assert torch.cuda.is_available(); print(torch.__version__, torch.version.cuda, torch.cuda.get_device_name(0))"
# 可选：用 LLaMA-Factory 替代手写 trl，配置式训练、出错少
#   git clone https://github.com/hiyouga/LLaMA-Factory && pip install -e LLaMA-Factory
```

本轮模型固定为 **Qwen/Qwen2.5-Coder-3B-Instruct**。它在单卡 4090 (24G) 上先用
bf16 普通 LoRA；命令不加 `--load-4bit`。只有实测 OOM 时才安装 `bitsandbytes` 并启用
4bit。所有 adapter、workspace 和结果使用 `qwen3b-*` 名称，避免与旧 7B / 1.5B 口径混淆。

---

## 4. 实验 A：冷启动 SFT（用强模型轨迹蒸馏）

**目的**：把管线打通，并让 3B 学会 pico 的工具调用格式。

这一步的数据来自 Kimi-K3 与 opus-4-8，所以它本质是 **蒸馏**（强模型 → 弱模型），
不是 self-improvement。不要拿它讲“降低谎报率”：强模型的失败是“有能力但自信地跳
结论”，小模型的失败是“能力不足做不完”，两者不是同一个现象。这一步的正确定位是
“冷启动”：让模型先会用工具。

### 4.1 抽数据

见第 2 节命令。抽取逻辑：

1. 读各模型的 best-of-n json，选 `ground_truth_passed == True` 的候选（真做对的）；
2. 把 json 里的原机器绝对路径重映射到本地 workspaces 目录；
3. 从 trace 的 `tool_executed` 事件重建动作序列，`run_finished` 取最终答案；
4. 训练脚本把轨迹展开成逐 assistant turn 的 prompt/completion，只对 completion 算 loss，
   不让模型学"预测工具返回值"；
5. 输出 `data/sft/agent_sft.jsonl`，每条带 `model` / `difficulty` 字段便于后续消融。

### 4.2 训练

```bash
python scripts/posttrain/train_sft_lora.py \
  --base Qwen/Qwen2.5-Coder-3B-Instruct \
  --data data/sft/agent_sft.jsonl \
  --out  outputs/qwen3b-sft-lora \
  --epochs 3 --lr 2e-4 --lora-r 16
```

### 4.3 回测（关键，别省）

把训好的 LoRA 合并或挂载后起本地服务（第 5 节有完整配置），只回测测试集 8 个任务：

```bash
TEST_TASKS="l3_csv_parser l3_transaction_store l3_report_summary l3_password_strength l3_rate_limiter l3_sql_injection l3_memory_leak l2_api_rename"

python scripts/run_verification_experiment.py \
  --model-mode openai --model qwen3b-sft \
  --base-url http://127.0.0.1:8000/v1 --api-key-env PICO_LOCAL_KEY \
  --groups A B --repeats 3 --sleep-between-runs 0 \
  --task-ids $TEST_TASKS \
  --workspace-root artifacts/qwen3b-sft-ab-workspaces \
  --output-json artifacts/qwen3b-sft-ab.json
```

比 SFT 前后：一次通过率（pass@1）、FCR、TSR。**这一步产出的数字才是简历能写的。**

---

## 5. 实验 B：自产数据（self-improvement 的必要前置）

**为何必需**：实验 A 的数据来自强模型，用它做 DPO 存在逻辑断裂——rejected 是
强模型的谎报行为，而要纠正的是 3B 自己的行为，两者失败模式不同。所以 DPO 之前
必须先让 3B 自己跑一轮，产出它自己的成功/失败轨迹。

额外好处：本地模型没有 API 费用与云端限速，可以多轮采样。不要预设 3B 的 FCR
一定更高：如果它几乎不报告完成，FCR 分母反而会太小，无法形成稳定结论。

### 5.1 把本地模型接进 pico

pico 支持四种 `--model-mode`：`fake` / `ollama` / `openai` / `anthropic`。
本地模型走 `ollama` 或 OpenAI 兼容服务（vLLM / sglang / LM Studio 等）。

**方式一：ollama**（最简单，但要先把 LoRA 合并并转成 gguf）

```bash
ollama serve  # 默认 http://127.0.0.1:11434
# pico 侧：--model-mode ollama --model <你的模型名> --ollama-host http://127.0.0.1:11434
```

**方式二：vLLM 起 OpenAI 兼容服务**（推荐，LoRA 可直接挂载不用转格式）

```bash
pip install vllm
vllm serve Qwen/Qwen2.5-Coder-3B-Instruct \
  --enable-lora --lora-modules qwen3b-sft=outputs/qwen3b-sft-lora \
  --port 8000 --max-model-len 8192

# pico 侧需要一个非空 api key（代码里会校验非空）：
export PICO_LOCAL_KEY=dummy-local-key
```

对应的 pico 参数：`--model-mode openai --model qwen3b-sft`
`--base-url http://127.0.0.1:8000/v1 --api-key-env PICO_LOCAL_KEY`

> 注意：`build_model_client()` 会校验 api key 非空，本地服务也必须给一个占位值，
> 否则报 `missing API key in environment variable ...`。

### 5.2 跑 baseline（未训练的原始 3B）

先拿没训过的模型跑一轮，作为后续所有对比的基线：

```bash
# 终端 1：只启动原始 3B；baseline 跑完 Ctrl-C 释放 GPU
vllm serve Qwen/Qwen2.5-Coder-3B-Instruct \
  --port 8000 --max-model-len 8192

# 终端 2
export PICO_LOCAL_KEY=dummy-local-key

# A/B 实验：拿到 3B 自己的 FCR / TSR
python scripts/run_verification_experiment.py \
  --model-mode openai --model Qwen/Qwen2.5-Coder-3B-Instruct \
  --base-url http://127.0.0.1:8000/v1 --api-key-env PICO_LOCAL_KEY \
  --groups A B --repeats 3 \
  --sleep-between-runs 0 \
  --workspace-root artifacts/qwen3b-base-ab-workspaces \
  --output-json artifacts/qwen3b-base-ab.json

python scripts/summarize_ab_results.py --input artifacts/qwen3b-base-ab.json
```

**`--sleep-between-runs 0` 必须显式传**：非 fake 模式默认每次运行间隔 21s（为了避开
云端限速），本地模型不需要，不关会白白等很久。

baseline 跑完先看摘要 `[A]` 下的 `reported_completion`。7B 历史预期是 30+/60；3B 可以更低，但若
**<10/60**，FCR 的分母太小，本轮数字只能作为参考，不能据此下“训练有效/无效”的结论。

### 5.3 产自己的偏好数据

```bash
# Best-of-N：同一任务采 5 个候选，得到天然的 chosen/rejected 候选池
TRAIN_TASKS="l1_add_boundary l1_parse_flag l1_cli_exit l1_safe_join l2_config_migration l2_ttl_cache l2_retry_budget l2_string_validator l2_json_merge l2_date_range l2_file_batch l3_register_user"

python scripts/run_best_of_n_experiment.py \
  --model-mode openai --model qwen3b-sft \
  --base-url http://127.0.0.1:8000/v1 --api-key-env PICO_LOCAL_KEY \
  --n 5 --sleep-between-runs 0 \
  --workspace-root artifacts/qwen3b-bon-r1-workspaces \
  --output-json artifacts/qwen3b-bon-r1.json
```

数据量不够就加轮：改 `--workspace-root` 与 `--output-json` 的名字再跑一轮，
最后把多个 json 作为多个 `--source` 传给抽取脚本。

> **每轮必须用不同的 `--workspace-root`**。上一次实验里 GLM 和 Kimi 共用目录，
> 后跑的直接覆盖了前者的轨迹，GLM 的 Best-of-N 轨迹就永久丢了。

---

## 6. 实验 C：DPO（叙事主力）

**目的**：直接压制"假完成"行为。这是整个项目最强的因果故事——
发现问题（FCR 32.1%）→ 用 verifier 自动标出负样本 → DPO → 看 FCR 是否再降。

### 6.1 造偏好对

用**实验 B 产出的自己的数据**（不是强模型的）：

```bash
TRAIN_TASKS="l1_add_boundary l1_parse_flag l1_cli_exit l1_safe_join l2_config_migration l2_ttl_cache l2_retry_budget l2_string_validator l2_json_merge l2_date_range l2_file_batch l3_register_user"

python scripts/posttrain/build_dpo_pairs.py \
  --source artifacts/qwen3b-bon-r1.json:artifacts/qwen3b-bon-r1-workspaces \
  --output data/dpo/qwen3b-pairs-self.jsonl \
  --task-ids $TRAIN_TASKS \
  --max-pairs-per-task 6
```

抽取逻辑：

- 同一个 `task_id` 下，取 `ground_truth_passed=True` 的轨迹当 **chosen**；
- 取 `ground_truth_passed=False` 的轨迹当 **rejected**，其中优先选
  `internal_passed=True & ground_truth_passed=False`（假完成样本）；
- prompt 用任务描述，chosen/rejected 用各自的完整 assistant 输出（或最终 patch）；
- 同一 prompt 可组多个对（笛卡尔积，但要控数量避免重复主导）。

**必须控长度偏置**：chosen 若普遍比 rejected 长，DPO 会学到"输出越长越好"。
造对时统计两侧 token 长度分布，必要时截断或按长度配平。

### 6.2 训练

```bash
python scripts/posttrain/train_dpo_lora.py \
  --base Qwen/Qwen2.5-Coder-3B-Instruct \
  --sft-adapter outputs/qwen3b-sft-lora \
  --data data/dpo/qwen3b-pairs-self.jsonl \
  --out  outputs/qwen3b-dpo-lora \
  --beta 0.1 --lr 5e-5
```

当前 TRL 会把训练开始前的 SFT policy 作为 reference；脚本预计算 reference log-probs，
避免训练期常驻第二份模型。3B 先用 bf16 普通 LoRA；若 24G 实测 OOM，先把
`--max-len` 降到 2048，再考虑 4bit。

（标准流程是 SFT→DPO，DPO 的 reference model 用 SFT 后的模型；起点是 instruct
模型时也可跳过 SFT 直接 DPO，但这里 A 已经跑了，就接着用。）

### 6.3 回测

同 4.3，重点看 **FCR 相比 5.2 的 baseline 是否下降**。这才是真正的实验结果。

---

## 7. 实验 D：GRPO / RLVR（已实现，边界必读）

### 7.1 一个必须说清的技术障碍

trl 的 `GRPOTrainer` 假设是「prompt → 模型生成一段文本 → reward_func 打分」，
**不支持生成过程中与环境交互**。而 pico 的 agent 任务是多轮的（工具调用 → 观察 →
再决策），完整的 agent RL 需要自定义 rollout（verl / OpenRLHF 那种做法）。

四个方案比较：

| 方案 | 做法 | 问题 |
|---|---|---|
| A. 让模型一次性生成完整轨迹 | 轨迹当一段长文本，事后执行 | 模型会编造工具返回，学到幻觉 |
| B. 步级 GRPO | 每次工具调用当一个 completion | 没有 step-level ground truth |
| C. 轨迹级 GRPO + 自定义 rollout | 自己写 rollout 调 pico 跑 G 次 | 正确但工程量大（几百行） |
| **D. 单轮化**（本脚本采用） | prompt 给带缺陷文件，completion 是修复后文件 | 不再是 agent 任务 |

选 D 的理由：它是唯一能在合理时间内跑通的，而且仍然是真 RLVR。数据集条件正好支持：
20 个任务里 **19 个是单文件、全部小于 500 字节**。

### 7.2 保留与放弃了什么

| 保留 | 放弃 |
|---|---|
| 可验证奖励（rule-based，无 reward model） | 多轮工具调用 |
| 组内相对优势（GRPO 核心） | 上下文管理 |
| 隐藏 GT 与可见测试分离 | 验证失败后的迭代修复 |
| 同一批任务、同一个判题器 | — |

**所以它是「代码修复任务上的 RLVR」，不是 Agentic RL。面试别说成后者。**
真诚地说清这个区别，比夸大有用——“为什么 agent 场景的 RL 难做”本身就是个好回答。

### 7.3 先跑 dry-run（必做）

```bash
python scripts/posttrain/train_grpo_rlvr.py \
  --out outputs/qwen3b-grpo-lora --difficulties L1 L2 L3 --dry-run
```

它用**参考解当 completion 跑一遍 reward**，全部应为 1.0。已验证结果：

```
skipped 1 multi-file task(s): l2_api_rename
selected 19 tasks: ...
  l1_add_boundary  reward=1.0 OK
  ...（19 个全部 1.0）
reward 通路正常，可以开始训练。
```

`l2_api_rename` 是唯一的三文件任务（需同时改 `api.py` 与 `service.py`），
单轮方案对它天然不成立，**脚本会自动排除**——否则它会当一个永不得分的噪声样本。

如果有任务拿不到 1.0，**先别训练**：reward 通路有问题，训了也是学噪声。

### 7.4 训练

```bash
python scripts/posttrain/train_grpo_rlvr.py \
  --base Qwen/Qwen2.5-Coder-3B-Instruct \
  --sft-adapter outputs/qwen3b-sft-lora \
  --out outputs/qwen3b-grpo-lora \
  --difficulties L1 \
  --num-generations 4 --epochs 3 --temperature 0.9
```

首轮建议只用 L1（4 个任务）跑通。扩到 L2/L3 时改用 `--task-ids $TRAIN_TASKS`，不要把
测试集混入 GRPO。三个参数要留意：

- **`--temperature 0.9`（很重要）**：温度太低会导致 G 个候选几乎相同，
  组内优势全为 0，梯度也全为 0——训练看起来在跑但什么也没学。这是 GRPO 最常见的坑。
- **`--num-generations`**：越大优势估计越稳但显存与耗时线性上升。单卡 3B 首轮用 4。
  `per_device_train_batch_size` 必须能被它整除（脚本已自动对齐）。
- **`--lr 1e-5`**：GRPO 比 SFT 敏感得多，学习率大了直接崩。

### 7.5 训练时盯什么

日志里看两个指标：

- **`reward` 均值是否上升** —— 这是学到东西的直接信号
- **`reward_std` 是否接近 0** —— 接近 0 意味着组内无差异（要么全对要么全错），
  此时 GRPO 没有梯度。全对就换更难的任务，全错就先回到 SFT 把基础能力拉上来

### 7.6 回测

同 4.3 / 6.3。注意一个本质问题：**GRPO 训的是单轮代码修复，回测的是多轮 agent 任务**，
两者分布不一致。所以 FCR 不降不意外，要同时报两个结果：

1. **单轮任务上的 reward 提升**（训练集内指标，证明 GRPO 确实在学）
2. **多轮 agent 任务上的 FCR/TSR 变化**（泛化指标，可能无变化）

两者不一致本身就是结论：单轮 RLVR 的收益不自动迁移到多轮 agent 场景。

### 7.7 如果要做真正的 Agentic RL

需要的工程（本项目没做，面试被问可以这么答）：

1. 自定义 rollout：调 pico 跑 G 次完整 agent 任务，每次收集完整轨迹
2. 轨迹级 reward：退出码给最终奖励，可选加步级 shaping
3. 自己算组内优势 + 写 loss（或用 verl 的 agent 接口）
4. 解决 rollout 吞吐：每个样本要跑完整 agent 循环（多轮工具调用 + 跑测试），
   几十秒起；G=8 的一个 batch 就是几分钟。这是 agent RL 的主要瓶颈

---

## 8. 实验 E：PRM 步级信号分析（选做，不需要训练）

已有结论“Best-of-N 瓶颈在筛选器”（opus 的误接受里一半是选择错误），PRM 是改进
筛选器的标准答案。轻量版：用 trace 给每一步打标（工具调用是否有效 / 是否偏离目标），
统计哪一步失败最能预测最终失败。不需要训练，是分析实验，但直接接上你自己定位的瓶颈。

---

## 9. 附带脚本

脚本在 `scripts/posttrain/`，五个文件：

| 文件 | 作用 |
|---|---|
| `build_sft_from_traces.py` | Best-of-N json + trace → SFT jsonl（多模型合并、路径重映射） |
| `build_dpo_pairs.py` | Best-of-N json + trace → DPO 偏好对 jsonl（假完成优先、控长度偏置） |
| `train_sft_lora.py` | trl SFTTrainer + LoRA |
| `train_dpo_lora.py` | trl DPOTrainer + LoRA |
| `train_grpo_rlvr.py` | trl GRPOTrainer + LoRA，隐藏 GT 退出码作 reward，带 `--dry-run` 校验 |

---

## 10. 执行顺序与时间预算

| 步骤 | 成本 | 产出 |
|---|---|---|
| 1. 原始 3B baseline + 检查 A 组报告完成数（第 5.2 节） | 几小时 | FCR/TSR 基线与可解释性检查 |
| 2. 抽强模型轨迹做冷启动 SFT（第 2、4 节） | 半天 | 管线打通，3B 会用工具 |
| 3. 跑 Best-of-N 产自产偏好数据（第 5.3） | 几小时 | 上千条自产轨迹 |
| 4. 用自产数据做 DPO + 回测（第 6 节） | 半天 | **真正的实验结果** |
| 5. GRPO / RLVR（第 7 节） | 1 天 | reward 曲线 + 泛化对比 |
| 6. 可选 PRM 分析（第 8 节） | 半天 | 接上已有的筛选器瓶颈结论 |

时间只够一个就做第 4 步（DPO）：它用自产数据、直接打假完成、与项目主线闭环。
GRPO 的价值在于“跑通过真 RL”这个事实本身（多家 JD 点名），以及能讲清
“为何 agent 场景的 RL 难做”。

投递不必等训练完成：Harness 岗现在就能投（工程版简历）；步骤 4 出数后补算法 bullet
投算法岗。

---

## 11. 口径纪律（沿用项目既有约定）

- 训练产出前不填任何指标数字，缺数据用【待填】占位。
- 小样本结论必须注明 n、不暗示统计显著性。
- 区分清楚：SFT=模仿、DPO=偏好对齐（**不是 RL**）、GRPO/RLVR=真 RL（有 rollout）。
  面试提及务必用准确术语。
- FakeModel 的确定性实验只能表述为"验证机制按设计工作"，不得包装成模型能力提升。
