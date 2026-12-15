"""Local task workspace. Only session state and explicit downloads retain results."""

import json
import os
from pathlib import Path

import streamlit as st

from .ai import model
from .contracts import Clarify, compile_prompt, encode, fingerprint, read_plan
from .plugins import PLUGINS, Invalid, digest
from .workflow import STATES, check_inputs, checkpoint, restore, verify_task

ROOT = Path(__file__).resolve().parents[1] / "examples"
RELEASE = (ROOT / "release.txt").read_text(encoding="utf-8")
EXAMPLES = {
    "Release notes and API response": (
        RELEASE,
        {
            "text": (ROOT / "notes.txt").read_bytes(),
            "json": (ROOT / "response.json").read_bytes(),
        },
    ),
    "Prediction quality": (
        'Accuracy >= 0.8 against ["red","blue","red","red","blue"]',
        {"classification": b'["red","blue","blue","red","blue"]'},
    ),
    "Product inventory": (
        'Table {"columns":["item","stock"],"rows":2,"required":["stock"]}',
        {"table": b"item,stock\nPen,6\nBook,4\n"},
    ),
    "Numerical result": ("Target 3.14 +/- 0.01", {"number": b"3.14159"}),
    "File integrity": ("SHA256 " + digest(b"release-v1"), {"file": b"release-v1"}),
    "Editorial review": (
        'Review "Do the cited sources support the claims?"',
        {"review": b"Draft awaiting a source check."},
    ),
}
BAD = {
    "json": b'{"status":200,"body":{"ready":false}}',
    "number": b"3.16",
    "classification": b'["red","red","blue","red","blue"]',
    "table": b"item,stock\nPen,6\nBook,\n",
    "file": b"release-v2",
}
REASONS = {
    "all_checks_passed": "All approved checks passed for the supplied evidence.",
    "check_error": "A check stopped unexpectedly. Review the affected step and retry.",
    "requirement_failed": "At least one requirement failed. Inspect the observed values below.",
    "missing_evidence": "Add the missing evidence and verify again.",
    "completion_unconfirmed": "Completion has not been confirmed. A pass is unavailable.",
    "judgment_required": "A reviewer needs to assess the requested question.",
}


def discard():
    st.session_state.pop("task_report", None)


def reset_task():
    for name in list(st.session_state):
        if name.startswith("task_"):
            del st.session_state[name]


def download(label, raw, name):
    st.download_button(
        label, raw, "veriagent-" + name + ".json", mime="application/json", on_click="ignore"
    )


def sample():
    name = st.selectbox("Example", list(EXAMPLES), key="task_example", on_change=discard)
    prompt, data = EXAMPLES[name]
    inputs = data.copy()
    execution = "COMPLETED"
    if "review" not in data:
        scenario = st.radio(
            "Scenario",
            ["Incorrect", "Complete", "Interrupted"],
            horizontal=True,
            key="task_scenario",
            on_change=discard,
        )
        last = list(inputs)[-1]
        if scenario == "Incorrect":
            inputs[last] = BAD[last]
        elif scenario == "Interrupted":
            execution = "INTERRUPTED"
            inputs.pop(last)
    st.code(prompt, language=None)
    with st.expander("Inspect synthetic evidence"):
        for key, value in inputs.items():
            st.text(key)
            st.code(value.decode(), language=None)
        if not inputs:
            st.caption("No evidence supplied.")
    return compile_prompt(prompt), inputs, execution


def clear_proposal():
    discard()
    for name in list(st.session_state):
        if name in {"task_proposal", "task_edit"} or name.startswith("task_approve_"):
            st.session_state.pop(name, None)


def propose():
    st.caption(
        "Only your request goes to the local model. Review every value and add any missing requirements before approving."
    )
    text = st.text_area(
        "Describe the result you want",
        key="task_request",
        height=100,
        placeholder="The release note needs 30 to 60 words and must mention Rollback.",
        max_chars=2048,
        on_change=clear_proposal,
    )
    if st.button("Draft checks", disabled=not text.strip(), on_click=clear_proposal):
        base = Path(os.environ.get("VERIAGENT_BASE", str(model.BASE)))
        adapter = os.environ.get("VERIAGENT_ADAPTER")
        try:
            with st.spinner("Drafting checks on this machine…"):
                st.session_state.task_proposal = model.draft(
                    text, base, Path(adapter) if adapter else None
                )
        except Invalid as exc:
            st.warning(str(exc))
            st.caption("Use Instructions or Contract JSON to continue without a model.")
    proposal = st.session_state.get("task_proposal")
    if not proposal:
        return None
    if "question" in proposal:
        st.warning("NEEDS_CLARIFICATION · Update your request and draft again.")
        st.text(proposal["question"])
        return None
    edited = st.text_area(
        "Review and edit proposed checks",
        value=proposal["instructions"],
        key="task_edit",
        on_change=discard,
    )
    return compile_prompt(edited)


