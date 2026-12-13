"""Kiểm thử phần dòng lệnh của tools/publish.py: tự tăng phiên bản, tệp cài đặt, chép install.ps1/install.cmd."""
from __future__ import annotations

import json
import sys

import pytest

import publish as publisher
from conftest import APP, EXE


def _run_main(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["publish.py", *argv])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    return publisher.main()


def _settings(env, **values):
    path = env.tmp / "publish_settings.json"
    path.write_text(json.dumps(values), encoding="utf-8")
    return path


def _common(env, settings):
    return ["--settings", str(settings), "--config", str(env.template), "--key", str(env.key_file),
            "--no-updater", "--no-self-test"]


def test_next_version_bumps_last_number_of_latest(env):
    env.publish("1.0.9", {EXE: "v"})
    assert publisher.next_version(env.releases, APP, "0.0.1") == "1.0.10"


def test_next_version_uses_fallback_when_nothing_published(env):
    assert publisher.next_version(env.releases, APP, "0.0.20") == "0.0.21"


def test_next_version_refuses_pre_release(env):
    env.publish("1.1.0b1", {EXE: "v"})
    with pytest.raises(SystemExit):
        publisher.next_version(env.releases, APP, "0.0.1")


def test_main_without_arguments_uses_settings_and_auto_version(env, monkeypatch):
    env.write_files(env.tmp / "out", {EXE: "v2"})
    settings = _settings(env, build_dir="out", release_root="releases", notes="mặc định")
    assert _run_main(monkeypatch, _common(env, settings)) == 0
    assert _run_main(monkeypatch, _common(env, settings)) == 0
    latest = json.loads((env.releases / APP / "latest.json").read_text(encoding="utf-8"))
    assert latest["version"] == "0.0.2"     # template có current_version 0.0.0 -> 0.0.1 -> 0.0.2
    assert latest["notes"] == "mặc định"


def test_command_line_wins_over_settings(env, monkeypatch):
    env.write_files(env.tmp / "out", {EXE: "v2"})
    settings = _settings(env, build_dir="khong-ton-tai", release_root="releases")
    argv = _common(env, settings) + ["--build-dir", str(env.tmp / "out"), "--version", "3.0.0", "--notes", "x"]
    assert _run_main(monkeypatch, argv) == 0
    latest = json.loads((env.releases / APP / "latest.json").read_text(encoding="utf-8"))
    assert (latest["version"], latest["notes"]) == ("3.0.0", "x")


def test_missing_release_root_is_reported(env, monkeypatch):
    settings = _settings(env, build_dir="out", release_root="")
    with pytest.raises(SystemExit, match="release-root"):
        _run_main(monkeypatch, _common(env, settings))


def test_installer_gets_default_source_and_cmd(env):
    env.releases.mkdir(parents=True, exist_ok=True)
    publisher.write_installer(env.releases, r"\\server\it's\DucQuan")
    script = (env.releases / "install.ps1").read_bytes()
    assert script.startswith(b"\xef\xbb\xbf")                 # BOM cho PowerShell 5.1
    text = script.decode("utf-8-sig")
    assert "$DefaultSource = '\\\\server\\it''s\\DucQuan'" in text
    assert publisher.INSTALL_SOURCE_LINE not in text
    cmd = (env.releases / "install.cmd").read_bytes()
    assert b"\r\n" in cmd and b"install.ps1" in cmd


def test_publish_copies_installer_with_server_source(env):
    env.publish("1.0.1", {EXE: "v2"})
    text = (env.releases / APP / "install.ps1").read_text(encoding="utf-8-sig")
    assert f"$DefaultSource = '{env.releases / APP}'" in text
    assert (env.releases / APP / "install.cmd").is_file()


def test_source_install_ps1_keeps_placeholder():
    """publish.py tìm đúng dòng này để thay - đổi nó thì phải đổi cả INSTALL_SOURCE_LINE."""
    text = (publisher.ROOT / "tools" / "install.ps1").read_text(encoding="utf-8-sig")
    assert text.count(publisher.INSTALL_SOURCE_LINE) == 1
