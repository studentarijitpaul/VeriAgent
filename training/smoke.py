"""Exercise real CPU LoRA updates on a tiny random Qwen2 model. No Hub access."""

import os
import tempfile
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"

import torch
from safetensors.torch import load_file
from tokenizers import Tokenizer, models, pre_tokenizers
from transformers import PreTrainedTokenizerFast, Qwen2Config, Qwen2ForCausalLM

from veriagent.ai.__main__ import parser
from veriagent.ai.data import examples
from veriagent.ai.model import load
from veriagent.ai.trainer import evaluate, tokens, train


def miniature(folder):
    core = Tokenizer(
        models.WordLevel(
            {"<pad>": 0, "<unk>": 1, "<end>": 2, "the": 3, "a": 4, "=": 5}, unk_token="<unk>"
        )
    )
    core.pre_tokenizer = pre_tokenizers.Whitespace()
    tokenizer = PreTrainedTokenizerFast(
        tokenizer_object=core, unk_token="<unk>", pad_token="<pad>", eos_token="<end>"
    )
    tokenizer.chat_template = "{% for m in messages %}{{ m['role'] + ' ' + m['content'] + ' ' }}{% endfor %}{% if add_generation_prompt %}assistant {% endif %}"
    tokenizer.save_pretrained(folder)
    model = Qwen2ForCausalLM(
        Qwen2Config(
            vocab_size=len(tokenizer),
            hidden_size=32,
            intermediate_size=64,
            num_hidden_layers=1,
            num_attention_heads=4,
            num_key_value_heads=2,
            max_position_embeddings=2048,
            eos_token_id=2,
            pad_token_id=0,
        )
    )
    model.save_pretrained(folder, safe_serialization=True)
    return tokenizer


def run(folder):
    torch.set_num_threads(1)
    torch.manual_seed(42)
    base = folder / "base"
    tok = miniature(base)
    args = parser().parse_args(
        [
            "train",
            "--base",
            str(base),
            "--max-steps",
            "2",
            "--out",
            str(folder / "test"),
            "--device",
            "cpu",
        ]
    )
    pair = next(examples(args.train, set()))
    ids, labels = tokens(tok, pair, 768)
    assert labels[0] == -100 and labels[-1] == tok.eos_token_id and len(ids) == len(labels)
    before = (base / "model.safetensors").read_bytes()
    result = train(args)
    assert result["steps"] == 2
    args.adapter = Path(result["adapter"])
    weights = load_file(args.adapter / "adapter_model.safetensors")
    assert any("lora_B" in k and torch.count_nonzero(v) for k, v in weights.items())
    assert before == (base / "model.safetensors").read_bytes()
    load(base, args.adapter, "cpu")
    args.out = folder / "warm"
    args.max_steps = 1
    assert train(args)["steps"] == 1
    args.validation = folder / "one.jsonl"
    args.validation.write_bytes(
        Path("training/validation.jsonl").read_bytes().splitlines()[0] + b"\n"
    )
    assert evaluate(args)["invalid"] == 1
    print(
        "CPU LoRA update, frozen base, safe reload, warm start and invalid draft handling passed."
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
