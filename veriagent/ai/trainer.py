"""Single-device supervised LoRA. Score only the assistant response."""

import json
import math
import random

from ..contracts import compile_prompt, encode
from ..plugins import Invalid, require
from .data import examples, inspect
from .model import generate, identity, load, prefix


def tokens(tokenizer, pair, limit):
    text, answer = pair
    prompt = prefix(tokenizer, text)
    target = tokenizer.encode(answer, add_special_tokens=False) + [tokenizer.eos_token_id]
    require(
        len(prompt) + len(target) <= limit,
        "Example exceeds context. Shorten it or increase --length.",
    )
    return prompt + target, [-100] * len(prompt) + target


def loss_for(model, batch):
    import torch

    ids, labels = batch
    loss = model(
        input_ids=torch.tensor([ids], device=model.device),
        labels=torch.tensor([labels], device=model.device),
        use_cache=False,
    ).loss
    require(
        torch.isfinite(loss).item(),
        "Nonfinite loss. Check the device, examples and learning rate.",
    )
    return loss


def train(args):
    import torch
    from peft import LoraConfig, TaskType, get_peft_model

    require(
        1 <= args.epochs <= 100
        and 1 <= args.rank <= 64
        and 128 <= args.length <= 2048
        and 0 < args.lr <= 0.01
        and args.max_steps >= 0,
        "Invalid training settings.",
    )
    require(
        not args.out.exists(), "Select a fresh --out directory. Existing runs are preserved."
    )
    counts = inspect(args.train, args.validation)
    torch.manual_seed(args.seed)
    tok, model = load(args.base, args.adapter, args.device, train=True)
    limit = min(model.config.max_position_embeddings, args.length)
    if not args.adapter:
        config = LoraConfig(
            task_type=TaskType.CAUSAL_LM,
            r=args.rank,
            lora_alpha=2 * args.rank,
            lora_dropout=0.05,
            target_modules=["q_proj", "v_proj"],
            bias="none",
        )
        model = get_peft_model(model, config)
    if model.device.type == "cuda":
        model.gradient_checkpointing_enable(
            gradient_checkpointing_kwargs={"use_reentrant": False}
        )
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=args.lr)
    # Reject long examples before the first update. Keep the starter trainer single-example.
    train_set = [tokens(tok, row, limit) for row in examples(args.train, set())]
    val_set = [tokens(tok, row, limit) for row in examples(args.validation, set())]
    signature = identity(args.base)
    args.out.mkdir(parents=True, exist_ok=False)
    rng = random.Random(args.seed)
    steps = 0
    for epoch in range(1, args.epochs + 1):
        rng.shuffle(train_set)
        model.train()
        losses = []
        for batch in train_set:
            opt.zero_grad(set_to_none=True)
            loss = loss_for(model, batch)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0, error_if_nonfinite=True)
            opt.step()
            losses.append(loss.item())
            steps += 1
            if args.max_steps and steps >= args.max_steps:
                break
        model.eval()
        with torch.inference_mode():
            heldout = math.fsum(loss_for(model, b).item() for b in val_set) / len(val_set)
        folder = args.out / f"epoch-{epoch}"
        model.save_pretrained(folder, safe_serialization=True, save_embedding_layers=False)
        metrics = {
            "epoch": epoch,
            "steps": steps,
            "seed": args.seed,
            "lr": args.lr,
            "device": model.device.type,
            "examples": counts,
            "trainable_parameters": sum(p.numel() for p in params),
            "train_loss": math.fsum(losses) / len(losses),
            "validation_loss": heldout,
        }
        source = args.base / "source.json"
        if source.is_file():
            provenance = json.loads(source.read_text())
            metrics["model"] = provenance["model"]
            metrics["revision"] = provenance["revision"]
        (folder / "metrics.json").write_bytes(encode(metrics))
        (folder / "identity.json").write_bytes(encode(signature))
        print(f"Epoch {epoch} · updates {steps} · validation loss {heldout:.4f}", flush=True)
        if args.max_steps and steps >= args.max_steps:
            break
    return {"adapter": str(folder), **metrics}


def evaluate(args):
    bundle = load(args.base, args.adapter, args.device)
    result = {
        "total": 0,
        "valid": 0,
        "exact": 0,
        "question_expected": 0,
        "question_returned": 0,
        "invalid": 0,
    }
    for text, answer in examples(args.validation, set()):
        expected = json.loads(answer)
        result["total"] += 1
        result["question_expected"] += int("question" in expected)
        try:
            output = generate(bundle, text)
        except Invalid:
            result["invalid"] += 1
            continue
        result["valid"] += 1
        result["question_returned"] += int("question" in output)
        if "instructions" in expected and "instructions" in output:
            match = encode(compile_prompt(output["instructions"])) == encode(
                compile_prompt(expected["instructions"])
            )
        else:
            match = expected == output
        result["exact"] += int(match)
    return result
