"""Kiểm thử phần dòng lệnh của tools/publish.py: tự tăng phiên bản, tệp cài đặt, khóa ký, chép Setup.exe."""
from __future__ import annotations

import json
import sys

import pytest

import publish as publisher
from conftest import APP, EXE
from updater import signing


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
            "--no-updater", "--no-setup", "--no-self-test"]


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


def _setup_exe(env, monkeypatch, **overrides):
    """Trình cài đặt giả; cấu hình "đóng sẵn" khớp với `env` trừ các trường trong `overrides`."""
    exe = env.tmp / f"{APP}-Setup.exe"
    exe.write_bytes(b"setup")
    config = {"server": str(env.releases), "app_name": APP, "exe_name": EXE, "public_key": env.public_key}
    monkeypatch.setattr(publisher, "read_setup_config", lambda _exe: {**config, **overrides})
    return exe


def test_publish_copies_setup_next_to_latest(env, monkeypatch):
    exe = _setup_exe(env, monkeypatch)
    env.publish("1.0.1", {EXE: "v2"}, setup_exe=exe)
    env.publish("1.0.2", {EXE: "v3"}, setup_exe=exe)
    assert (env.releases / APP / exe.name).read_bytes() == b"setup"


@pytest.mark.parametrize("field", ["server", "public_key"])
def test_outdated_setup_stops_before_anything_is_released(env, monkeypatch, field):
    exe = _setup_exe(env, monkeypatch, **{field: "cũ"})
    with pytest.raises(SystemExit, match=field):
        env.publish("1.0.1", {EXE: "v2"}, setup_exe=exe)
    assert not (env.releases / APP / "latest.json").exists()
    assert not list((env.releases / APP / "packages").iterdir())


def test_missing_setup_or_key_is_explained(env):
    with pytest.raises(SystemExit, match="build_exe.py setup"):
        env.publish("1.0.1", {EXE: "v2"}, setup_exe=env.tmp / "khong-co.exe")
    env.key_file.unlink()
    with pytest.raises(SystemExit, match="keygen.py"):
        env.publish("1.0.1", {EXE: "v2"})


def test_wrong_passphrase_is_explained(env):
    env.key_file.write_text(signing.generate_keypair("đúng")[0], encoding="ascii")
    with pytest.raises(SystemExit, match="Sai mật khẩu"):
        env.publish("1.0.1", {EXE: "v2"}, passphrase="sai")


def test_warns_when_signing_key_differs_from_config(env, capsys):
    env.publish("1.0.1", {EXE: "v2"})
    assert "CẢNH BÁO" not in capsys.readouterr().out        # Cấu hình chưa ghi khóa nào: không cảnh báo
    config = json.loads(env.template.read_text(encoding="utf-8"))
    config["Update_app"]["public_key"] = signing.generate_keypair()[1]
    env.template.write_text(json.dumps(config), encoding="utf-8")
    env.publish("1.0.2", {EXE: "v3"})
    assert env.public_key in capsys.readouterr().out


def test_latest_json_is_replaced_even_if_a_client_is_reading_it(env, monkeypatch):
    env.publish("1.0.1", {EXE: "v2"})
    latest = env.releases / APP / "latest.json"
    reader = open(latest, "rb")  # pylint: disable=consider-using-with
    # Lần chờ đầu tiên của retry(): máy khách đọc xong và đóng tệp
    monkeypatch.setattr("updater.fsutil.time.sleep", lambda _s: reader.close())
    env.publish("1.0.2", {EXE: "v3"})
    assert json.loads(latest.read_text(encoding="utf-8"))["version"] == "1.0.2"


@pytest.mark.parametrize("passphrase", ["mat-khau", "mật khẩu có dấu ở đây"])
def test_key_passphrase_accepts_vietnamese(passphrase):
    """Thư viện mã hóa chỉ nhận latin-1: trước đây mật khẩu có dấu làm keygen.py dừng giữa chừng."""
    private, public = signing.generate_keypair(passphrase)
    signing.verify(b"du lieu", signing.sign(b"du lieu", private, passphrase), public)
    assert signing.public_key_of(private, passphrase) == public
    with pytest.raises(ValueError):
        signing.sign(b"du lieu", private, passphrase + "x")
