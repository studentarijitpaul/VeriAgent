# VeriAgent · Qwen2.5 0.5B LoRA adapter

An experimental local assistant for turning a request into editable VeriAgent instructions or a clarification question. Only approved rules can determine a verification verdict. Review all drafts for missing conditions, invented values and changes to wording.

## Try the trained model

Run from the repository root with Python 3.12 and uv. These PowerShell commands install the CPU environment and fetch the exact public base revision. Skip the download if you already have that exact base in the selected directory.

```powershell
uv sync --locked --group dev
uv pip install --torch-backend cpu torch==2.10.0
uv pip install -r training/requirements.txt
uv run --no-sync python -m veriagent.ai download --model Qwen/Qwen2.5-0.5B-Instruct --revision 7ae557604adf67be50417f59c2c2f167def9a775 --base models/qwen-v1
$env:VERIAGENT_BASE = "models/qwen-v1"
$env:VERIAGENT_ADAPTER = "adapters/qwen2.5-0.5b-v1"
$env:HF_HUB_OFFLINE = "1"
uv run --no-sync streamlit run app.py --server.address 127.0.0.1
```

Choose **My task → Local AI**. Enter a requirement and select **Draft checks**. If the draft is invalid, use **Instructions** to enter the rules yourself. For Linux, use the same setup commands and replace the PowerShell environment settings with shell exports.

## Results

| Requests | Base valid | Adapter valid | Base exact | Adapter exact |
| --- | ---: | ---: | ---: | ---: |
| Validation | 0/8 | 6/8 | 0/8 | 3/8 |
| Fresh probes | 0/8 | 5/8 | 0/8 | 2/8 |
| Combined | 0/16 | 11/16 | 0/16 | 5/16 |

**Known failure.** Asked to check that the JSON field `archived` equals false, the adapter proposed a 20–100 word limit. The rule passed syntax validation but failed to reflect the request. Always compare proposed checks to the original goal. The adapter also asked for a SHA-256 hash when given an ambiguous request to validate numbers.

All five exact matches were instruction drafts. On the four ambiguous requests the adapter asked three questions. None exactly matched the reference wording. Both models used the same greedy generation settings with a 256-token limit. The base comparison used the unadapted instruct model.

The eight validation requests also guided checkpoint selection. Eight fresh [synthetic probes](probes.jsonl) were kept out of training and selection. Both sets are small. Do not infer general accuracy or production readiness from these checks.

A valid draft parses as a supported set of checks or a clarification question. An exact match requires an identical compiled contract or the exact reference question. A sensible paraphrase can miss that metric. A valid draft can still be wrong. See [each expected and observed answer](evaluation.json), including rejected drafts and clarification counts.

## Training record

LoRA fine-tuning used [28 synthetic examples](../../training/train.jsonl) with batch size 1, rank 8, alpha 16, dropout 0.05 and AdamW at 0.0002. The base stayed frozen. Only query and value projection adapters were trained. The training seed was 42. The checkpoint with the lowest mean per-example loss on the [validation set](../../training/validation.jsonl) was selected.

| Epoch | Updates | Training loss | Validation loss |
| --- | ---: | ---: | ---: |
| 1 | 28 | 1.4593 | 1.0771 |
| 2 | 56 | 0.8950 | 0.8514 |
| 3 | 84 | 0.6384 | 0.7750 |

Epoch 3 was selected after 84 updates. The adapter contains 540,672 trainable parameters across 24 layers. Training and evaluation ran on Linux x86_64 with six CPU threads. Checkpoint selection and pretraining identity are recorded for reproducibility.

See [run metadata](run.json), [selected checkpoint metrics](metrics.json) and [base file hashes](identity.json). The adapter SHA-256 is `e63f7ce76236cfed1aa421e2a9912f4a6570cbf4c4bb4e214adcb018cb96727f`.

### Reproduce the comparison

With the environment above, run these commands to evaluate the original and adapted model on the fresh probes. Omit the validation option and path to use the original eight validation examples instead.

```sh
uv run --no-sync python -m veriagent.ai evaluate --device cpu --base models/qwen-v1 --validation adapters/qwen2.5-0.5b-v1/probes.jsonl
uv run --no-sync python -m veriagent.ai evaluate --device cpu --base models/qwen-v1 --adapter adapters/qwen2.5-0.5b-v1 --validation adapters/qwen2.5-0.5b-v1/probes.jsonl
```

To retrain, use the [training guide](../../training/README.md) and the same pinned revision. The training command for this run used the default base directory `models/base`. If you used the setup above, add `--base models/qwen-v1`.

```sh
uv run --no-sync python -m veriagent.ai train --device cpu --epochs 3 --out runs/qwen-v1
```

The [Qwen team’s original model](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/tree/7ae557604adf67be50417f59c2c2f167def9a775) is distributed under [Apache 2.0](LICENSE). This folder contains the VeriAgent fine-tuning changes as an adapter. The original base model is downloaded separately.
