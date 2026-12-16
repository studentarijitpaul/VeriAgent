"""CPU LoRA training with a shared system prompt and isolated causal branches."""

import argparse
import json
import random
import time
from pathlib import Path

from veriagent.ai.data import examples, inspect
from veriagent.ai.model import identity, load
from veriagent.ai.trainer import tokens
from veriagent.contracts import encode
from veriagent.plugins import require

DATA = Path("training/v2")


def pack(rows):
    """Each branch gets the common prompt and its own history only."""
    import torch

    common = 0
    for column, labels in zip(
        zip(*(ids for ids, _ in rows)), zip(*(labels for _, labels in rows)), strict=True
    ):
        if len(set(column)) != 1 or any(value != -100 for value in labels):
            break
        common += 1
    # Leave at least one prompt token per branch to predict its first target.
    common = max(0, common - 1)
    ids = rows[0][0][:common]
    positions = list(range(common))
    owners = [0] * common
    selected = []
    targets = []
    lengths = []
    for branch, (seq, labels) in enumerate(rows, 1):
        start = len(ids)
        ids.extend(seq[common:])
        positions.extend(range(common, len(seq)))
        owners.extend([branch] * (len(seq) - common))
        count = 0
        for i, value in enumerate(labels[common:]):
            if value != -100:
                selected.append(start + i - 1)
                targets.append(value)
                count += 1
        lengths.append(count)
    owner = torch.tensor(owners)
    allow = ((owner[:, None] == owner[None, :]) | (owner[None, :] == 0)).tril()
    mask = torch.zeros_like(allow, dtype=torch.float32).masked_fill_(
        ~allow, torch.finfo(torch.float32).min
    )
    return (
        {
            "input_ids": torch.tensor([ids]),
            "position_ids": torch.tensor([positions]),
            "attention_mask": mask[None, None, :, :],
            "logits_to_keep": torch.tensor(selected),
            "use_cache": False,
        },
        torch.tensor(targets),
        lengths,
    )


def losses(model, rows):
    import torch

    kwargs, targets, lengths = pack(rows)
    logits = model(**kwargs).logits.squeeze(0)
    per_token = torch.nn.functional.cross_entropy(logits, targets, reduction="none")
    values = torch.stack([chunk.mean() for chunk in per_token.split(lengths)])
    require(torch.isfinite(values).all().item(), "Nonfinite loss.")
    return values


def groups(rows, n):
    for i in range(0, len(rows), n):
        yield rows[i : i + n]


def main():
    import torch
    from peft import LoraConfig, TaskType, get_peft_model

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path("models/large"))
    parser.add_argument("--out", type=Path, default=Path("runs/expanded"))
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--layers", type=int, default=16)
    parser.add_argument(
        "--warm-start",
        type=Path,
        help="Continue from a completed fit_v2 epoch with fresh AdamW and reduced memory use.",
    )
    args = parser.parse_args()
    require(
        0 < args.batch <= 8 and 0 < args.epochs <= 10 and not args.out.exists(),
        "Use a new output directory, 1–10 epochs and 1–8 examples per batch.",
    )
    counts = inspect(DATA / "train.jsonl", DATA / "validation.jsonl")
    seed = 42
    rng = random.Random(seed)
    torch.manual_seed(seed)
    previous_epoch = updates = 0
    if args.warm_start:
        saved = json.loads((args.warm_start / "metrics.json").read_bytes())
        require(
            saved["examples"] == counts
            and saved["adapted_layers"] == args.layers
            and saved["batch_size"] == args.batch
            and saved["seed"] == seed,
            "Use matching fit_v2 data and settings for a warm start.",
        )
        previous_epoch, updates = saved["epoch"], saved["steps"]
    tokenizer, model = load(args.base, args.warm_start, device="cpu", train=True)
    depth = model.config.num_hidden_layers
    require(
        0 < args.layers <= depth and model.config.model_type == "qwen2",
        "Select a valid Qwen2 layer count.",
    )
    if args.warm_start:
        model.gradient_checkpointing_enable(
            gradient_checkpointing_kwargs={"use_reentrant": False}
        )
    else:
        config = LoraConfig(
            task_type=TaskType.CAUSAL_LM,
            r=8,
            lora_alpha=16,
            lora_dropout=0.05,
            layers_to_transform=list(range(depth - args.layers, depth)),
            target_modules=["q_proj", "v_proj"],
            bias="none",
        )
        model = get_peft_model(model, config)
    params = [p for p in model.parameters() if p.requires_grad]
    lr = 0.0001 if args.warm_start else 0.0003
    opt = torch.optim.AdamW(params, lr=lr)
    train, val = (
        [tokens(tokenizer, pair, 768) for pair in examples(DATA / name, set())]
        for name in ("train.jsonl", "validation.jsonl")
    )
    signature = identity(args.base)
    source = json.loads((args.base / "source.json").read_text())
    args.out.mkdir(parents=True)
    for _ in range(previous_epoch):
        rng.shuffle(train)
    start = time.monotonic()
    for epoch in range(previous_epoch + 1, previous_epoch + args.epochs + 1):
        rng.shuffle(train)
        model.train()
        train_losses = []
        for batch in groups(train, args.batch):
            opt.zero_grad(set_to_none=True)
            values = losses(model, batch)
            train_losses.extend(values.detach().tolist())
            values.mean().backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0, error_if_nonfinite=True)
            opt.step()
            updates += 1
            if updates == 1 or updates % 5 == 0:
                print(
                    f"Epoch {epoch} | updates {updates} | loss {sum(train_losses) / len(train_losses):.4f} | {time.monotonic() - start:.1f}s",
                    flush=True,
                )
        model.eval()
        with torch.inference_mode():
            val_losses = [
                item
                for batch in groups(val, args.batch)
                for item in losses(model, batch).tolist()
            ]
        metrics = {
            **source,
            "epoch": epoch,
            "warm_start_epoch": previous_epoch or None,
            "steps": updates,
            "seed": seed,
            "lr": lr,
            "device": "cpu",
            "batch_size": args.batch,
            "adapted_layers": args.layers,
            "examples": counts,
            "trainable_parameters": sum(p.numel() for p in params),
            "train_loss": sum(train_losses) / len(train_losses),
            "validation_loss": sum(val_losses) / len(val_losses),
        }
        dest = args.out / f"epoch-{epoch}"
        model.save_pretrained(dest, safe_serialization=True, save_embedding_layers=False)
        (dest / "identity.json").write_bytes(encode(signature))
        (dest / "metrics.json").write_bytes(encode(metrics))
        print(metrics, flush=True)


if __name__ == "__main__":
    main()
