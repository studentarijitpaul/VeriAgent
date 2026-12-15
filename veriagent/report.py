"""Reconcile only the issues actually returned by the participant."""

import json
from dataclasses import asdict, dataclass, field

from .inputs import Summary, Table

MAX_FINDINGS = 100
MAX_EVIDENCE = 10
CONTRACT = "college-dedup/v1"


@dataclass
class Difference:
    output_record: int
    field: str
    expected: str
    observed: str


@dataclass
class Finding:
    code: str
    college_id: str
    source_record_count: int
    output_record_count: int
    source_records: list[int]
    output_records: list[int]
    differences: list[Difference] = field(default_factory=list)
    difference_count: int = 0
    evidence_truncated: bool = False


@dataclass
class Report:
    mode: str
    source: Summary
    output: Summary
    contract_id: str = CONTRACT
    schema_version: str = "1.0"
    engine_version: str = "0.1.0"
    verdict: str = "ERROR"
    reason_code: str = "internal_error"
    baseline: str = "NOT_RUN"
    findings: list[Finding] = field(default_factory=list)
    finding_count: int | None = None
    affected_id_count: int | None = None
    findings_truncated: bool = False

    def export(self) -> bytes:
        return json.dumps(asdict(self), ensure_ascii=False, sort_keys=True, indent=2).encode()


class BadResponse(ValueError):
    """The verifier's response cannot be substantiated."""


def evidence(code: str, key: str, source: Table, output: Table) -> Finding:
    left = source.records.get(key, [])
    right = output.records.get(key, [])
    result = Finding(
        code, key, len(left), len(right), left[:MAX_EVIDENCE], right[:MAX_EVIDENCE]
    )
    match code:
        case "missing":
            supported = left and not right
        case "extra":
            supported = right and not left
        case "duplicate":
            supported = len(right) > 1
        case "changed" if left and right:
            original = source.rows[left[0] - 1]
            for pos in right:
                row = output.rows[pos - 1]
                for name in ("fee_inr", "name"):
                    if original[name] != row[name]:
                        result.difference_count += 1
                        if result.difference_count <= MAX_EVIDENCE:
                            result.differences.append(
                                Difference(pos, name, original[name], row[name])
                            )
            supported = result.difference_count > 0
        case _:
            supported = False
    if not supported:
        raise BadResponse
    result.evidence_truncated = (
        max(len(left), len(right), result.difference_count) > MAX_EVIDENCE
    )
    return result


def reconcile(issues: object, source: Table, output: Table, report: Report) -> None:
    if type(issues) is not list:
        raise BadResponse
    seen = set()
    for pair in issues:
        if (
            type(pair) is not tuple
            or len(pair) != 2
            or any(type(v) is not str for v in pair)
            or pair in seen
        ):
            raise BadResponse
        seen.add(pair)
    kept = []
    for code, key in sorted(seen):
        finding = evidence(code, key, source, output)
        if len(kept) < MAX_FINDINGS:
            kept.append(finding)
    # Publish only after every pair has been checked, including those beyond the cap.
    report.findings = kept
    report.finding_count = len(seen)
    report.affected_id_count = len({key for _, key in seen})
    report.findings_truncated = len(seen) > MAX_FINDINGS
    report.verdict, report.reason_code = (
        ("FAIL", "violations") if seen else ("PASS", "verified")
    )
