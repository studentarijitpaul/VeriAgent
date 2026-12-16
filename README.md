# VeriAgent

Check the outputs of an AI agent, script or human against requirements you approve. Combine text, tables, structured data, predictions, numbers and files in one task. Run locally with Python 3.12. No model credentials or external verification service are required.

**Try it in a minute.** The default demo checks release notes and a saved API response. The response returns HTTP 200, but the readiness flag is false. Inspect the inputs, approve the checks and select **Verify outputs**. Switch to **Complete** for a passing example or **Interrupted** for missing evidence.

## Optional local AI

[Try the Qwen2.5-1.5B adapter](adapters/qwen2.5-1.5b-v2/README.md) trained on [240 multi-domain requests](training/v2/README.md). On the same 24 held-out requests, this adapter produced 22 valid drafts and 13 exact matches. The earlier 0.5B adapter produced 15 valid drafts and 4 exact matches. Check values and missing conditions before approval. Even valid drafts can misrepresent the request.

[Use the trained Qwen2.5-0.5B adapter](adapters/qwen2.5-0.5b-v1/README.md) to try local drafting without training a model. Download the matching base weights once. The adapter is experimental and its proposed checks require review.

[Train and use a Hugging Face LoRA adapter](training/README.md) on your computer, in [Colab](training/VeriAgent_Colab.ipynb) or with the [manual GitHub Actions workflow](.github/workflows/train.yml). Under **My task → Local AI**, the model proposes editable checks or asks a clarification question. You approve the requirements and the existing verifier decides the result. The base app works without these dependencies.

## Run the app

