#!/usr/bin/env python3
"""GRPO / RLVR：用隐藏 Ground Truth 的退出码作为可验证奖励训练模型。

设计取舍（面试会问，先说清楚边界）：
--------------------------------------------------------------------
trl 的 GRPOTrainer 假设「prompt → 模型生成一段文本 → reward_func 打分」，
不支持生成过程中与环境交互。而 pico 的 agent 任务是多轮的（工具调用 → 观察 →
再决策），完整的 agent RL 需要自定义 rollout（verl / OpenRLHF 那种做法）。

本脚本采用**单轮化**方案：prompt 给出带缺陷的完整文件，completion 是修复后的
完整文件，reward 由隐藏 GT 脚本的退出码给出。

- 保留了什么：可验证奖励（rule-based，无 reward model）、组内相对优势、
  隐藏 GT 与可见测试分离、同一批任务与同一个判题器。
- 放弃了什么：多轮工具调用、上下文管理、验证失败后的迭代修复。

所以它是 **代码修复任务上的 RLVR**，不是 Agentic RL。别把它说成后者。
数据集条件支持这个简化：20 个任务里 19 个是单文件，全部 < 500 字节。

用法：
    python scripts/posttrain/train_grpo_rlvr.py \
        --base Qwen/Qwen2.5-Coder-1.5B-Instruct \
        --sft-adapter outputs/sft-lora \
        --out outputs/grpo-lora \
        --difficulties L1 L2 \
        --num-generations 4 --epochs 3

先用 --dry-run 检查 prompt 与 reward 是否正常，再正式训练。
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

SYSTEM_PROMPT = (
    "You are a precise code repair assistant. "
    "The user gives you a Python file that contains a defect. "
    "Return the complete corrected file content and nothing else: "
    "no explanation, no markdown fences, no commentary."
)


def build_arg_parser():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="Qwen/Qwen2.5-Coder-1.5B-Instruct")
    parser.add_argument("--sft-adapter", type=Path, default=None, help="以 SFT adapter 为起点（推荐）")
    parser.add_argument("--manifest", type=Path, default=ROOT / "benchmarks/verification_tasks.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--difficulties",
        nargs="+",
        default=["L1"],
        help="用哪些难度的任务（L1/L2/L3）。首轮建议只用 L1，跑通再扩",
    )
    parser.add_argument("--task-ids", nargs="+", default=None, help="只用指定任务，覆盖 --difficulties")
    parser.add_argument("--epochs", type=float, default=3.0)
    parser.add_argument("--lr", type=float, default=1e-5)
    parser.add_argument("--num-generations", type=int, default=4, help="GRPO 的 G：每个 prompt 采样几个候选")
    parser.add_argument("--max-completion-len", type=int, default=512)
    parser.add_argument("--max-prompt-len", type=int, default=1024)
    parser.add_argument("--temperature", type=float, default=0.9, help="采样温度，太低会导致组内无差异")
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--grad-accum", type=int, default=4)
    parser.add_argument("--gt-timeout", type=int, default=30)
    parser.add_argument("--load-4bit", action="store_true")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只打印构造好的 prompt 与参考解的 reward（应为 1.0），不训练",
    )
    return parser


def load_tasks(manifest: Path, difficulties, task_ids):
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    tasks = payload["tasks"] if isinstance(payload, dict) else payload
    if task_ids:
        wanted = set(task_ids)
        return [t for t in tasks if t["id"] in wanted]
    wanted = set(difficulties)
    return [t for t in tasks if t.get("difficulty") in wanted]


def source_files(task: dict) -> list[Path]:
    """任务 fixture 里的源文件（排除 tests/ 与 __init__.py）。"""
    fixture = ROOT / task["fixture_repo"]
    return sorted(
        p for p in fixture.rglob("*.py") if p.is_file() and "tests" not in p.parts and p.name != "__init__.py"
    )


def target_file(task: dict) -> Path:
    """找出任务里那个待修复的源文件。"""
    candidates = source_files(task)
    if not candidates:
        raise ValueError(f"no target file found in {task['fixture_repo']}")
    return candidates[0]


def build_prompt(task: dict) -> tuple[str, str]:
    """返回 (prompt 文本, 目标文件在 fixture 内的相对路径)。"""
    fixture = ROOT / task["fixture_repo"]
    path = target_file(task)
    relative = path.relative_to(fixture)
    body = path.read_text(encoding="utf-8")
    prompt = (
        f"Task: {task['prompt']}\n\n"
        f"File `{relative}` currently contains:\n"
        f"```python\n{body}\n```\n\n"
        f"Return the complete corrected content of `{relative}`."
    )
    return prompt, str(relative)


def strip_fences(text: str) -> str:
    """去掉模型可能输出的 markdown 代码围栏。"""
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    lines = lines[1:]  # 去掉 ```python
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip()


def score_completion(task: dict, relative_path: str, completion: str, gt_timeout: int) -> float:
    """把 completion 写进 fixture 副本，跑隐藏 GT，退出码 0 得 1.0 分。

    每次打分用独立临时目录，避免候选之间互相污染。
    """
    gt = task.get("ground_truth_verifier", {})
    if gt.get("kind") != "external_python":
        return 0.0
    entrypoint = ROOT / gt["entrypoint"]
    if not entrypoint.exists():
        return 0.0

    code = strip_fences(completion)
    if not code:
        return 0.0

    with tempfile.TemporaryDirectory(prefix="grpo-reward-") as tmp:
        workspace = Path(tmp) / "ws"
        shutil.copytree(ROOT / task["fixture_repo"], workspace)
        (workspace / relative_path).write_text(code, encoding="utf-8")
        try:
            result = subprocess.run(
                [sys.executable, str(entrypoint), str(workspace)],
                capture_output=True,
                text=True,
                timeout=gt_timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return 0.0
        except OSError:
            return 0.0
    return 1.0 if result.returncode == 0 else 0.0


def main() -> int:
    args = build_arg_parser().parse_args()

    tasks = load_tasks(args.manifest, args.difficulties, args.task_ids)
    if not tasks:
        raise SystemExit("no tasks selected; check --difficulties / --task-ids")

    records = []
    skipped_multifile = []
    for task in tasks:
        # 单轮单文件方案对跨文件修改任务不成立（如 l2_api_rename 需同时改
        # api.py 与 service.py），这类任务直接排除，不要留在训练集里当永不得分的噪声。
        if len(source_files(task)) > 1:
            skipped_multifile.append(task["id"])
            continue
        prompt, relative = build_prompt(task)
        records.append({"task": task, "prompt": prompt, "relative": relative})

    if skipped_multifile:
        print(f"skipped {len(skipped_multifile)} multi-file task(s): {', '.join(skipped_multifile)}")
        print("  原因：单轮单文件输出无法完成跨文件修改，保留只会引入恒为 0 的奖励噪声")
    if not records:
        raise SystemExit("no single-file tasks selected")
    print(f"selected {len(records)} tasks: {', '.join(r['task']['id'] for r in records)}")

    # dry-run：用参考解当 completion 验证 reward 通路（应全为 1.0）
    if args.dry_run:
        print("\n=== dry-run：用 reference_solution 校验 reward 通路 ===")
        all_ok = True
        for rec in records:
            task = rec["task"]
            reference = ROOT / task["reference_solution"] / rec["relative"]
            if not reference.exists():
                print(f"  {task['id']:26} SKIP (reference not found: {rec['relative']})")
                all_ok = False
                continue
            reward = score_completion(
                task, rec["relative"], reference.read_text(encoding="utf-8"), args.gt_timeout
            )
            flag = "OK " if reward == 1.0 else "FAIL"
            print(f"  {task['id']:26} reward={reward:.1f} {flag}")
            all_ok = all_ok and reward == 1.0
        print("\n=== 第一个任务的 prompt ===")
        print(records[0]["prompt"])
        if not all_ok:
            print("\n警告：有任务的参考解拿不到满分，reward 通路有问题，先别训练。")
            return 1
        print("\nreward 通路正常，可以开始训练。")
        return 0

    import torch
    from datasets import Dataset
    from peft import LoraConfig, PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from trl import GRPOConfig, GRPOTrainer

    tokenizer = AutoTokenizer.from_pretrained(args.base, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    # 以 task_id 为索引，reward 函数靠它反查任务配置
    index = {rec["prompt"]: rec for rec in records}
    dataset = Dataset.from_list(
        [
            {
                "prompt": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": rec["prompt"]},
                ],
                "raw_prompt": rec["prompt"],
            }
            for rec in records
        ]
    )

    def ground_truth_reward(completions, raw_prompt, **kwargs):
        """trl 会把 dataset 的其余列按名字传进来，这里用 raw_prompt 反查任务。"""
        scores = []
        for completion, key in zip(completions, raw_prompt):
            rec = index[key]
            text = completion[-1]["content"] if isinstance(completion, list) else completion
            scores.append(score_completion(rec["task"], rec["relative"], text, args.gt_timeout))
        return scores

    model_kwargs = {"trust_remote_code": True, "torch_dtype": torch.bfloat16}
    if args.load_4bit:
        from transformers import BitsAndBytesConfig

        model_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_quant_type="nf4",
        )

    model = AutoModelForCausalLM.from_pretrained(args.base, **model_kwargs)
    peft_config = None
    if args.sft_adapter is not None:
        model = PeftModel.from_pretrained(model, str(args.sft_adapter), is_trainable=True)
        print(f"loaded SFT adapter from {args.sft_adapter} as GRPO policy starting point")
    else:
        peft_config = LoraConfig(
            r=args.lora_r,
            lora_alpha=args.lora_alpha,
            lora_dropout=0.05,
            bias="none",
            task_type="CAUSAL_LM",
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        )

    config = GRPOConfig(
        output_dir=str(args.out),
        num_train_epochs=args.epochs,
        learning_rate=args.lr,
        num_generations=args.num_generations,
        # per_device_train_batch_size 必须能被 num_generations 整除
        per_device_train_batch_size=args.num_generations,
        gradient_accumulation_steps=args.grad_accum,
        gradient_checkpointing=True,
        max_completion_length=args.max_completion_len,
        max_prompt_length=args.max_prompt_len,
        temperature=args.temperature,
        logging_steps=1,
        save_strategy="epoch",
        bf16=True,
        report_to=[],
    )

    trainer = GRPOTrainer(
        model=model,
        args=config,
        train_dataset=dataset,
        reward_funcs=ground_truth_reward,
        processing_class=tokenizer,
        peft_config=peft_config,
    )
    trainer.train()
    trainer.save_model(str(args.out))
    print(f"saved GRPO adapter -> {args.out}")
    print("下一步：起本地服务挂这个 adapter，用 scripts/run_verification_experiment.py 回测 FCR/TSR")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
