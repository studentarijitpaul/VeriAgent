"""Streamlit front end. Only bundled samples use filesystem paths."""

import json
from pathlib import Path

import streamlit as st

from veriagent.inputs import MAX_BYTES
from veriagent.report import Report
from veriagent.run import run
from veriagent.workspace import render, reset_task

ROOT = Path(__file__).resolve().parent
SAMPLES = (
    "same_count_swap",
    "merged_by_name",
    "clean",
    "reordered",
    "silent_fee_change",
    "invented_row",
    "duplicate_left",
    "blank_fee",
)
REASONS = {
    "verified": "The verifier returned no issues for this pair.",
    "violations": "The candidate violates the selected deduplication contract.",
    "verifier_pending": "Comparison blocked. Implement verify() in verifier.py, then run again.",
    "invalid_response": "The returned issues could not be reconciled. Check verifier.py.",
    "internal_error": "The check stopped unexpectedly. Retry locally and inspect the verifier.",
    "unsupported": "Select the bundled task and a supported input mode.",
}
REPAIRS = {
    "missing": "select a CSV file.",
    "byte_limit": "use a file of at most 5 MiB.",
    "row_limit": "use at most 50,000 data records.",
    "cell_limit": "use at most 4,096 characters per cell.",
    "header": "restore the three required headers in order.",
    "encoding": "export the file as UTF-8.",
    "empty": "supply a CSV with a header.",
    "no_rows": "include at least one original record.",
    "width": "check for blank rows or records without exactly three fields.",
    "csv": "check CSV quoting and escaping.",
    "blank_id": "supply a nonblank ID for every record.",
    "blank_cell": "supply a name and fee for each original ID.",
    "conflict": "resolve conflicting names or fees for the same original ID.",
}


def message(reason):
    if reason in REASONS:
        return REASONS[reason]
    side, _, problem = reason.partition("_")
    label = "Original" if side == "source" else "Candidate"
    return f"{label} file — {REPAIRS.get(problem, 'check the format and retry.')}"


def clear():
    st.session_state.pop("result", None)
    st.session_state.pop("payload", None)


def reset():
    clear()
    for name in ("mode", "sample", "source", "output"):
        st.session_state.pop(name, None)


def select_pair():
    mode = st.radio(
        "Input mode",
        ["Synthetic sample", "Local upload"],
        horizontal=True,
        key="mode",
        on_change=clear,
    )
    if mode == "Synthetic sample":
        st.caption("Original · source.csv  /  Six synthetic rows, four distinct IDs")
        name = st.selectbox("Candidate export", SAMPLES, key="sample", on_change=clear)
        with st.expander("Preview both sample files"):
            for label, path in (
                ("Original", ROOT / "source.csv"),
                ("Candidate", ROOT / "cases" / f"{name}.csv"),
            ):
                st.markdown(f"**{label}**")
                st.code(path.read_text(encoding="utf-8"), language=None)
        return "synthetic_sample", name, True
    st.caption("Files stay in this local session. Use only data you may process here.")
    files = tuple(
        st.file_uploader(label, type=["csv"], key=key, on_change=clear, max_upload_size=5)
        for label, key in (("Original CSV", "source"), ("Candidate CSV", "output"))
    )
    return "user_upload", files, all(f is not None for f in files)


def read_pair(mode, selection):
    if mode == "synthetic_sample":
        if selection not in SAMPLES:
            raise ValueError
        return (ROOT / "source.csv").read_bytes(), (
            ROOT / "cases" / f"{selection}.csv"
        ).read_bytes()
    return tuple(f.getbuffer()[: MAX_BYTES + 1].tobytes() for f in selection)


