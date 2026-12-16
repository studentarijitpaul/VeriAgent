# Verification record · 16 December 2026

The multi-purpose app and the CSV comparison run locally. All examples use synthetic data. OpenAI Codex implemented the CSV verifier and the additional scenarios. This record documents software behavior and makes no claim of independently written participant code.

## Reproduce the checks

Use Python 3.12 at the repository root. The following commands use the core environment without requiring model weights.

```sh
uv sync --locked --inexact --group dev
uv run --no-sync python lab.py
uv run --no-sync python measure.py
uv run --no-sync pytest -q -rs
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
```

On Linux x86_64 with CPython 3.12.16 the core suite passed 175 tests with zero skips. The previous build had 16 pending integration tests. Those tests now run against the real verifier. Any future incomplete implementation fails the integration suite. Unit tests still simulate specific failures to exercise error handling.

## CSV benchmark

The original `lab.py`, `expected.json`, `source.csv` and eight case files are byte-identical to the starter archive. Both the CLI benchmark and the service matched all eight expected issue lists. Zero of six faulty exports passed and zero of two good exports failed. The output-only baseline accepted four faulty exports.

| Sample | Output-only check | Reference-based result | Verified issues |
| --- | --- | --- | --- |
| clean | PASS | PASS | None |
| reordered | PASS | PASS | None |
| merged_by_name | PASS | FAIL | Missing 003 |
| silent_fee_change | PASS | FAIL | Changed 003 |
| invented_row | PASS | FAIL | Extra 005 |
| same_count_swap | PASS | FAIL | Extra 005 and missing 003 |
| duplicate_left | FAIL | FAIL | Duplicate 001 |
| blank_fee | FAIL | FAIL | Changed 002 |

Further tests combine quoted newlines, repeated changes, leading zeros, conflicting originals, reordered records and truncated evidence. The verifier indexes the original, inspects every candidate row, then sorts the distinct issues. The upload path rejects invalid references before comparison. A pass says nothing about the truth of a fee outside the supplied reference.

### Local timing sample

Five repetitions per stage on identical synthetic inputs, reported as medians in milliseconds. `measure.py` times parsing both files, verifying copies and serializing the completed passing report separately. Disk access and UI rendering are excluded.

| Rows per file | Parse both | Verify with copies | Serialize |
| ---: | ---: | ---: | ---: |
| 1,000 | 3.322 | 1.004 | 0.058 |
| 10,000 | 47.467 | 10.722 | 0.033 |
| 50,000 | 346.504 | 77.802 | 0.027 |

## Browser checks

A local Chromium 143 session exercised the Streamlit app. The release demo failed on a false readiness flag, returned PARTIAL on missing evidence and passed on the complete example. A separate custom task used the bundled notes and an interrupted execution status. The browser downloaded a checkpoint, reloaded the page, restored the checkpoint and added the response. Both steps passed after the new approval and completed status. Both downloaded report hashes matched the actual inputs.

The CSV demo identified the swapped ID, detected the fee change and accepted a reordered export. The downloaded swap report contained the expected pairs and both hashes matched independently. Uploading the original and reordered CSVs passed. Replacing the export cleared the stale report and the blank fee failed. Reset cleared the download. A 390-pixel viewport check found no horizontal document overflow on the reset page.

A fresh Git archive was installed with the locked dependencies. All 175 tests passed again. Ruff lint and formatting passed on the project. The CLI required an approved digest, reported PARTIAL after recording only the text, then returned PASS on a resumed run with the JSON response.

## AI checks and limits

In the browser the real Qwen 1.5B adapter produced `Expect /archived = false` for an English request. After approval, pasting `{"archived":true}` produced FAIL. The browser recordings use synthetic inputs with idle time trimmed.


The [1.5B adapter record](adapters/qwen2.5-1.5b-v2/README.md) describes the two completed training passes, recovery and 24-request comparison. The raw 1.5B adapter produced 22 parseable responses and 13 exact matches. Both committed weight files matched their recorded SHA-256 digests.

Replaying those same saved predictions through the additional draft review flagged three incorrect drafts for clarification, covering a changed temperature, dropped labels and a bracketed JSON path. It left all 13 exact matches intact. These examples informed the review logic and are regression tests, not a fresh evaluation. Drafts can still omit conditions or misread values. Approval is mandatory.

The CLI and UI rely on the reported execution state. Checkpoints contain unencrypted evidence and cannot restart an external job. A browser rehearsal is not a security audit. Windows launch, GPU training, hosted deployment, Colab and GitHub Actions have not been executed in this verification run.
