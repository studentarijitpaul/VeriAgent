import json
from pathlib import Path

from veriagent.__main__ import main

ROOT = Path(__file__).resolve().parents[1] / "examples"


def test_cli(tmp_path, capsys):
    snap = tmp_path / "checkpoint.json"
    args = [str(ROOT / "release.txt"), "--prompt"]
    assert main(args) == 2
    draft = json.loads(capsys.readouterr().out)
    assert draft["status"] == "AWAITING_APPROVAL"
    args += ["--approve", draft["contract_sha256"]]
    one = [
        *args,
        "--state",
        "INTERRUPTED",
        "--input",
        f"text={ROOT / 'notes.txt'}",
        "--save",
        str(snap),
    ]
    assert main(one) == 2
    assert json.loads(capsys.readouterr().out)["verdict"] == "PARTIAL"
    two = [
        *args,
        "--resume",
        str(snap),
        "--input",
        f"json={ROOT / 'response.json'}",
        "--state",
        "COMPLETED",
    ]
    assert main(two) == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "PASS"
    original = snap.read_bytes()
    assert main(one) == 3
    assert snap.read_bytes() == original
    assert main([*two, "--input", f"text={ROOT / 'response.json'}"]) == 1
    assert main([*two, "--input", f"json={ROOT / 'notes.txt'}"]) == 2


def test_prompt_status(tmp_path, capsys):
    file = tmp_path / "task.txt"
    for phrase, status in [
        ("Do stuff", "NEEDS_CLARIFICATION"),
        ("Use 9 to 2 words", "INVALID_REQUEST"),
    ]:
        file.write_text(phrase)
        assert main([str(file), "--prompt"]) == 2
        assert json.loads(capsys.readouterr().out)["status"] == status
