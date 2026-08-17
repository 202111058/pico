#!/usr/bin/env python3
"""LoRA SFT：在 agent 轨迹上做拒绝采样微调。

只在 assistant turn 上算 loss（completion-only），避免模型去学"预测工具返回值"。

用法：
    python scripts/posttrain/train_sft_lora.py \
        --base Qwen/Qwen2.5-Coder-3B-Instruct \
        --data data/sft/agent_sft.jsonl \
        --out  outputs/qwen3b-sft-lora \
        --epochs 3 --lr 2e-4 --lora-r 16

依赖：torch transformers peft trl datasets accelerate
"""

import argparse
import json
from pathlib import Path


def build_arg_parser():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="Qwen/Qwen2.5-Coder-3B-Instruct")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs", type=float, default=3.0)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--grad-accum", type=int, default=8)
    parser.add_argument("--max-len", type=int, default=4096)
    parser.add_argument("--load-4bit", action="store_true", help="显存紧张时开 QLoRA")
    return parser


def load_samples(path: Path):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def expand_assistant_turns(rows):
    """把多轮轨迹展开成逐 assistant turn 的 prompt/completion 样本。

    prompt-completion 格式让 TRL 只对 completion 计算 loss，不依赖模型 chat
    template 是否能返回 assistant token mask；每个 completion 只含一个 assistant
    turn，因此不会把 user/tool 返回值当训练目标。
    """
    examples = []
    for row in rows:
        messages = row.get("messages", [])
        for index, message in enumerate(messages):
            if message.get("role") != "assistant":
                continue
            prompt = messages[:index]
            if prompt:
                examples.append({"prompt": prompt, "completion": [message]})
    return examples


def main() -> int:
    args = build_arg_parser().parse_args()

    import torch
    from datasets import Dataset
    from peft import LoraConfig
    from transformers import AutoTokenizer
    from trl import SFTConfig, SFTTrainer

    rows = load_samples(args.data)
    print(f"loaded {len(rows)} samples from {args.data}")
    if not rows:
        raise SystemExit("no samples; run build_sft_from_traces.py first")

    tokenizer = AutoTokenizer.from_pretrained(args.base, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    examples = expand_assistant_turns(rows)
    if not examples:
        raise SystemExit("no assistant turns found in SFT samples")
    print(f"expanded to {len(examples)} assistant-turn training examples")
    dataset = Dataset.from_list(examples)

    model_kwargs = {"trust_remote_code": True, "torch_dtype": torch.bfloat16}
    if args.load_4bit:
        from transformers import BitsAndBytesConfig

        model_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_quant_type="nf4",
        )

    peft_config = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )

    config = SFTConfig(
        output_dir=str(args.out),
        num_train_epochs=args.epochs,
        learning_rate=args.lr,
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        gradient_checkpointing=True,
        max_length=args.max_len,
        logging_steps=5,
        save_strategy="epoch",
        bf16=True,
        report_to=[],
        # 数据已拆成 prompt + 单个 assistant completion，只训练 completion。
        completion_only_loss=True,
        model_init_kwargs=model_kwargs,
    )

    trainer = SFTTrainer(
        model=args.base,
        args=config,
        train_dataset=dataset,
        processing_class=tokenizer,
        peft_config=peft_config,
    )
    trainer.train()
    trainer.save_model(str(args.out))
    print(f"saved LoRA adapter -> {args.out}")
    print("下一步：把 adapter 挂载/合并后起本地服务，用 scripts/run_verification_experiment.py 回测 FCR/TSR")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
