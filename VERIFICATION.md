# Verification record · 15 December 2026

## Optional local AI

On Linux x86_64 with CPython 3.12.16, the core environment passed 131 tests, including 15 new checks for data validation, model output handling, response masking and UI approval. The 16 original college tests remain skipped. Ruff lint and formatting passed.

A separate CPU environment loaded PyTorch 2.10.0+cpu, Transformers 4.57.6, PEFT 0.18.1 and Accelerate 1.16.0. The offline smoke test updated LoRA weights on a tiny, randomly initialized Qwen2 model, checked unchanged base bytes, reloaded the adapter, performed a warm start and handled an invalid generation. Both synthetic splits validated.

The Colab notebook passed nbformat validation. A local simulation used a trusted source ZIP, substituted local file transfer for Colab, used installed packages and replaced the model download with the miniature model. The simulation trained for 28 updates and verified exported ZIP contents. The GitHub workflow passed YAML parsing and shell syntax checks. Neither cloud environment was run. Full pretrained downloads, GPU and Windows behavior, real draft quality and model accuracy remain unverified. No pretrained adapter is included.

## Multi-purpose workspace · v0.2.0

A fresh Git archive on Linux x86_64 with CPython 3.12.16 installed 41 packages using the lock. Package versions are unchanged from the original run. After setup, uv ran offline.

| Check | Actual result |
| --- | --- |
| `uv sync --locked --group dev` | Exit 0 in a fresh virtual environment using cached packages |
| `uv run --locked pytest -q -rs` | Exit 0 · 116 passed and 16 blocked college tests skipped out of 132 |
| New checks | 49/49 passed across workflow, CLI, monitoring and Streamlit interaction tests |
| `uv run --locked ruff check .` | Exit 0 |
| `uv run --locked ruff format --check .` | Exit 0 · 25 files checked |
| Streamlit loopback health request | HTTP success with body ok |
| CLI review of the release example | AWAITING_APPROVAL, exit 2 |
| First output only, activity interrupted | PARTIAL, exit 2. Saved a checkpoint. |
| Resume with the second output | PASS, exit 0 |
| Original `python lab.py` | Exit 1 · 8/8 pending, 0/8 exact |

Automated UI tests cover all six synthetic examples, custom contracts, checkpoint uploads, changed requirements, stale reports, page isolation and literal text. Tracking tests simulate a timeout, a save failure and a crash after all outputs arrive. They do not exercise an external agent provider. New inputs are synthetic. Browser-level download testing, a live third-party integration, Windows and production privacy and load reviews remain unverified.

---

## Original college lab · historical v0.1.0 results

The following measurements cover the legacy college exercise only. They do not measure the general workspace.

**BLOCKED** — the starter raises `NotImplementedError` on every comparable input. The next step is to implement `verify` in [verifier.py](verifier.py) and add one independently authored, previously unseen scenario. No participant code was replaced.

## Repeatable checks

Tested on Linux x86_64 with CPython 3.12.16 and uv 0.13.15. The lock resolved Streamlit 1.68.0, pytest 9.2.0, Hypothesis 6.174.1 and Ruff 0.17.7. The initial install and a second installation from a clean Git archive both succeeded. The latter reused the package cache. The second run used uv offline mode after installation.

| Command | Exit | Observed |
| --- | --- | --- |
| `python lab.py` before any edits | 1 | 0/8 exact, 8 pending |
| `uv sync --locked --group dev` | 0 | 41 installed packages |
| `uv run --locked python lab.py` | 1 | 0/8 exact, 8 pending |
| `uv run --locked pytest -q -rs` | 0 | 67 passed, 16 skipped out of 83 |
| `uv run --locked ruff check .` | 0 | Passed |
| `uv run --locked ruff format --check .` | 0 | 11 files formatted. The two original Python files retain starter formatting. |
| `uv run --locked python measure.py` | 0 | Diagnostic runs completed with pending comparisons |
| `uv run --locked streamlit run app.py --server.address 127.0.0.1` | Started | Local health request returned ok, curl exit 0. Server stopped after the check. |

