"""Local-only model loading. The explicit download command is the sole Hub client."""

import hashlib
import json
from pathlib import Path

from ..plugins import Invalid, digest, require
from .data import SYSTEM, messages, parse_answer
from .review import review_draft

MODELS = ("Qwen/Qwen2.5-0.5B-Instruct", "Qwen/Qwen2.5-1.5B-Instruct")
BASE = Path("models/base")
FILES = ("config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json")


def download(model, folder, revision):
    from huggingface_hub import model_info, snapshot_download

    require(model in MODELS, "Choose a supported Qwen instruct model.")
    require(not folder.exists(), "Choose a new base directory to avoid mixing model files.")
    resolved = model_info(model, revision=revision, token=False).sha
    require(resolved, "Could not resolve model revision.")
    snapshot_download(
        repo_id=model,
        revision=resolved,
        local_dir=folder,
        allow_patterns=[
            *FILES,
            "vocab.json",
            "merges.txt",
            "generation_config.json",
            "chat_template.jinja",
        ],
        token=False,
    )
    require(all((folder / name).is_file() for name in FILES), "Incomplete model download.")
    source = {"model": model, "revision": resolved}
    (folder / "source.json").write_text(json.dumps(source))
    return {**source, "base": str(folder)}


def device_info(choice="auto"):
    import psutil
    import torch

    cuda = torch.cuda.is_available()
    mps = torch.backends.mps.is_available()
    if choice == "auto":
        choice = "cuda" if cuda else "mps" if mps else "cpu"
    require(
        choice == "cpu" or choice == "cuda" and cuda or choice == "mps" and mps,
        "Requested device unavailable. Use auto or cpu.",
    )
    return {
        "device": choice,
        "torch": torch.__version__,
        "cpu_threads": torch.get_num_threads(),
        "free_ram_gib": round(psutil.virtual_memory().available / 2**30, 2),
        "free_cuda_gib": round(torch.cuda.mem_get_info()[0] / 2**30, 2) if cuda else None,
    }


def identity(folder):
    hashes = {}
    for name in (*FILES, "chat_template.jinja", "merges.txt", "vocab.json"):
        if name not in FILES and not (folder / name).is_file():
            continue
        with (folder / name).open("rb") as stream:
            hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    hashes["system_prompt"] = digest(SYSTEM.encode())
    return hashes


def load(base, adapter=None, device="auto", *, train=False):
    require(
        base.is_dir() and all((base / name).is_file() for name in FILES),
        "Base model missing. Run the download command or choose a local Qwen directory.",
    )
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    info = device_info(device)
    device = info["device"]
    dtype = torch.float32
    if device == "cuda":
        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    if device == "mps" and not train:
        dtype = torch.float16
    if adapter:
        require(
            (adapter / "adapter_model.safetensors").is_file()
            and (adapter / "adapter_config.json").is_file(),
            "Select a VeriAgent adapter folder with safetensors weights.",
        )
        require(
            (adapter / "identity.json").is_file()
            and json.loads((adapter / "identity.json").read_text()) == identity(base),
            "Adapter and base model or prompt do not match.",
        )
    tokenizer = AutoTokenizer.from_pretrained(
        str(base), local_files_only=True, trust_remote_code=False
    )
    require(
        tokenizer.chat_template and tokenizer.eos_token_id is not None,
        "A chat template and EOS token are required.",
    )
    model = AutoModelForCausalLM.from_pretrained(
        str(base),
        local_files_only=True,
        trust_remote_code=False,
        use_safetensors=True,
        dtype=dtype,
    ).to(device)
    if adapter:
        from peft import PeftModel

        model = PeftModel.from_pretrained(
            model, str(adapter), is_trainable=train, local_files_only=True
        )
    return tokenizer, model


def prefix(tokenizer, text):
    return tokenizer.apply_chat_template(
        messages(text), tokenize=True, add_generation_prompt=True
    )


def generate(bundle, text, max_new_tokens=256):
    import torch

    tokenizer, model = bundle
    ids = prefix(tokenizer, text)
    require(
        len(ids) + max_new_tokens <= min(2048, model.config.max_position_embeddings),
        "Shorten the request. The complete draft must fit the context window.",
    )
    model.eval()
    data = torch.tensor([ids], device=model.device)
    with torch.inference_mode():
        tokens = model.generate(
            input_ids=data,
            attention_mask=torch.ones_like(data),
            max_new_tokens=max_new_tokens,
            do_sample=False,
            pad_token_id=tokenizer.eos_token_id,
            eos_token_id=tokenizer.eos_token_id,
        )
    answer = tokens[0, len(ids) :].tolist()
    require(
        answer and answer[-1] == tokenizer.eos_token_id,
        "Draft incomplete. Use a shorter request or manual checks.",
    )
    reply = tokenizer.decode(answer[:-1], skip_special_tokens=False)
    return parse_answer(reply.encode())


def draft(text, base=BASE, adapter=None, device="auto"):
    messages(text)
    try:
        return review_draft(text, generate(load(base, adapter, device), text))
    except Invalid:
        raise
    except (ImportError, OSError, RuntimeError, ValueError, MemoryError) as exc:
        raise Invalid(
            "Local AI unavailable. Check installation, model paths and memory, or use Instructions."
        ) from exc
