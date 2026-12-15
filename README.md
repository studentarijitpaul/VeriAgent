# VeriAgent

**Release status — BLOCKED** · The participant's `verify()` is pending. The interface, input checks, output-only baseline and JSON export run locally. A well-formed pair currently returns **INCONCLUSIVE** with `verifier_pending`. A malformed candidate can already fail against a trusted original.

Two different IDs, `002` and `003`, both say Valley College. An export can keep four rows, look complete and still replace `003` with a new `005`. Open **same_count_swap** and expand the two sample files to see it. All bundled data is synthetic.

## Run locally

Use CPython 3.12 and [uv](https://docs.astral.sh/uv/). In the repository root, run the first command separately. Its exit code is 1 until the participant solves the benchmark.

```sh
python lab.py
```

Install the locked environment and start the local app.

```sh
uv sync --locked --group dev
uv run --locked streamlit run app.py --server.address 127.0.0.1
```

Visit [the local app](http://127.0.0.1:8501). Choose a sample or select both CSVs under **Local upload**. Click **Verify**, review the verdict and use **Download JSON** if needed. Changing either input clears the previous result. **Reset** returns to the default sample. After installation, use `uv run --offline --locked streamlit run app.py` for offline work.

## Contract

**college-dedup/v1** requires one row per original ID, retaining every distinct ID and its exact name and fee. Remove exact repeats. Row order may change. Keep the ordered header `college_id,name,fee_inr`.

- Use comma-separated UTF-8 with optional BOM, double quotes, LF or CRLF. Quoted commas and newlines are supported. Every data row has three fields.
- Each file allows up to 5 MiB, 50,000 data records and 4,096 Unicode characters per cell. No comparison runs on a truncated prefix.
- IDs are exact strings. `001` differs from `1`. A blank source cell or conflicting values for an original ID make comparison inconclusive. The original is checked first.
- A malformed candidate, including a blank ID, fails against a valid source. A header alone is comparable. A blank candidate name or fee stays available to the verifier.
- Unavailable inputs, exceeded limits and pending code yield INCONCLUSIVE. Unsupported findings and unexpected failures yield ERROR. Unavailable comparisons have null counts. Only a completed comparison can pass.

## Participant work

Implement `verify(source, output)` in [verifier.py](verifier.py). Each argument is a list of dictionaries with three string values. Return a list of unique two-string tuples `(code, college_id)`. An empty list means a fully checked, compliant result. Start by tracing the two Valley College IDs in `merged_by_name`. Consider what happens if a correct copy follows an altered one.

| Code | Evidence required |
| --- | --- |
| missing | An original ID is absent from the export |
| extra | A candidate ID is absent from the original |
| duplicate | A candidate ID occurs more than once, even if new |
| changed | A known ID has at least one different name or fee |

Report every applicable code once per ID. Add an independently written scenario in a new test file. Keep the starter fixtures and oracle intact. The service validates reported evidence and cannot detect an issue that the participant's algorithm omits. The integration suite checks that responsibility.

## How it works

1. [app.py](app.py) handles local selection, reset, explicit verification and download. Only the sample selector uses bundled filenames.
2. [inputs.py](veriagent/inputs.py) validates and indexes strings by logical data record, starting at 1 after the header.
3. [run.py](veriagent/run.py) runs the starter's output-only baseline and passes copies to the same participant function as [lab.py](lab.py). Expected answers stay in evaluation code.
4. [report.py](veriagent/report.py) checks each returned pair against the original inputs. It sorts issues by code and exact ID, then differences by record and field. The JSON and UI retain up to 100 findings and 10 entries per evidence list with full counts and truncation flags.

Keep the server bound to loopback. The app uses session memory with usage statistics disabled and no model or external storage. Downloaded reports can reveal IDs, names and fees. Treat them as sensitive. SHA-256 identifies bytes. It cannot establish authorship, agent actions, real college identity or current fees. Only the chosen reference is trusted. This build has no recorded agent runs or production security review.

## Verification

```sh
uv run --locked python lab.py
uv run --locked pytest -q -rs
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python measure.py
```

[Verification notes](VERIFICATION.md) record the actual setup, measurements, initial and final results, and outstanding manual checks. The benchmark must exit 0 with eight exact issue lists and no pending cases. A passing infrastructure suite alone cannot clear the release gate.

## Origin and attribution

The saved VeriAgent starter dated 15 December 2026 credits ChatGPT for the scaffold, synthetic fixtures, baseline, expected answers and benchmark. OpenAI Codex prepared the surrounding validation, adapter, reporting, Streamlit UI, automated tests, measurements and documentation. The participant's algorithm and independent test remain outstanding. The archive date alone cannot establish original authorship or event eligibility. Disclose the actual contributions and code-generation tools if submitting.
