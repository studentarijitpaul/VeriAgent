"""Offline CLI for reviewing and verifying contracts."""

import argparse
import json
import sys
from pathlib import Path

from .contracts import MAX_CONTRACT, Clarify, compile_prompt, fingerprint, read_plan
from .inputs import MAX_BYTES
from .plugins import Invalid, decode, require
from .workflow import MAX_BACKUP, STATES, check_inputs, checkpoint, restore, verify_task


def read(path, limit):
    require(path.is_file(), "Choose an existing regular file.")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, "An input exceeds its size limit.")
    return data


def execute(args):
    raw = read(args.contract, MAX_CONTRACT)
    plan = compile_prompt(decode(raw)) if args.prompt else read_plan(raw)
    if args.approve is None:
        return {
            "status": "AWAITING_APPROVAL",
            "contract_sha256": fingerprint(plan),
            "contract": plan,
        }, 2
    require(args.approve == fingerprint(plan), "Review and approve the current contract.")
    inputs = restore(plan, read(args.resume, MAX_BACKUP)) if args.resume else {}
    seen = set()
    for binding in args.input:
        name, sep, path = binding.partition("=")
        require(
            sep and name not in seen and name in {s["id"] for s in plan["steps"]},
            "Use a distinct known step ID for each --input step=path.",
        )
        seen.add(name)
        inputs[name] = read(Path(path), MAX_BYTES)
        check_inputs(plan, inputs)
    report = verify_task(plan, inputs, approved=args.approve, execution=args.state)
    if args.save:
        with args.save.open("xb") as stream:
            stream.write(checkpoint(plan, inputs))
    return report, {"PASS": 0, "FAIL": 1, "ERROR": 3}.get(report["verdict"], 2)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "contract", type=Path, help="Path to contract JSON or instructions with --prompt"
    )
    parser.add_argument(
        "--prompt", action="store_true", help="Compile one supported instruction per line"
    )
    parser.add_argument("--approve", metavar="SHA256", help="Digest of the reviewed contract")
    parser.add_argument(
        "--state", choices=STATES, default="UNKNOWN", help="Declared workflow state"
    )
    parser.add_argument("--input", action="append", default=[], metavar="STEP=FILE")
    parser.add_argument(
        "--resume", type=Path, help="Restore evidence from a previous checkpoint"
    )
    parser.add_argument(
        "--save", type=Path, help="Create a private checkpoint containing raw evidence"
    )
    args = parser.parse_args(argv)
    try:
        result, code = execute(args)
    except Clarify as exc:
        result, code = {"status": "NEEDS_CLARIFICATION", "reason": str(exc)}, 2
    except Invalid as exc:
        result, code = {"status": "INVALID_REQUEST", "reason": str(exc)}, 2
    except OSError:
        result, code = (
            {
                "status": "ERROR",
                "reason": "Check read permissions and choose a new checkpoint filename.",
            },
            3,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
