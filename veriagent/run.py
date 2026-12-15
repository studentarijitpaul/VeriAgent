"""One orchestration path for local uploads and synthetic inputs."""

import lab
import verifier

from .inputs import Invalid, describe, parse
from .report import CONTRACT, BadResponse, Report, reconcile


def run(
    source: bytes | None,
    output: bytes | None,
    *,
    mode: str = "user_upload",
    contract: str = CONTRACT,
) -> Report:
    report = Report(mode, describe(source), describe(output), contract_id=contract)
    if contract != CONTRACT or mode not in {"user_upload", "synthetic_sample"}:
        report.verdict, report.reason_code = "INCONCLUSIVE", "unsupported"
        return report
    if source is None or output is None:
        report.verdict = "INCONCLUSIVE"
        report.reason_code = "source_missing" if source is None else "output_missing"
        return report
    try:
        left = parse(source, "source", report.source)
        right = parse(output, "output", report.output)
    except Invalid as exc:
        report.verdict = "FAIL" if exc.definite else "INCONCLUSIVE"
        report.reason_code = exc.code
        return report
    except Exception:  # noqa: BLE001 - contain unexpected parser faults
        return report
    try:
        report.baseline = "PASS" if lab.baseline(right.rows) else "FAIL"
        try:
            issues = verifier.verify(left.copies(), right.copies())
        except NotImplementedError:
            report.verdict, report.reason_code = "INCONCLUSIVE", "verifier_pending"
            return report
        reconcile(issues, left, right, report)
    except BadResponse:
        report.reason_code = "invalid_response"
    except Exception:  # noqa: BLE001 - keep engine faults private
        # Do not put exceptions, filenames or raw records into logs or reports.
        report.reason_code = "internal_error"
    return report
