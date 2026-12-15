"""Run only on synthetic data. Prints aggregate diagnostics to stdout."""

import json
import platform
import statistics
import time
import tracemalloc

import lab
import verifier
from veriagent.inputs import Summary, parse
from veriagent.run import run


def benchmark():
    cases = json.loads((lab.ROOT / "expected.json").read_text())
    src = (lab.ROOT / "source.csv").read_bytes()
    results = []
    for name, pairs in cases.items():
        out = (lab.ROOT / "cases" / f"{name}.csv").read_bytes()
        start = time.perf_counter()
        r = run(src, out, mode="synthetic_sample")
        elapsed = (time.perf_counter() - start) * 1000
        got = None if r.finding_count is None else [(f.code, f.college_id) for f in r.findings]
        expected = sorted(map(tuple, pairs))
        ok = got == expected and r.verdict == ("FAIL" if pairs else "PASS")
        status = (
            "matched"
            if ok
            else ("pending" if r.reason_code == "verifier_pending" else r.verdict)
        )
        evidence = "N/A" if got is None else "reconciled"
        print(
            f"{name:18} expected={'FAIL' if pairs else 'PASS'} {expected} "
            f"observed={r.verdict} {got} evidence={evidence} {elapsed:.3f}ms {status}"
        )
        results.append((bool(pairs), status))
    for label, group, look_for in [
        ("exact", results, "matched"),
        ("faulty accepted", [x for x in results if x[0]], "PASS"),
        ("good rejected", [x for x in results if not x[0]], "FAIL"),
    ]:
        print(label, f"{sum(s == look_for for _, s in group)}/{len(group)}" if group else "N/A")
    for label in ("ERROR", "pending", "INCONCLUSIVE"):
        print(label, sum(s == label for _, s in results))
    print("skipped 0")


def measure(fn):
    samples = []
    for _ in range(5):
        start = time.perf_counter_ns()
        try:
            fn()
        except NotImplementedError:
            return "pending"
        samples.append((time.perf_counter_ns() - start) / 1e6)
    tracemalloc.start()
    try:
        fn()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return f"{statistics.median(samples):.3f} ms / {peak / 1024:.1f} KiB"


def profile(n):
    raw = b"college_id,name,fee_inr\n" + b"".join(
        f"{i:05d},College {i},{1000 + i}\n".encode() for i in range(n)
    )

    def parse_pair():
        return parse(raw, "source", Summary()), parse(raw, "output", Summary())

    left, right = parse_pair()
    report = run(raw, raw, mode="synthetic_sample")

    def verify():
        return verifier.verify(left.copies(), right.copies())

    print(
        n,
        len(raw),
        "bytes/file",
        report.reason_code,
        "parse pair",
        measure(parse_pair),
        "verify with copies",
        measure(verify),
        "serialize",
        measure(report.export),
    )


if __name__ == "__main__":
    print(platform.system(), platform.machine(), platform.python_version())
    benchmark()
    for size in (1000, 10000, 50000):
        profile(size)
