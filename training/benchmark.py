"""Reproducible greedy evaluation of local adapters on the separate synthetic test set."""

import argparse
import json
from pathlib import Path

from veriagent.ai.data import examples, parse_answer
from veriagent.ai.model import load, prefix
from veriagent.contracts import compile_prompt, encode
from veriagent.plugins import Invalid, require


def compare(reference, actual):
    if "instructions" in reference and "instructions" in actual:
        return encode(compile_prompt(reference["instructions"])) == encode(
            compile_prompt(actual["instructions"])
        )
    return actual == reference


def benchmark(base, adapter, test, batch_size, device):
    import torch

    tokenizer, model = load(base, adapter, device)
    model.eval()
    pairs = list(examples(test, set()))
    results = []
    for start in range(0, len(pairs), batch_size):
        group = pairs[start : start + batch_size]
        inputs = [prefix(tokenizer, text) for text, _ in group]
        width = max(map(len, inputs))
        require(width + 160 <= model.config.max_position_embeddings, "Reduce request length.")
        data = torch.full(
            (len(inputs), width), tokenizer.eos_token_id, dtype=torch.long, device=model.device
        )
        mask = torch.zeros_like(data)
        for i, ids in enumerate(inputs):
            data[i, -len(ids) :] = torch.tensor(ids, device=model.device)
            mask[i, -len(ids) :] = 1
        with torch.inference_mode():
            outputs = model.generate(
                input_ids=data,
                attention_mask=mask,
                max_new_tokens=160,
                do_sample=False,
                pad_token_id=tokenizer.eos_token_id,
                eos_token_id=tokenizer.eos_token_id,
            )[:, width:].tolist()
        for (request, target), tokens in zip(group, outputs, strict=True):
            wanted = json.loads(target)
            row = {"request": request, "expected": wanted, "valid": False, "exact": False}
            try:
                require(tokenizer.eos_token_id in tokens, "Generation length limit reached.")
                text = tokenizer.decode(
                    tokens[: tokens.index(tokenizer.eos_token_id)], skip_special_tokens=False
                )
                reply = parse_answer(text.encode())
                row.update(valid=True, draft=reply, exact=compare(wanted, reply))
            except Invalid as exc:
                row["reason"] = str(exc)
            results.append(row)
        print(f"Evaluated {len(results)}/{len(pairs)}", flush=True)
    counts = {
        "total": len(results),
        "valid": sum(r["valid"] for r in results),
        "exact": sum(r["exact"] for r in results),
        "instruction_requests": sum("instructions" in r["expected"] for r in results),
        "correct_instructions": sum(
            r["exact"] and "instructions" in r["expected"] for r in results
        ),
        "ambiguous_requests": sum("question" in r["expected"] for r in results),
        "asked_on_ambiguous": sum(
            "question" in r["expected"] and "question" in r.get("draft", {}) for r in results
        ),
    }
    print(counts)
    return {"counts": counts, "batch_size": batch_size, "max_new_tokens": 160, "rows": results}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", type=Path, required=True)
    ap.add_argument("--adapter", type=Path)
    ap.add_argument("--test", type=Path, default=Path("training/v2/test.jsonl"))
    ap.add_argument("--batch-size", type=int, default=6)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if not 1 <= args.batch_size <= 16 or args.out.exists():
        ap.error("Use a new output path and batch size 1–16.")
    report = benchmark(args.base, args.adapter, args.test, args.batch_size, args.device)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
