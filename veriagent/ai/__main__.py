"""Train, evaluate or use VeriAgent's optional local contract assistant."""

import argparse
import json
import sys
from pathlib import Path

from ..plugins import Invalid
from .data import inspect
from .model import BASE, MODELS, device_info, download, draft
from .trainer import evaluate, train


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    sub = root.add_subparsers(dest="action", required=True)
    fetch = sub.add_parser(
        "download", help="Explicitly download public Qwen files from Hugging Face"
    )
    fetch.add_argument("--model", choices=MODELS, default=MODELS[0])
    fetch.add_argument("--base", type=Path, default=BASE)
    fetch.add_argument("--revision", default="main")
    doctor = sub.add_parser("doctor", help="Show PyTorch device and available memory")
    check = sub.add_parser("check", help="Validate examples and detect overlap before training")
    fit = sub.add_parser("train", help="Train LoRA weights on a local base model")
    test = sub.add_parser("evaluate", help="Measure generated drafts on held-out examples")
    ask = sub.add_parser("draft", help="Read one request from stdin and return a proposal")
    for cmd in (doctor, fit, test, ask):
        cmd.add_argument("--device", choices=["auto", "cpu", "cuda", "mps"], default="auto")
    for cmd in (fit, test, ask):
        cmd.add_argument("--base", type=Path, default=BASE)
        cmd.add_argument(
            "--adapter",
            type=Path,
            help="Existing VeriAgent adapter for inference or a warm start",
        )
    for cmd in (check, fit):
        cmd.add_argument("--train", type=Path, default=Path("training/train.jsonl"))
    for cmd in (check, fit, test):
        cmd.add_argument("--validation", type=Path, default=Path("training/validation.jsonl"))
    fit.add_argument("--out", type=Path, default=Path("runs/first"))
    fit.add_argument("--epochs", type=int, default=1)
    fit.add_argument(
        "--max-steps", type=int, default=0, help="Cap updates across epochs. Zero runs all."
    )
    fit.add_argument("--lr", type=float, default=0.0002)
    fit.add_argument("--rank", type=int, default=8)
    fit.add_argument("--length", type=int, default=768)
    fit.add_argument("--seed", type=int, default=42)
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        match args.action:
            case "check":
                result = inspect(args.train, args.validation)
            case "doctor":
                result = device_info(args.device)
            case "download":
                result = download(args.model, args.base, args.revision)
            case "train":
                result = train(args)
            case "evaluate":
                result = evaluate(args)
            case "draft":
                result = draft(sys.stdin.read(2049), args.base, args.adapter, args.device)
    except Invalid as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except ImportError:
        print(
            "Install PyTorch and training/requirements.txt in this environment.",
            file=sys.stderr,
        )
        return 2
    except (OSError, RuntimeError, MemoryError, ValueError) as exc:
        print(
            f"{type(exc).__name__} · Check paths, available memory and model files.",
            file=sys.stderr,
        )
        return 3
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
