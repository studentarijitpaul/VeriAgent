# VeriAgent · Qwen2.5 1.5B LoRA adapter

Use this experimental adapter to draft editable checks or ask a clarification question from an English request. Compare the proposed rules with your intent before approval. VeriAgent runs the approved checks separately. The model has no authority to pass a task.

## Run on Windows

From the repository root with Python 3.12 and uv installed, run these PowerShell commands. The one-time public base model download is about 3.1 GB. If this revision is already installed, skip the download command. Start a new shell or clear `HF_HUB_OFFLINE` before downloading.

```powershell
uv sync --locked --group dev
uv pip install --torch-backend cpu torch==2.10.0
uv pip install -r training/requirements.txt
uv run --no-sync python -m veriagent.ai download --model Qwen/Qwen2.5-1.5B-Instruct --revision 989aa7980e4cf806f80c7fef2b1adb7bc71aa306 --base models/large
$env:VERIAGENT_BASE = "models/large"
$env:VERIAGENT_ADAPTER = "adapters/qwen2.5-1.5b-v2"
$env:HF_HUB_OFFLINE = "1"
uv run --no-sync streamlit run app.py --server.address 127.0.0.1
```

Choose **My task → Local AI** and select **Draft checks** after entering your request. Check the field names, values, types, thresholds and missing requirements. Use **Instructions** for manual changes. The [CPU training guide](../../training/v2/README.md) includes shell commands for Linux.

## Held-out comparison

All models received the same [24 synthetic English requests](../../training/v2/test.jsonl) and system prompt. Each run used greedy decoding on CPU with batches of six and a limit of 160 new tokens. The models were scored against the same references.

| Model | Valid drafts | Exact matches | Correct instruction sets | Asked on unclear prompts |
| --- | ---: | ---: | ---: | ---: |
| 0.5B v1 | 15/24 | 4/24 | 4/21 | 2/3 |
| 1.5B original | 1/24 | 0/24 | 0/21 | 0/3 |
| 1.5B v2 | 22/24 | 13/24 | 13/21 | 3/3 |

A valid response is a compilable instruction set or a nonempty question accepted by the parser. An exact match requires an identical compiled contract or identical reference question text. Question wording may differ while serving the same purpose. The last column counts any question on the three unclear prompts, regardless of quality. See [per-request predictions and errors](evaluation.json).

**Where the trained model failed.** A temperature request specified a target of `-6.5` with tolerance `0.4`. The draft used `-6.9` with the same tolerance. Another draft dropped two of four classifier labels. Both drafts parsed successfully. The model asked a question for each ambiguous prompt, but one invented class labels from the words “recommendation engine”. Review every proposed rule and question before relying on it.

The trained versions differ in base model, training data and training settings. Comparing the original and adapted 1.5B model isolates the adapter under this protocol. These small, partly templated samples do not establish accuracy on real-world tasks.

## Training and selection

The [training data](../../training/v2/train.jsonl) contains 240 synthetic requests, including 36 that need clarification. LoRA adjusted 622,592 parameters in the last 16 layers of the frozen instruct model. LoRA used rank 8, alpha 16 and dropout 0.05. The first pass used AdamW at 0.0003. After the initial process ended with exit 137 during the second pass, the incomplete pass was discarded. Training restarted from the first checkpoint with a fresh AdamW optimizer at 0.0001 and activation checkpointing to reduce memory use. The table counts only completed passes. The run used seed 42, batch size 4, float32 and six CPU threads.

| Epoch | Updates | Mean training loss | Mean validation loss |
| --- | ---: | ---: | ---: |
| 1 | 60 | 0.5543 | 0.2915 |
| 2 | 120 | 0.2452 | 0.2730 |

Epoch 2 had the lowest mean loss on the [24 validation examples](../../training/v2/validation.jsonl). Test results played no role in selection. See the [training record](run.json), [checkpoint metrics](metrics.json) and [base and prompt hashes](identity.json).

The SHA-256 digest of `adapter_model.safetensors` is `f6a58cd12eef03a8c742d8c7063ef85d75d2ca04b5b7488a8dffa2b744b492b4`.

## Reproduce the measurements

With the environment above, run the following commands once per output path. Use the [0.5B setup](../qwen2.5-0.5b-v1/README.md) to obtain the smaller base before the last command.

```sh
uv run --no-sync python -m training.benchmark --base models/large --adapter adapters/qwen2.5-1.5b-v2 --out adapted-1.5b.json
uv run --no-sync python -m training.benchmark --base models/large --out original-1.5b.json
uv run --no-sync python -m training.benchmark --base models/qwen-v1 --adapter adapters/qwen2.5-0.5b-v1 --out adapted-0.5b.json
```

This directory contains VeriAgent adapter weights for the [original Qwen2.5-1.5B-Instruct revision](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct/tree/989aa7980e4cf806f80c7fef2b1adb7bc71aa306). The Qwen team distributes the base under [Apache 2.0](LICENSE). Download the base separately.