The 67 passing tests cover 31 parser, 31 adapter/report and five Streamlit AppTest checks. Test-only responses isolate UI behavior after PASS, changed and missing IDs, limits and failures. The real sample test checks download-button bytes against the service for all eight pending cases. The 16 blocked tests cover eight starter cases, seven additional comparisons and one generated permutation/mutation check with seed 15122026. No human test is included in those counts.

All twelve original files other than the updated README matched the starter archive byte for byte after testing, including the oracle, eight cases and verifier. The archive's SHA-256 was `fb7aa314b8d49e2712aa86904a7173660bcc21855a11ca3cb0221b4486398a32`.

## Eight synthetic samples

Each observed service result below is **INCONCLUSIVE** with reason **verifier_pending**. Actual issue lists and evidence are unavailable for all eight. Times cover one service call each, excluding disk I/O.

| Sample | Expected verdict and pairs | Output-only baseline | Actual | ms |
| --- | --- | --- | --- | ---: |
| clean | PASS, empty | PASS | Pending | 0.250 |
| reordered | PASS, empty | PASS | Pending | 0.039 |
| merged_by_name | FAIL, missing 003 | PASS | Pending | 0.034 |
| silent_fee_change | FAIL, changed 003 | PASS | Pending | 0.108 |
| invented_row | FAIL, extra 005 | PASS | Pending | 0.031 |
| same_count_swap | FAIL, extra 005 and missing 003 | PASS | Pending | 0.030 |
| duplicate_left | FAIL, duplicate 001 | FAIL | Pending | 0.037 |
| blank_fee | FAIL, changed 002 | FAIL | Pending | 0.029 |

The baseline accepted 4/6 faulty exports and rejected 0/2 good exports. For the participant benchmark, 0/8 scheduled comparisons completed. There were 8 pending, 0 other inconclusive, 0 runtime errors and 0 skipped benchmark invocations. No faulty candidate was accepted among six scheduled and no good candidate was rejected among two scheduled. Both rates over completed decisions are **N/A**. These examples cannot establish real-world accuracy.

## Synthetic measurements

On an AMD EPYC 9V74 host, each pair used two identical CSVs containing one unique five-digit ID per row, a numbered name and a decimal fee string. Five timed repetitions per stage used the median of perf_counter_ns. One additional run used tracemalloc for peak Python allocations, excluding prebuilt inputs and process-level memory. Parsing includes validation and indexing both inputs. Serialization covers only the pending report. Verification timings are unavailable.

| Rows per file | Bytes per file | Parse pair, ms | Parse peak, KiB | JSON, ms | JSON peak, KiB |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 22,914 | 2.549 | 1,011.8 | 0.021 | 7.6 |
| 10,000 | 239,914 | 29.258 | 10,170.0 | 0.021 | 7.6 |
| 50,000 | 1,279,914 | 208.179 | 53,127.2 | 0.021 | 7.6 |

## Remaining release checks

1. Finish the participant work. Re-run the commands above. Require eight exact issue lists with multiplicity preserved, zero pending and all integration tests passing.
2. In a live browser, compare the two Valley College IDs. Run merged_by_name, same_count_swap and reordered. Compare the actual CLI pairs, UI records and downloaded JSON. Verify each digest independently with `sha256sum` or PowerShell `Get-FileHash`.
3. Upload source.csv and cases/reordered.csv manually. After a genuine PASS, replace either file, confirm the verdict and download vanish and check Reset. Repeat with two isolated browser sessions, literal markup, keyboard navigation, narrow screens and network disconnected. Check that no records leave the local machine. Automated widget checks do not cover browser downloads, transport privacy or accessibility.
4. Repeat on Windows and measure the completed engine. Windows, real browser walkthrough, full privacy checks, a real agent run and production deployment are unverified. A real agent run is optional.