From the repository root with [uv](https://docs.astral.sh/uv/) installed, run

```sh
uv sync --locked --group dev
uv run --locked streamlit run app.py --server.address 127.0.0.1
```

Open [localhost](http://127.0.0.1:8501). After installation, add `--offline` after `uv run` to keep uv offline. The core CLI and verification library use only the standard library. For an environment with the optional model installed, launch with `uv run --no-sync` as described in the training guide.

1. Choose **My task**. Enter supported instructions or paste a JSON contract.
2. Review the contract, including the expected values, and approve it. Changing rules invalidates approval. Download the contract for repeat runs.
3. Attach one output per step. Set the reported execution status. Leave unavailable files empty.
4. Select **Verify outputs**. Inspect expected and observed values, digests and missing steps. Save the JSON report if needed.
5. To resume later, opt in to a checkpoint, keep the contract and checkpoint private, then reopen the same contract and choose **Resume saved evidence**. Add missing outputs or replace old ones. All checks run again.

## Define success

Enter one instruction per line. The compiler groups rules of each type into one step. It rejects unknown lines, duplicate keys and common contradictions. An unclear request such as “build the best model” needs a measurable target or a human reviewer. The compiler uses a limited instruction language. It cannot infer unstated intent or establish that a reference is correct.

| Instruction example | What it measures |
| --- | --- |
| `Include "Next steps"` | Case-sensitive substring in UTF-8 text |
| `Exclude "TODO"` | Absence of a literal phrase |
| `Use 20 to 100 words` | Whitespace-separated word count |
| `Expect /items/0/id = "007"` | Exact JSON scalar and type, including nested arrays |
| `Table {"columns":["sku","qty"],"rows":2,"required":["qty"]}` | CSV header order, row width and count, nonblank required cells |
| `Target 3.14 +/- 0.01` | Absolute error against one supplied number |
| `Accuracy >= 0.75 against ["A","B","A","B"]` | Accuracy recomputed from an ordered JSON array of predicted labels |
| `SHA256` followed by a space and 64 lowercase hex characters | Raw file bytes against a trusted digest |
| `Review "Are these citations relevant?"` | Records a question for a person. It cannot pass automatically. |

Use **Contract JSON** for custom IDs and multiple outputs of the same type. The goal describes the task. Only the rules determine the verdict.

```json
{
  "schema": "veriagent/v1",
  "goal": "Check a release response and its latency",
  "steps": [
    {"id": "response", "kind": "json", "rules": {"equals": {"/ready": true}}},
    {"id": "latency", "kind": "number", "rules": {"target": 100, "tolerance": 5}}
  ]
}
```

[Contract validation](veriagent/contracts.py) checks the shape and [the plugin registry](veriagent/plugins/checks.py) defines the available checks. To add a domain, implement a trusted local validator and evaluator returning [Check objects](veriagent/plugins/base.py), register the plugin and add passing, failing and malformed test cases. The JSON contract route can then use it without changing the workflow.

## CLI walkthrough

Review the bundled synthetic task first. An approval request exits with code 2 and prints the compiled contract and its digest.

```sh
python -m veriagent examples/release.txt --prompt
```

After reviewing, substitute the printed digest for `APPROVED_SHA256` in both commands. The first records an interruption. The second restores the release notes and supplies the response. Use a fresh checkpoint filename each time.

```sh
python -m veriagent examples/release.txt --prompt --approve APPROVED_SHA256 --state INTERRUPTED --input text=examples/notes.txt --save veriagent-checkpoint.json
python -m veriagent examples/release.txt --prompt --approve APPROVED_SHA256 --state COMPLETED --resume veriagent-checkpoint.json --input json=examples/response.json
```

Omit `--prompt` for JSON contracts. Repeat `--input step_id=path` for multiple outputs. The CLI prints JSON to standard output. Exit codes are 0 for PASS, 1 for FAIL, 2 for pending decisions or input problems, and 3 for errors.

## Monitor a Python job

[TrackedRun](veriagent/tracking.py) observes outputs explicitly recorded by a cooperating caller. Pass in the digest that the operator reviewed. Use a trusted save callback to persist checkpoint bytes after each recorded output. This example keeps them in memory.

```python
from pathlib import Path
from veriagent.contracts import compile_prompt
from veriagent.tracking import TrackedRun


def check_release(approved_digest, save_checkpoint, previous=None):
    plan = compile_prompt(Path("examples/release.txt").read_text(encoding="utf-8"))
    run = TrackedRun(plan, approved=approved_digest, save=save_checkpoint, resume=previous)
    with run:
        if "text" in run.report()["missing_steps"]:
            run.record("text", Path("examples/notes.txt").read_bytes())
        run.record("json", Path("examples/response.json").read_bytes())
    return run.report()
```

For an in-memory callback, pass `saved.append` with `saved = []`. To survive process loss, use protected durable storage instead. A producer exception propagates to the caller and marks the attempt interrupted. Supply saved bytes to a new attempt to resume verification. The caller controls retries and any external side effects. External agents are never automatically restarted.

## How to read a result

The [workflow](veriagent/workflow.py) records execution state separately from the verification verdict. The UI and CLI rely on the caller's reported state. They cannot prove that an external process actually ran.

| Outcome | Meaning |
| --- | --- |
| NEEDS_CLARIFICATION or INVALID_REQUEST | Revise the requirements or inputs before running |
| ERROR | A check could not finish safely |
| FAIL | At least one requirement was violated, even if other evidence is missing |
| PARTIAL | Some evidence is present, some is missing, and no failure was established |
| INCONCLUSIVE | All evidence is missing or completion is unconfirmed |
| HUMAN_REVIEW | Automated requirements cleared and a person still needs to judge a question |
| PASS | Execution was marked complete and all required checks passed |

A saved response cannot prove a live API works. Prediction accuracy cannot establish training quality or exclude leakage. A CSV shape check cannot prove that all values came from the right source. The system never executes uploaded code or automatically judges subjective claims.

## Limits and privacy

Contracts allow 1–16 steps, up to 1 MiB of contract JSON, 5 MiB per output and 12 MiB total evidence. Checkpoints are limited to 17 MiB. Text and JSON expect UTF-8. JSON rejects duplicate keys, nonfinite numbers and decimals that lose precision when converted to float and back. Use string IDs to preserve leading zeros.

Keep Streamlit bound to loopback and use trusted local inputs. Downloads may include confidential data. **Checkpoints include complete, unencrypted evidence.** A hash detects accidental changes but cannot authenticate a source or protect against someone replacing both content and hash. Restored evidence is rechecked. There is no automatic cloud upload, shared task cache or execution of user-provided scripts.

## Tests and original college lab

```sh
uv run --locked pytest -q -rs
uv run --locked ruff check .
uv run --locked ruff format --check .
```

See the [verification record](VERIFICATION.md). The general workspace runs independently of the original **College CSV** workspace in the sidebar. That separate exercise still needs the participant's [verify function](verifier.py) and one original test. Its unchanged [benchmark](lab.py) exits 1 until all eight cases match. Run `python lab.py` and `python measure.py` for that exercise only.

The original starter credits ChatGPT for its scaffold, synthetic data, baseline and benchmark. OpenAI Codex prepared the surrounding application, generic checks, tracking integration, optional AI tools, synthetic training examples, tests and documentation. Disclose the actual human and AI contributions before any submission.
