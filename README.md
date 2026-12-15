# VeriAgent | Can we trust a cleaned CSV?

A first exercise in verifying the result of an agent's task. All colleges and exports are synthetic. No live agent, API, or external dataset is used.

## Run locally

Extract the ZIP, open a terminal in VeriAgent and run `python lab.py` (Windows also supports `py lab.py`). Python 3.10+ with no extra packages. The benchmark exits with code 1 while any checks are pending or incorrect. It exits with 0 once every issue matches.

## Give an agent this task

Remove exact duplicate rows from source.csv. Preserve every distinct college ID, including leading zeros. Keep the original name and fee for each ID. Return a CSV with the same headers in the same order. Row order does not matter.

## Your implementation

Open verifier.py. Implement verify(source, output) independently. The supplied examples assume well-formed CSV, the same three columns, and a trusted source where repeated IDs have identical values. Compare strings exactly. A missing fee is an empty string. Never use a college name as a unique key.

Return a list of (code, college_id) tuples in any order. Return each applicable issue once per ID. Return [] only when the result is correct.

| Code | When to report |
|---|---|
| missing | A source ID disappeared |
| extra | An output ID never existed in the source |
| duplicate | An ID occurs more than once in the output |
| changed | Any output row for a known ID differs from its original name or fee |

First compare the two sets of IDs in source.csv and cases/merged_by_name.csv. Then handle invented IDs, duplicates and changed values. Your verifier should work on unfamiliar data. The benchmark owns expected.json. Never import it into your verifier.

## Demo

1. Compare source.csv and cases/same_count_swap.csv. The basic checker accepts a complete-looking export with four different IDs.
2. Once you implement the verifier, show missing 003 and extra 005. Use cases/reordered.csv to demonstrate a legitimate pass.
3. Add a new case yourself, such as swapping fees between two valid IDs. Keep separate unseen cases for evaluation.
4. For a real agent evaluation, save the actual instruction and raw export separately. Record the model and run date. Distinguish agent runs from deliberately constructed test cases. Avoid claiming broad reliability from eight examples.

## Attribution

ChatGPT supplied this educational scaffold, synthetic CSV examples, expected outcomes, baseline and benchmark runner. The verification algorithm is left for the participant. Disclose AI assistance in the Devpost description if used, and accurately describe your contribution.
