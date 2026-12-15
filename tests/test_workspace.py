from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from veriagent.contracts import compile_prompt, encode
from veriagent.workflow import checkpoint
from veriagent.workspace import EXAMPLES, RELEASE

ROOT = Path(__file__).resolve().parents[1]


def open_app():
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    assert not app.exception and not app.error
    return app


def submit(app):
    app.checkbox[0].check().run()
    app.button[0].click().run()
    assert not app.exception
    return app.session_state.task_report


def labels(app):
    return [button.label for button in app.download_button]


@pytest.mark.parametrize("name", EXAMPLES)
def test_demo(name):
    app = open_app()
    app.selectbox(key="task_example").select(name).run()
    assert app.button[0].disabled
    if name == "Editorial review":
        assert submit(app)["verdict"] == "HUMAN_REVIEW"
        return
    assert submit(app)["verdict"] == "FAIL"
    app.radio(key="task_scenario").set_value("Complete").run()
    assert "Download report" not in labels(app)
    assert submit(app)["verdict"] == "PASS"
    app.radio(key="task_scenario").set_value("Interrupted").run()
    assert submit(app)["verdict"] in {"PARTIAL", "INCONCLUSIVE"}
    assert "Download checkpoint" not in labels(app)


def test_custom_checkpoint_and_contract_change():
    app = open_app().radio(key="task_source").set_value("My task").run()
    data = {"text": (ROOT / "examples/notes.txt").read_bytes()}
    snap = checkpoint(compile_prompt(RELEASE), data)
    app.file_uploader[0].set_value(("state.json", snap, "application/json")).run()
    assert submit(app)["verdict"] == "PARTIAL"
    app.checkbox(key="task_export").check().run()
    assert "Download checkpoint" in labels(app)
    raw = (ROOT / "examples/response.json").read_bytes()
    app.file_uploader[2].set_value(("out.json", raw, "application/json")).run()
    assert labels(app) == ["Download contract"]
    assert submit(app)["verdict"] == "INCONCLUSIVE"
    app.selectbox[0].select("COMPLETED").run()
    assert submit(app)["verdict"] == "PASS"
    app.file_uploader[2].set_value(("out.json", b"{}", "application/json")).run()
    assert not app.success and "Download report" not in labels(app)
    assert submit(app)["verdict"] == "FAIL"
    app.text_area[0].set_value("Target 1 +/- 0").run()
    assert not app.checkbox[0].value and app.button[0].disabled
    assert "Download report" not in labels(app)
    app.text_area[0].set_value("Make an amazing thing").run()
    assert "NEEDS_CLARIFICATION" in app.warning[0].value and not labels(app)
    app.text_area[0].set_value("Use 10 to 5 words").run()
    assert "INVALID_REQUEST" in app.error[0].value
    app.button[0].click().run()
    assert app.radio[0].value == "Synthetic demo" and not app.checkbox[0].value


def test_custom_json_and_reset_between_pages():
    app = open_app().radio(key="task_source").set_value("My task").run()
    app.radio(key="task_style").set_value("Contract JSON").run()
    app.text_area[0].set_value(encode(compile_prompt('Include "<tag>"')).decode()).run()
    app.file_uploader[1].set_value(("notes.txt", b"<tag>", "text/plain")).run()
    app.selectbox[0].select("COMPLETED").run()
    assert submit(app)["verdict"] == "PASS"
    assert any("<tag>" in t.value for t in app.text)
    assert not any("<tag>" in t.value for t in app.markdown)
    app.selectbox(key="workspace").select("College CSV").run()
    assert not app.download_button and not app.success
    app.selectbox(key="workspace").select("Task verification").run()
    assert not app.success and not app.checkbox[0].value
