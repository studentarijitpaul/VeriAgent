# Multi-domain drafting data

VeriAgent translates a natural-language request into editable checks or a clarification question. Each UTF-8 JSONL record has a `request` and an `answer`. The answer contains exactly one of `instructions` and `question`. Instructions must compile with the existing VeriAgent contract compiler.

| Split | Requests | Requests for checks | Multiple rules | Clarifications |
| --- | ---: | ---: | ---: | ---: |
| [Training](train.jsonl) | 240 | 204 | 45 | 36 |
| [Validation](validation.jsonl) | 24 | 20 | 4 | 4 |
| [Test](test.jsonl) | 24 | 21 | 4 | 3 |

The training split preserves the 28 original training examples and adds 212 synthetic examples. These include text requirements, JSON types and paths, ordered CSV columns and missing values, numeric tolerances, classification accuracy, file digests and human review. Scenarios include logistics, software releases, research, publishing, education and retail. Some requests omit key information or contain contradictory instructions.

Every split covers all nine instruction forms. The tests check normalized request uniqueness across splits and the original evaluation sets. The templates share vocabulary and structure. Distinct requests do not guarantee independent subject matter. This small English dataset has no external human annotation or production accuracy guarantee.

## Reproduce the CPU run

Use Python 3.12 at the repository root. The base download requires network access. Skip it if the same pinned revision is already in `models/large`. For PowerShell, use `$env:OMP_NUM_THREADS = "6"` and the same form for each environment variable in the export line.

```sh
uv sync --locked --group dev
uv pip install --torch-backend cpu torch==2.10.0
uv pip install -r training/requirements.txt
uv run --no-sync python -m pytest -q tests/test_training_v2.py
uv run --no-sync python -m training.check_packing
uv run --no-sync python -m veriagent.ai download --model Qwen/Qwen2.5-1.5B-Instruct --revision 989aa7980e4cf806f80c7fef2b1adb7bc71aa306 --base models/large
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=6 MKL_NUM_THREADS=6
uv run --no-sync python -m training.fit_v2 --base models/large --epochs 1 --batch 4 --layers 16 --out runs/expanded
export MALLOC_ARENA_MAX=2 MALLOC_TRIM_THRESHOLD_=131072
uv run --no-sync python -m training.fit_v2 --base models/large --epochs 1 --batch 4 --layers 16 --warm-start runs/expanded/epoch-1 --out runs/continued
```

Choose a new output directory for each run. The second command loads the first adapter, creates a fresh AdamW optimizer at 0.0001 (first pass 0.0003) and uses activation checkpointing to reduce peak memory. It repeats the shuffle sequence up to the previous epoch and continues the update count. The Linux memory allocator settings are optional. Keep the same input files across runs. The trainer checks split sizes, settings and base identity. It does not restore optimizer state or recover partial epochs.

The CPU trainer keeps the Qwen base frozen and learns rank-8 query and value projection adapters on the final 16 layers. Batches share the common prompt. A causal attention mask isolates each request and its answer. The loss averages response-token losses per example and then averages examples. The packing check uses a tiny Qwen model to compare losses and gradients with independent sequences and to check for cross-example interference.

Training saves one adapter per complete epoch. Select the lowest validation loss, breaking ties in favor of the earlier epoch. The trainer never loads the test split. Use the selected epoch directory as the adapter path when benchmarking. The general [training guide](../README.md) describes the separate starter workflow, including Colab and GitHub Actions.

## Evaluate a saved adapter

For example, if epoch 2 has the lowest validation loss, run

```sh
uv run --no-sync python -m training.benchmark --base models/large --adapter runs/continued/epoch-2 --batch-size 6 --out runs/my-test.json
```

Omit `--adapter` to evaluate the baseline. Use a fresh output filename for each run. The benchmark uses greedy decoding with up to 160 new tokens. A valid draft parses as a question or compilable instructions. Exactness compares the compiled contracts, including rule order and values, or the literal text of a reference question. A paraphrased question may serve the user well and still miss this metric. Inspect the saved rows to judge the substance. Once you use test errors to change a model or dataset, reserve new requests for your next evaluation.
