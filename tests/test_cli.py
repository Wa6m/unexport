import json
from pathlib import Path

from unexport.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_list(capsys):
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert "whatsapp" in out and "chatgpt" in out


def test_detect_command(capsys):
    assert main(["detect", str(FIXTURES / "chatgpt")]) == 0
    assert "chatgpt" in capsys.readouterr().out


def test_convert_command(tmp_path, capsys):
    out = tmp_path / "out"
    assert main(["convert", str(FIXTURES / "whatsapp"), "-o", str(out)]) == 0
    assert list((out / "whatsapp").glob("*.md"))
    assert (out / "README.md").exists()
    assert (out / "manifest.jsonl").exists()
    assert "Wrote 1 files" in capsys.readouterr().out


def test_convert_text_is_default(tmp_path, capsys):
    args = ["convert", str(FIXTURES / "whatsapp"), "-o", str(tmp_path)]
    assert main(args) == 0
    default = capsys.readouterr().out
    assert main([*args, "--format", "text"]) == 0
    assert capsys.readouterr().out == default


def test_convert_json(tmp_path, capsys):
    out = tmp_path / "out"
    assert main(["convert", str(FIXTURES / "chatgpt"), "-o", str(out), "--format", "json"]) == 0
    result = json.loads(capsys.readouterr().out)
    manifest = (out / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
    assert result["written"] == len(manifest) == 1
    assert result["out"] == str(out)
    assert result["items"] == [json.loads(line) for line in manifest]
    assert result["items"][0]["source"] == "chatgpt"
    assert (out / result["items"][0]["path"]).is_file()


def test_convert_json_dry_run(tmp_path, capsys):
    out = tmp_path / "out"
    args = ["convert", str(FIXTURES / "telegram"), "-o", str(out), "--dry-run", "--format", "json"]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["written"] == 0
    assert result["items"][0]["source"] == "telegram"
    assert not out.exists()


def test_convert_dry_run(tmp_path, capsys):
    out = tmp_path / "out"
    assert main(["convert", str(FIXTURES / "telegram"), "-o", str(out), "--dry-run"]) == 0
    assert not out.exists()
    assert "1 items would be written" in capsys.readouterr().out


def test_anonymize_command(tmp_path, capsys):
    src = tmp_path / "note.txt"
    src.write_text("contact: bob@example.com", encoding="utf-8")
    dst = tmp_path / "clean.txt"
    assert main(["anonymize", str(src), "-o", str(dst)]) == 0
    assert "bob@example.com" not in dst.read_text(encoding="utf-8")
