# Fine-tune the VeriAgent contract assistant

The model translates a request into the existing instruction language or asks for clarification. It has no authority to approve checks, execute uploaded files or set a verification verdict. The original manual and JSON paths still work with no ML packages.

| Where | Start here | What you get |
| --- | --- | --- |
| Windows or Linux | [Local setup](#local-setup) | Train on your hardware and use your files locally |
| Google Colab | [Training notebook](VeriAgent_Colab.ipynb) | Downloadable adapter ZIP. Choose a GPU runtime if available. |
| GitHub | [Manual training workflow](https://github.com/studentarijitpaul/VeriAgent/actions/workflows/train.yml) | Short CPU run on bundled synthetic data only |

No paid inference API or API key is required for this path. Local runs consume your computing resources. Colab capacity varies and Actions uses your account's runner allowance. No training starts on push.

## Local setup

Run from the repository root with Python 3.12 and uv. This example installs the CPU build tested on Linux. For an NVIDIA computer, substitute the compatible CUDA install command from [PyTorch](https://pytorch.org/get-started/locally/) for the torch line. Keep the existing torch build in Colab.

```sh
uv sync --locked --group dev
uv pip install --torch-backend cpu torch==2.10.0
uv pip install -r training/requirements.txt
uv run --no-sync python -m veriagent.ai doctor
uv run --no-sync python -m veriagent.ai check
uv run --no-sync python -m training.smoke
```

The ML packages are optional and installed on top of the app environment. Use `uv run --no-sync` for AI commands. An exact `uv sync` may remove those extra packages. Reinstall them if needed. The smoke test trains a tiny randomly initialized model offline and discards it. Its losses tell you nothing about the pretrained models.

### Download and train

The only command that fetches model files is **download**. Choose one base per directory. The smaller [Qwen2.5 0.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) is the default. The notebook defaults to [Qwen2.5 1.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct). Both are public Apache-2.0 models. Retain the printed model name and revision. Use a new directory after an incomplete download.

```sh
uv run --no-sync python -m veriagent.ai download
uv run --no-sync python -m veriagent.ai train --epochs 1 --out runs/first
uv run --no-sync python -m veriagent.ai evaluate
uv run --no-sync python -m veriagent.ai evaluate --adapter runs/first/epoch-1
```

For the larger model use `download --model Qwen/Qwen2.5-1.5B-Instruct --base models/large` instead. Pass `--base models/large` to train, evaluate and draft too. Once downloaded, the loader uses local files, safetensors and no custom Hub code. You can also set `HF_HUB_OFFLINE=1` after the download.

- **Hardware** · Auto selects CUDA, then Apple MPS, then CPU. Use `--device cpu` to override. Device detection does not guarantee enough memory. Start with 0.5B and `--max-steps 2` in a fresh output directory to check feasibility. If needed, try `--rank 4 --length 512`. Long examples are rejected rather than silently cut.
- **Training** · LoRA updates query and value projections with rank 8, learning rate 0.0002 and seed 42 by default. Each example gets one update. Loss is computed on the assistant response and end token only. The script prepares examples in memory, so start small.
- **Saving** · Each epoch writes adapter weights, config, metrics and identity hashes. A step cap can end an epoch early. Choose a new output folder for each run. After interruption, pass `--adapter runs/first/epoch-1 --out runs/second` to warm-start from a saved epoch. Optimizer and shuffle state restart. There is no mid-epoch resume.
- **Evaluation** · Compare valid and exact counts out of total before and after training. Exact uses the compiled checks or literal question text. An equivalent reworded question may score as a mismatch. Inspect drafts for invented thresholds and missing requirements. The eight validation examples are too small for a reliability claim.

## Use the model in VeriAgent

For Windows PowerShell, after local training use

```powershell
$env:VERIAGENT_BASE = "models/base"
$env:VERIAGENT_ADAPTER = "runs/first/epoch-1"
$env:HF_HUB_OFFLINE = "1"
uv run --no-sync streamlit run app.py --server.address 127.0.0.1
```

On Linux use

```sh
VERIAGENT_BASE=models/base VERIAGENT_ADAPTER=runs/first/epoch-1 HF_HUB_OFFLINE=1 uv run --no-sync streamlit run app.py --server.address 127.0.0.1
```

Open **My task → Local AI**. Enter a request such as “The memo must include Budget and contain 40 to 70 words.” Choose **Draft checks**. Review and edit the proposed conditions, approve the contract and attach the evidence. Only the request is sent to the on-device model. A failed generation leaves manual entry available. Omit VERIAGENT_ADAPTER to try the downloaded base alone. Restart the app after changing environment variables.

For command-line drafting, pipe a request into the model. Review the returned instructions before using them in the ordinary verifier.

```sh
echo The answer must equal 42 exactly. | uv run --no-sync python -m veriagent.ai draft --adapter runs/first/epoch-1
```

## Train with your own examples

The repository includes [28 synthetic training examples](train.jsonl) and [eight validation examples](validation.jsonl). They demonstrate the format. Create separate UTF-8 JSONL files in the ignored directory `training/private/`. Each line contains one request and one reviewed answer. Keep private data out of tracked files.

```jsonl
{"request":"The response must have status 204.","answer":{"instructions":"Expect /status = 204"}}
{"request":"The memo should mention Export and have 40 to 60 words.","answer":{"instructions":"Include \"Export\"\nUse 40 to 60 words"}}
{"request":"Check if my forecast is good.","answer":{"question":"Which target values, metric and threshold should I use?"}}
```

```sh
uv run --no-sync python -m veriagent.ai check --train training/private/train.jsonl --validation training/private/validation.jsonl
uv run --no-sync python -m veriagent.ai train --train training/private/train.jsonl --validation training/private/validation.jsonl --epochs 3 --out runs/custom
uv run --no-sync python -m veriagent.ai evaluate --validation training/private/validation.jsonl --adapter runs/custom/epoch-3
```

Use the [supported instructions](../README.md#define-success). The checker rejects malformed or overlapping requests and invalid targets. It cannot establish label quality or detect paraphrased duplicates. Reserve independent examples for final testing. Treat adapters as potentially sensitive. The tool does not upload them to the Hub.

## Google Colab

1. Download [the notebook](VeriAgent_Colab.ipynb) and the [repository ZIP](https://github.com/studentarijitpaul/VeriAgent/archive/refs/heads/main.zip) while signed in to GitHub.
2. In [Google Colab](https://colab.research.google.com/) choose **File → Upload notebook**. Select a GPU runtime if available. Run the cells and upload the trusted source ZIP when prompted. Colab receives your ZIP and any training data you upload. No access token needs to go into the notebook.
3. Choose the model and optional custom data. Download the adapter ZIP before disconnecting. Compare the model and adapter on held-out requests.

## GitHub Actions

From **Actions → Train VeriAgent adapter → Run workflow**, choose 2, 8 or 28 CPU updates. Begin with two. The manual job uses the smaller base, has a 60-minute timeout and only reads the repository. Download the resulting **veriagent-cpu-adapter** artifact within seven days. The two-step option is a pipeline check. It does not establish useful accuracy.

### Use a downloaded adapter

Extract either ZIP to `runs/imported` so that `adapter_config.json`, `adapter_model.safetensors`, `identity.json` and `metrics.json` are directly inside. Use only your own trusted adapter files. Read the model name and revision from metrics.json. If the matching base is absent, download it with the exact values substituted below, before enabling offline mode.

```sh
uv run --no-sync python -m veriagent.ai download --model MODEL_NAME --revision REVISION --base models/imported
```

Set VERIAGENT_BASE to that matching base folder and VERIAGENT_ADAPTER to `runs/imported`. The loader checks hashes of the base, tokenizer and system prompt. A mismatch requires the matching code and base files. Do not edit the identity file to bypass this check.
