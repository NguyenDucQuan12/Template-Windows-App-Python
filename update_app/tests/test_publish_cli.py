"""Kiểm thử phần dòng lệnh của tools/publish.py: tự tăng phiên bản, hỏi xác nhận, khóa ký, chép Setup.exe."""
from __future__ import annotations

import json
import sys

import pytest

import publish as publisher
from conftest import APP, EXE
from updater import signing


def _run_main(monkeypatch, argv, answers=None):
    """Chạy publisher.main(); `answers` = các câu trả lời gõ từ bàn phím (None: không có bàn phím)."""
    monkeypatch.setattr(sys, "argv", ["publish.py", *argv])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: answers is not None, raising=False)
    replies = iter(answers or [])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(replies))
    return publisher.main()


def _common(env, build_dir="out"):
    """Tham số mà run_publish.py luôn truyền: bản build, nơi phát hành, cấu hình và khóa của môi trường thử."""
    return ["--build-dir", str(env.tmp / build_dir), "--release-root", str(env.releases),
            "--config", str(env.template), "--key", str(env.key_file),
            "--no-updater", "--no-setup", "--no-self-test"]


def _latest(env):
    return json.loads((env.releases / APP / "latest.json").read_text(encoding="utf-8"))


def test_next_version_bumps_last_number_of_latest(env):
    env.publish("1.0.9", {EXE: "v"})
    assert publisher.next_version(env.releases, APP, "0.0.1") == "1.0.10"


def test_next_version_uses_fallback_when_nothing_published(env):
    assert publisher.next_version(env.releases, APP, "0.0.20") == "0.0.21"


def test_next_version_refuses_pre_release(env):
    env.publish("1.1.0b1", {EXE: "v"})
    with pytest.raises(SystemExit):
        publisher.next_version(env.releases, APP, "0.0.1")


def test_main_without_version_bumps_automatically(env, monkeypatch):
    env.write_files(env.tmp / "out", {EXE: "v2"})
    assert _run_main(monkeypatch, _common(env) + ["--notes", "mặc định"]) == 0
    assert _run_main(monkeypatch, _common(env)) == 0
    latest = _latest(env)
    assert latest["version"] == "0.0.2"     # template có current_version 0.0.0 -> 0.0.1 -> 0.0.2
    assert latest["notes"] == ""            # Không có bàn phím thì không hỏi ghi chú


def test_explicit_version_and_notes_are_used(env, monkeypatch):
    env.write_files(env.tmp / "out", {EXE: "v2"})
    assert _run_main(monkeypatch, _common(env) + ["--version", "3.0.0", "--notes", "x", "--force-restart"]) == 0
    latest = _latest(env)
    assert (latest["version"], latest["notes"], latest["force_restart"]) == ("3.0.0", "x", True)


def test_later_argument_wins(env, monkeypatch):
    """run_publish.py nối tham số gõ tay vào SAU tham số sinh từ khối thông số: cái sau phải thắng."""
    env.write_files(env.tmp / "out", {EXE: "v2"})
    argv = _common(env, build_dir="khong-ton-tai") + ["--version", "1.0.0", "--build-dir", str(env.tmp / "out"),
                                                      "--version", "3.0.0"]
    assert _run_main(monkeypatch, argv) == 0
    assert _latest(env)["version"] == "3.0.0"


@pytest.mark.parametrize("missing", ["--build-dir", "--release-root"])
def test_missing_folder_argument_is_reported(env, monkeypatch, missing):
    argv = _common(env)
    index = argv.index(missing)
    del argv[index:index + 2]
    with pytest.raises(SystemExit, match=missing.lstrip("-")):
        _run_main(monkeypatch, argv)


def test_confirm_asks_even_when_version_is_given(env, monkeypatch, capsys):
    """CONFIRM = True trong run_publish.py: luôn in bảng tóm tắt và hỏi, kể cả khi đã ghi rõ số phiên bản."""
    env.write_files(env.tmp / "out", {EXE: "v2"})
    argv = _common(env) + ["--version", "2.0.0", "--notes", "ghi chú", "--force-restart", "--confirm"]
    assert _run_main(monkeypatch, argv, answers=["n"]) == 1
    output = capsys.readouterr().out
    assert "2.0.0" in output and "CÓ (bản vá khẩn)" in output and "Đã hủy" in output
    assert not (env.releases / APP / "latest.json").exists()
    assert _run_main(monkeypatch, argv, answers=["y"]) == 0
    assert _latest(env)["version"] == "2.0.0"


def test_confirm_without_keyboard_refuses_to_publish(env, monkeypatch):
    """CONFIRM = True mà nơi chạy không có bàn phím: dừng lại, không lặng lẽ phát hành."""
    env.write_files(env.tmp / "out", {EXE: "v2"})
    with pytest.raises(SystemExit, match="CONFIRM = True.*không hỏi xác nhận được"):
        _run_main(monkeypatch, _common(env) + ["--version", "2.0.0", "--notes", "x", "--confirm"], answers=None)
    assert not (env.releases / APP / "latest.json").exists()


def test_explicit_version_without_confirm_does_not_ask(env, monkeypatch):
    env.write_files(env.tmp / "out", {EXE: "v2"})
    assert _run_main(monkeypatch, _common(env) + ["--version", "2.0.0", "--notes", "x"], answers=[]) == 0


def test_notes_are_asked_at_the_keyboard(env, monkeypatch):
    env.write_files(env.tmp / "out", {EXE: "v2"})
    assert _run_main(monkeypatch, _common(env), answers=["Sửa lỗi đăng nhập", "y"]) == 0
    assert _latest(env)["notes"] == "Sửa lỗi đăng nhập"


def test_yes_never_asks(env, monkeypatch):
    env.write_files(env.tmp / "out", {EXE: "v2"})
    assert _run_main(monkeypatch, _common(env) + ["--yes", "--confirm"], answers=[]) == 0
    assert _latest(env)["version"] == "0.0.1"


def test_version_not_greater_explains_auto_bump(env, monkeypatch):
    env.write_files(env.tmp / "out", {EXE: "v2"})
    assert _run_main(monkeypatch, _common(env) + ["--version", "1.0.0"]) == 0
    with pytest.raises(SystemExit, match="phải lớn hơn bản đang phát hành 1.0.0.*VERSION"):
        _run_main(monkeypatch, _common(env) + ["--version", "1.0.0"])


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
    with pytest.raises(SystemExit, match="build_exe.py"):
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