def display(r: Report):
    st.divider()
    show = {"PASS": st.success, "FAIL": st.error, "INCONCLUSIVE": st.warning, "ERROR": st.error}
    show[r.verdict](f"**{r.verdict}**  ·  {message(r.reason_code)}")
    st.markdown(f"**Output-only check · {r.baseline}**")
    st.caption(
        "Checks for nonempty rows, unique IDs and filled cells. It never sees the original."
    )
    left, right = st.columns(2)
    for column, title, summary in [
        (left, "Original", r.source),
        (right, "Candidate", r.output),
    ]:
        column.markdown(f"**{title}**")
        column.text(
            "Counts unavailable"
            if summary.row_count is None
            else f"{summary.row_count:,} records  ·  {summary.unique_id_count:,} IDs"
        )
    if r.finding_count is not None:
        st.subheader(f"{r.finding_count:,} issues across {r.affected_id_count:,} IDs")
    if r.findings_truncated:
        st.warning("Showing the first 100 issues in both this view and the JSON file.")
    if r.findings:
        st.caption("Record 1 follows the header. Quoted newlines stay in the same record.")
    for issue in r.findings:
        with st.container(border=True):
            st.text(
                f"{issue.code.upper()}  ·  ID {json.dumps(issue.college_id, ensure_ascii=False)}"
            )
            st.text(f"Original ({issue.source_record_count})  {issue.source_records or '—'}")
            st.text(f"Candidate ({issue.output_record_count})  {issue.output_records or '—'}")
            for diff in issue.differences:
                st.text(f"Record {diff.output_record}  ·  {diff.field}")
                for label, value in (("Expected", diff.expected), ("Observed", diff.observed)):
                    st.text(f"{label}  {json.dumps(value, ensure_ascii=False)}")
            if issue.evidence_truncated:
                st.caption(
                    f"Up to 10 entries per list shown and exported. Total differences {issue.difference_count}."
                )
    with st.expander("File fingerprints · SHA-256"):
        for label, summary in (("Original", r.source), ("Candidate", r.output)):
            st.text(label)
            st.code(summary.sha256 or "Unavailable", language=None)
        st.caption("Hashes identify file bytes. They cannot identify the author.")
    st.caption("JSON may include private IDs and cell values. Review before sharing.")
    st.download_button(
        "Download JSON",
        st.session_state.payload,
        "veriagent-report.json",
        mime="application/json",
        on_click="ignore",
    )


def college():
    st.title("VeriAgent")
    with st.sidebar:
        st.divider()
        st.caption("CSV DEDUPLICATION")
        st.subheader("Preserve every ID")
        st.write(
            "Compare the export with its original. Similar names can refer to distinct records."
        )
        st.divider()
        st.caption("REPORT DETAILS")
        st.write("Missing and invented IDs, duplicate records, and changed names or fees.")
    st.caption("LOCAL CSV VERIFICATION   /   college-dedup/v1")
    st.subheader("Did every college survive deduplication?")
    st.write(
        "Remove exact duplicate records. Preserve every distinct college_id and its original name and fee_inr exactly. Return one row per original ID in any order with the original three headers."
    )
    st.code("college_id,name,fee_inr", language=None)
    st.caption("UTF-8 CSV · 5 MiB per file · 50,000 records · 4,096 characters per cell")
    with st.container(border=True):
        mode, selection, ready = select_pair()
        verify, reset_col = st.columns([3, 1])
        clicked = verify.button("Verify", type="primary", width="stretch", disabled=not ready)
        reset_col.button("Reset", on_click=reset, width="stretch")
    if clicked:
        clear()
        report = run(*read_pair(mode, selection), mode=mode)
        st.session_state.payload = report.export()
        st.session_state.result = report
    if ready and "result" in st.session_state:
        display(st.session_state.result)
    st.caption(
        "The original is the reference. This check cannot establish whether a fee is current or who made the export."
    )


def switch():
    reset()
    reset_task()


def main():
    st.set_page_config(page_title="VeriAgent · Task verification", layout="centered")
    st.sidebar.caption("VERIAGENT    /    LOCAL WORKSPACE")
    page = st.sidebar.selectbox(
        "Workspace", ["Task verification", "College CSV"], key="workspace", on_change=switch
    )
    if page == "College CSV":
        college()
    else:
        render()


try:
    main()
except Exception:  # noqa: BLE001 - keep input and rendering failures private
    clear()
    st.session_state.pop("task_report", None)
    st.error("ERROR · Unable to complete this run. Check both files and try again.")
