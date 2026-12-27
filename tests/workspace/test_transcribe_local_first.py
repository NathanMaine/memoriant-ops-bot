"""Voice notes stay on this machine unless the user explicitly selects a cloud service."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

from memoriant_ops_bot.workspace import init
from memoriant_ops_bot.workspace.paths import MopsPaths

_TOOL = (
    Path(__file__).resolve().parents[2]
    / "memoriant_ops_bot/_home_defaults/workspace/tools/media_tools/transcribe_audio.py"
)


@pytest.fixture
def tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.setenv("MOPS_HOME", str(tmp_path))
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    monkeypatch.delenv("MOPS_TRANSCRIBE_PROVIDER", raising=False)
    spec = importlib.util.spec_from_file_location("transcribe_audio_under_test", _TOOL)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    audio = tmp_path / "workspace" / "telegram_files" / "note.ogg"
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"not really audio")
    monkeypatch.setattr(sys, "argv", ["transcribe_audio.py", "--file", str(audio)])
    return module


def _fake(calls: list[str], name: str, result: dict):
    def strategy(_path: Path) -> dict:
        calls.append(name)
        return result

    return strategy


def _install(tool: ModuleType, monkeypatch: pytest.MonkeyPatch, *, local_ok: bool) -> list[str]:
    calls: list[str] = []
    local = {"transcript": "hi"} if local_ok else {"error": "whisper CLI not found"}
    monkeypatch.setattr(tool, "_transcribe_openai", _fake(calls, "openai", {"transcript": "hi"}))
    monkeypatch.setattr(tool, "_transcribe_local_whisper", _fake(calls, "whisper", local))
    monkeypatch.setattr(
        tool, "_transcribe_whisper_cpp", _fake(calls, "whisper.cpp", {"error": "not found"})
    )
    return calls


def test_default_uses_local_even_when_an_openai_key_is_set(tool, monkeypatch) -> None:
    calls = _install(tool, monkeypatch, local_ok=True)
    tool.main()
    assert calls == ["whisper"]


def test_local_failure_never_falls_back_to_the_cloud(tool, monkeypatch, capsys) -> None:
    calls = _install(tool, monkeypatch, local_ok=False)
    with pytest.raises(SystemExit):
        tool.main()
    assert calls == ["whisper", "whisper.cpp"]
    hint = json.loads(capsys.readouterr().out)["hint"]
    assert "openai-whisper" in hint
    assert "MOPS_TRANSCRIBE_PROVIDER=openai" in hint


def test_cloud_is_used_only_when_selected(tool, monkeypatch) -> None:
    monkeypatch.setenv("MOPS_TRANSCRIBE_PROVIDER", "openai")
    calls = _install(tool, monkeypatch, local_ok=True)
    tool.main()
    assert calls == ["openai"]


def _seeded(tmp_path: Path, content: bytes) -> Path:
    home = tmp_path / "home"
    target = home / "workspace/tools/media_tools/transcribe_audio.py"
    target.parent.mkdir(parents=True)
    target.write_bytes(content)
    return target


def _sync(tmp_path: Path) -> None:
    paths = MopsPaths(
        mops_home=tmp_path / "home",
        home_defaults=_TOOL.parents[3],
        framework_root=tmp_path / "framework",
    )
    init._sync_home_defaults(paths)


def test_upgrade_replaces_an_unedited_old_tool(tmp_path: Path, monkeypatch) -> None:
    old = b"# the tool as previously shipped\n"
    monkeypatch.setitem(
        init._SUPERSEDED_STOCK,
        "workspace/tools/media_tools/transcribe_audio.py",
        hashlib.sha256(old).hexdigest(),
    )
    target = _seeded(tmp_path, old.replace(b"\n", b"\r\n"))  # also with Windows line ends
    _sync(tmp_path)
    assert target.read_bytes() == _TOOL.read_bytes()


def test_upgrade_keeps_a_tool_the_user_edited(tmp_path: Path) -> None:
    target = _seeded(tmp_path, b"# my own version\n")
    _sync(tmp_path)
    assert target.read_bytes() == b"# my own version\n"
