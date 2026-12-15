"""Separate declared execution state from verification. Checkpoints contain evidence only."""

import base64
import binascii
from dataclasses import asdict

from .contracts import encode, fingerprint, validate
from .inputs import MAX_BYTES
from .plugins import PLUGINS, Check, Invalid, digest, json_value, require

STATES = ("COMPLETED", "RUNNING", "INTERRUPTED", "UNKNOWN")
MAX_TOTAL = 12 * 1024 * 1024
MAX_BACKUP = 17 * 1024 * 1024


def check_inputs(plan, artifacts):
    validate(plan)
    names = {s["id"] for s in plan["steps"]}
    require(
        isinstance(artifacts, dict) and artifacts.keys() <= names,
        "Remove evidence for unknown steps.",
    )
    require(
        all(type(b) is bytes and len(b) <= MAX_BYTES for b in artifacts.values()),
        "Supply up to 5 MiB per artifact.",
    )
    require(
        sum(map(len, artifacts.values())) <= MAX_TOTAL,
        "Use at most 12 MiB of combined evidence.",
    )


def assess(step, raw):
    row = {"id": step["id"], "kind": step["kind"], "checks": [], "sha256": None, "bytes": None}
    if raw is None:
        return dict(row, status="MISSING", reason="Supply this artifact to continue.")
    row.update(sha256=digest(raw), bytes=len(raw))
    try:
        checks = PLUGINS[step["kind"]].evaluate(step["rules"], raw)
        if (
            not isinstance(checks, list)
            or not checks
            or not all(
                isinstance(c, Check) and c.status in ("PASS", "FAIL", "HUMAN_REVIEW")
                for c in checks
            )
        ):
            raise RuntimeError
        states = {c.status for c in checks}
        row["checks"] = [asdict(c) for c in checks]
        encode(row)
    except Invalid as exc:
        return dict(row, status="FAIL", reason=str(exc))
    except Exception:  # noqa: BLE001 - never expose plugin tracebacks or input bytes
        return dict(
            row, status="ERROR", checks=[], reason="Check could not finish. Retry locally."
        )
    row["status"] = (
        "FAIL" if "FAIL" in states else "HUMAN_REVIEW" if "HUMAN_REVIEW" in states else "PASS"
    )
    return row


def verify_task(
    plan, artifacts, *, approved: str, execution: str = "UNKNOWN", mode="user_upload"
):
    check_inputs(plan, artifacts)
    key = fingerprint(plan)
    require(
        key == approved, "Review and approve the current contract before checking evidence."
    )
    require(
        execution in STATES and mode in ("synthetic_sample", "user_upload"),
        "Choose a valid state and input mode.",
    )
    rows = [assess(s, artifacts.get(s["id"])) for s in plan["steps"]]
    states = {r["status"] for r in rows}
    missing = [r["id"] for r in rows if r["status"] == "MISSING"]
    if "ERROR" in states:
        verdict, reason = "ERROR", "check_error"
    elif "FAIL" in states:
        verdict, reason = "FAIL", "requirement_failed"
    elif missing:
        verdict, reason = ("PARTIAL" if artifacts else "INCONCLUSIVE"), "missing_evidence"
    elif execution != "COMPLETED":
        verdict, reason = "INCONCLUSIVE", "completion_unconfirmed"
    elif "HUMAN_REVIEW" in states:
        verdict, reason = "HUMAN_REVIEW", "judgment_required"
    else:
        verdict, reason = "PASS", "all_checks_passed"
    return {
        "schema_version": "2.0",
        "engine_version": "0.2.0",
        "contract_sha256": key,
        "mode": mode,
        "execution_status": execution,
        "verdict": verdict,
        "reason_code": reason,
        "total_steps": len(rows),
        "passed_steps": sum(r["status"] == "PASS" for r in rows),
        "missing_steps": missing,
        "steps": rows,
    }


def checkpoint(plan, artifacts):
    check_inputs(plan, artifacts)
    return encode(
        {
            "schema": "evidence/v1",
            "contract_sha256": fingerprint(plan),
            "artifacts": {
                k: {"sha256": digest(v), "base64": base64.b64encode(v).decode()}
                for k, v in artifacts.items()
            },
        }
    )


def restore(plan, payload):
    require(len(payload) <= MAX_BACKUP, "Checkpoint exceeds the size limit.")
    value = json_value(payload)
    require(
        isinstance(value, dict)
        and set(value) == {"schema", "contract_sha256", "artifacts"}
        and value["schema"] == "evidence/v1"
        and value["contract_sha256"] == fingerprint(validate(plan)),
        "Use a checkpoint from this exact contract.",
    )
    entries = value["artifacts"]
    require(isinstance(entries, dict) and len(entries) <= 16, "Malformed checkpoint.")
    result = {}
    for key, item in entries.items():
        require(
            isinstance(item, dict)
            and set(item) == {"sha256", "base64"}
            and isinstance(item["base64"], str),
            "Malformed checkpoint entry.",
        )
        try:
            raw = base64.b64decode(item["base64"], validate=True)
        except (ValueError, binascii.Error):
            raise Invalid("Damaged checkpoint data.") from None
        require(digest(raw) == item["sha256"], "Checkpoint evidence hash mismatch.")
        result[key] = raw
    check_inputs(plan, result)
    return result
