#!/usr/bin/env python3
"""LoRA DPO：在偏好对上做偏好对齐（不是 RL，是分类损失）。

标准流程：先加载 SFT 后的 adapter 作为 policy 起点，reference model 用同一个 base
（或 SFT adapter）——本脚本默认用 SFT adapter 作为 policy，base 作为隐式 reference。

用法：
    python scripts/posttrain/train_dpo_lora.py \
        --base Qwen/Qwen2.5-Coder-1.5B-Instruct \
        --sft-adapter outputs/sft-lora \
        --data data/dpo/pairs.jsonl \
        --out  outputs/dpo-lora \
        --beta 0.1 --lr 5e-5

依赖：torch transformers peft trl datasets accelerate
"""

import argparse
import json
from pathlib import Path


def build_arg_parser():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="Qwen/Qwen2.5-Coder-1.5B-Instruct")
    parser.add_argument("--sft-adapter", type=Path, default=None, help="SFT LoRA 目录；不给就直接从 base 起 DPO")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs", type=float, default=1.0)
    parser.add_argument("--lr", type=float, default=5e-5)
    parser.add_argument("--beta", type=float, default=0.1)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--grad-accum", type=int, default=8)
    parser.add_argument("--max-len", type=int, default=4096)
    parser.add_argument("--max-prompt-len", type=int, default=1024)
    parser.add_argument("--load-4bit", action="store_true")
    return parser


def load_pairs(path: Path):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def main() -> int:
    args = build_arg_parser().parse_args()

    import torch
    from datasets import Dataset
    from peft import LoraConfig, PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from trl import DPOConfig, DPOTrainer

    rows = load_pairs(args.data)
    print(f"loaded {len(rows)} DPO pairs from {args.data}")
    if not rows:
        raise SystemExit("no pairs; run build_dpo_pairs.py first")

    tokenizer = AutoTokenizer.from_pretrained(args.base, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    dataset = Dataset.from_list(
        [{"prompt": r["prompt"], "chosen": r["chosen"], "rejected": r["rejected"]} for r in rows]
    )

    model_kwargs = {"trust_remote_code": True, "torch_dtype": torch.bfloat16}
    if args.load_4bit:
        from transformers import BitsAndBytesConfig

        model_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_quant_type="nf4",
        )

    # policy：base + 可选 SFT adapter
    policy = AutoModelForCausalLM.from_pretrained(args.base, **model_kwargs)
    if args.sft_adapter is not None:
        policy = PeftModel.from_pretrained(policy, str(args.sft_adapter), is_trainable=True)
        print(f"loaded SFT adapter from {args.sft_adapter} as DPO policy starting point")

    peft_config = None
    if args.sft_adapter is None:
        # 没有 SFT 起点时，本步骤新建一个 LoRA adapter 做 DPO
        peft_config = LoraConfig(
            r=args.lora_r,
            lora_alpha=args.lora_alpha,
            lora_dropout=0.05,
            bias="none",
            task_type="CAUSAL_LM",
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        )

    config = DPOConfig(
        output_dir=str(args.out),
        num_train_epochs=args.epochs,
        learning_rate=args.lr,
        beta=args.beta,
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        gradient_checkpointing=True,
        max_length=args.max_len,
        max_prompt_length=args.max_prompt_len,
        logging_steps=5,
        save_strategy="epoch",
        bf16=True,
        report_to=[],
        # 长度归一化，抑制 chosen 更长导致的偏置
        loss_type="sigmoid",
    )

    trainer = DPOTrainer(
        model=policy,
        ref_model=None,  # peft 时会自动用 base 作 reference
        args=config,
        train_dataset=dataset,
        processing_class=tokenizer,
        peft_config=peft_config,
    )
    trainer.train()
    trainer.save_model(str(args.out))
    print(f"saved DPO adapter -> {args.out}")
    print("下一步：起本地服务，用 scripts/run_verification_experiment.py 回测 FCR")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
