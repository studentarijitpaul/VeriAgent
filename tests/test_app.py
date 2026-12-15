import json
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "source.csv").read_bytes()


def open_app():
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    app.selectbox(key="workspace").select("College CSV").run()
    assert not app.exception and not app.error
    return app


def test_synthetic_reset_and_isolation():
    with patch("verifier.verify", side_effect=NotImplementedError) as engine:
        app = open_app()
        assert app.selectbox[0].value == "same_count_swap"
        assert not app.download_button
        app.button[0].click().run()
        assert "blocked" in app.warning[0].value
        assert json.loads(app.session_state.payload)["reason_code"] == "verifier_pending"
        assert app.download_button
        assert not open_app().download_button
        app.download_button[0].click().run()
        app.selectbox[0].select("clean").run()
        assert not app.download_button and not app.warning
        app.button[1].click().run()
        assert app.selectbox[0].value == "same_count_swap"
        engine.assert_called_once()


def test_upload_and_change_after_pass():
    app = open_app().radio[0].set_value("Local upload").run()
    assert app.button[0].disabled
    app.file_uploader[0].set_value(("raw.csv", SRC, "text/csv")).run()
    assert app.button[0].disabled
    out = (ROOT / "cases/reordered.csv").read_bytes()
    app.file_uploader[1].set_value(("out.csv", out, "text/csv")).run()
    assert not app.button[0].disabled and not app.download_button
    with patch("verifier.verify", return_value=[]):
        app.button[0].click().run()
    assert app.success and app.download_button
    data = json.loads(app.session_state.payload)
    assert data["output"]["sha256"] == sha256(out).hexdigest()
    assert data["mode"] == "user_upload"
    app.file_uploader[1].set_value(("out.csv", b"x,y,z", "text/csv")).run()
    assert not app.success and not app.download_button
    app.button[0].click().run()
    assert app.error and json.loads(app.session_state.payload)["reason_code"] == "output_header"
    app.file_uploader[0].clear().run()
    assert not app.download_button and not app.error
    app.button[1].click().run()
    assert not app.file_uploader and app.selectbox[0].value == "same_count_swap"


def test_literal_evidence():
    app = open_app().radio[0].set_value("Local upload").run()
    for widget, raw in zip(
        app.file_uploader, [SRC, SRC.replace(b"52000", b"<script>")], strict=True
    ):
        widget.set_value(("data.csv", raw, "text/csv"))
    app.run()
    with patch("verifier.verify", return_value=[("changed", "002")]):
        app.button[0].click().run()
    assert any("<script>" in x.value for x in app.text)
    assert not any("<script>" in x.value for x in app.markdown)
    assert (
        json.loads(app.session_state.payload)["findings"][0]["differences"][0]["observed"]
        == "<script>"
    )


def test_swap_evidence_then_reset():
    with patch("verifier.verify", return_value=[("missing", "003"), ("extra", "005")]):
        app = open_app().button[0].click().run()
    assert app.error and app.download_button
    assert any("MISSING" in t.value and "003" in t.value for t in app.text)
    assert any("EXTRA" in t.value and "005" in t.value for t in app.text)
    app.button[1].click().run()
    assert not app.download_button and not app.error


def test_real_sample_reports():
    """Use the installed participant function, including its pending state."""
    import streamlit as st

    from veriagent.run import run

    app = open_app()
    for case in app.selectbox[0].options:
        app.selectbox[0].select(case).run()
        assert not app.download_button
        with patch.object(st, "download_button", wraps=st.download_button) as download:
            app.button[0].click().run()
        expected = run(
            SRC, (ROOT / "cases" / f"{case}.csv").read_bytes(), mode="synthetic_sample"
        )
        assert download.call_args.args[1] == expected.export()
        assert json.loads(app.session_state.payload)["verdict"] == expected.verdict
        assert not app.exception