def draft():
    with st.expander("Supported instructions and examples"):
        st.write(
            "Use one line per requirement. Each type gets one output. For multiple outputs of the same type, choose Contract JSON."
        )
        st.code("\n".join(x[0] for x in EXAMPLES.values()), language=None)
        st.caption(
            "Unknown instructions require clarification. Write a Review question when a person must decide."
        )
    style = st.radio(
        "Define checks",
        ["Instructions", "Contract JSON", "Local AI"],
        horizontal=True,
        key="task_style",
        on_change=clear_proposal,
    )
    if style == "Local AI":
        return propose()
    if style == "Instructions":
        prompt = st.text_area(
            "Instructions", value=RELEASE, height=160, key="task_prompt", on_change=discard
        )
        return compile_prompt(prompt)
    raw = st.text_area(
        "Contract JSON",
        value=json.dumps(compile_prompt(RELEASE), indent=2),
        height=240,
        key="task_contract",
        on_change=discard,
    )
    return read_plan(raw.encode())


def evidence(plan, key):
    st.caption("5 MiB per file · 12 MiB combined · Leave missing steps empty.")
    inputs = {}
    with st.expander("Resume saved evidence"):
        file = st.file_uploader(
            "Checkpoint JSON",
            type=["json"],
            max_upload_size=17,
            key="task_restore_" + key,
            on_change=discard,
        )
        if file is not None:
            inputs = restore(plan, file.getvalue())
            st.text("Restored steps · " + ", ".join(inputs))
            st.caption(
                "New uploads replace the corresponding saved evidence. Every check runs again."
            )
    for step in plan["steps"]:
        name = step["id"]
        st.text(f"{name}  ·  {PLUGINS[step['kind']].help}")
        file = st.file_uploader(
            f"Output for {name}",
            key=f"task_upload_{key}_{name}",
            max_upload_size=5,
            on_change=discard,
        )
        if file is not None:
            inputs[name] = file.getvalue()
            check_inputs(plan, inputs)
        elif name in inputs:
            st.caption("Using restored file · " + digest(inputs[name])[:12])
    state = st.selectbox(
        "Reported execution status", STATES, index=3, key="task_state_" + key, on_change=discard
    )
    st.caption(
        "Select COMPLETED only when the producing task has finished. VeriAgent cannot observe external processes."
    )
    return inputs, state


def show_report(report, plan, inputs):
    st.divider()
    verdict = report["verdict"]
    show = {"PASS": st.success, "FAIL": st.error, "ERROR": st.error}.get(verdict, st.warning)
    show(f"**{verdict}**  ·  {REASONS[report['reason_code']]}")
    st.text(
        f"Execution  {report['execution_status']}      Steps passed  {report['passed_steps']} / {report['total_steps']}"
    )
    for row in report["steps"]:
        with st.expander(f"{row['status']}  ·  {row['id']}", expanded=row["status"] != "PASS"):
            if "reason" in row:
                st.text(row["reason"])
            for check in row["checks"]:
                st.text(f"{check['status']}  ·  {check['label']}")
                for side in ("expected", "observed"):
                    st.text(
                        side.capitalize() + "  " + json.dumps(check[side], ensure_ascii=False)
                    )
            if row["sha256"]:
                st.caption(f"{row['bytes']:,} bytes · SHA-256")
                st.code(row["sha256"], language=None)
    st.caption(
        "Reports may expose checked values. A checkpoint includes full, unencrypted files. Keep both private."
    )
    download("Download report", encode(report), "report")
    if (
        inputs
        and report["mode"] == "user_upload"
        and st.checkbox("Include my raw evidence in a private checkpoint", key="task_export")
    ):
        download("Download checkpoint", checkpoint(plan, inputs), "checkpoint")


def workspace():
    st.caption("OFFLINE VERIFICATION   /   0.2")
    st.title("VeriAgent")
    st.write("Define what success means, then check each output against those requirements.")
    custom = (
        st.radio(
            "Source",
            ["Synthetic demo", "My task"],
            key="task_source",
            horizontal=True,
            on_change=reset_selection,
        )
        == "My task"
    )
    with st.container(border=True):
        if custom:
            plan = draft()
            if plan is None:
                return
        else:
            plan, inputs, execution = sample()
        key = fingerprint(plan)
        total = len(plan["steps"])
        with st.expander(f"Review contract · {total} {'steps' if total != 1 else 'step'}"):
            st.code(json.dumps(plan, indent=2, ensure_ascii=False), language="json")
            st.caption("Contract SHA-256")
            st.code(key, language=None)
            download("Download contract", encode(plan), "contract")
        approved = st.checkbox(
            "I approve these checks and their reference values.",
            key="task_approve_" + key,
            on_change=discard,
        )
    if custom:
        inputs, execution = evidence(plan, key)
    verify, reset = st.columns([3, 1])
    clicked = verify.button(
        "Verify outputs", type="primary", width="stretch", disabled=not approved
    )
    reset.button("Reset", width="stretch", on_click=reset_task)
    if clicked:
        discard()
        st.session_state.task_report = verify_task(
            plan,
            inputs,
            execution=execution,
            approved=key,
            mode="user_upload" if custom else "synthetic_sample",
        )
    if approved and "task_report" in st.session_state:
        show_report(st.session_state.task_report, plan, inputs)
    st.caption(
        "Only listed rules are tested. Uploaded content is treated as data. No agent credentials are required."
    )


def reset_selection():
    choice = st.session_state.task_source
    reset_task()
    st.session_state.task_source = choice


def render():
    try:
        workspace()
    except Clarify as exc:
        discard()
        st.warning(f"NEEDS_CLARIFICATION · {exc}")
        st.button("Reset", on_click=reset_task)
    except Invalid as exc:
        discard()
        st.error(f"INVALID_REQUEST · {exc}")
        st.button("Reset", on_click=reset_task)
