"""
Kiểm thử các tệp "sửa thông số rồi chạy": run_publish.py, run_keygen.py, run_audit.py, build_exe.py.

Mỗi tệp có một khối THÔNG SỐ ở đầu; kiểm thử thay giá trị các thông số đó rồi xem tệp gọi công cụ thật
(tools/*.py) với đúng tham số hay không. Không lần nào gọi PyInstaller hay phát hành thật.
"""
from __future__ import annotations

import os

import pytest

import build_exe
import launcher
import run_audit
import run_keygen
import run_publish


@pytest.fixture
def calls(monkeypatch):
    """Thay call_venv ở mọi tệp bằng hàm ghi lại tham số; trả danh sách các lần gọi."""
    recorded = []

    def fake_call_venv(*args):
        recorded.append(list(args))
        return 0

    for module in (run_publish, run_keygen, run_audit, build_exe):
        monkeypatch.setattr(module, "call_venv", fake_call_venv)
    return recorded


def _set(monkeypatch, module, **values):
    for name, value in values.items():
        assert hasattr(module, name), f"{module.__name__} không có thông số {name}"
        monkeypatch.setattr(module, name, value)


def _under_root(*parts):
    return os.path.normpath(os.path.join(str(launcher.ROOT), *parts))


# ----------------------------------------------------------------------------- run_publish.py

def test_shipped_publish_settings_are_usable():
    """Giá trị đi kèm mẫu phải tạo ra được tham số (kiểu dữ liệu đúng, không để trống mục bắt buộc)."""
    for name in ("VERSION", "BUILD_DIR", "RELEASE_ROOT", "NOTES", "CONFIG_FILE", "KEY_FILE", "UPDATER_EXE", "SETUP_EXE"):
        assert isinstance(getattr(run_publish, name), str), name
    for name in ("FORCE_RESTART", "CONFIRM", "SELF_TEST", "INCLUDE_UPDATER", "COPY_SETUP"):
        assert isinstance(getattr(run_publish, name), bool), name
    assert run_publish.FORCE_RESTART is False, "Mẫu không được để sẵn chế độ bản vá khẩn"
    assert run_publish.CONFIRM is True and run_publish.SELF_TEST is True


def test_publish_defaults_become_arguments(monkeypatch):
    _set(monkeypatch, run_publish, VERSION="", BUILD_DIR="../output", RELEASE_ROOT="D:/releases", NOTES="",
         FORCE_RESTART=False, CONFIRM=True, SELF_TEST=True, INCLUDE_UPDATER=True, COPY_SETUP=True,
         CONFIG_FILE="", KEY_FILE="", UPDATER_EXE="", SETUP_EXE="")
    assert run_publish.build_arguments() == ["--build-dir", _under_root("..", "output"),
                                             "--release-root", os.path.normpath("D:/releases"), "--confirm"]


def test_publish_every_setting_becomes_an_argument(monkeypatch):
    _set(monkeypatch, run_publish, VERSION=" 1.2.0 ", BUILD_DIR="D:/build", RELEASE_ROOT="//MAYCHU/releases",
         NOTES="Sửa lỗi", FORCE_RESTART=True, CONFIRM=False, SELF_TEST=False, INCLUDE_UPDATER=False,
         COPY_SETUP=False, CONFIG_FILE="cau_hinh.json", KEY_FILE="D:/khoa/private_key.pem",
         UPDATER_EXE="dist/U.exe", SETUP_EXE="dist/S.exe")
    assert run_publish.build_arguments() == [
        "--build-dir", os.path.normpath("D:/build"), "--release-root", os.path.normpath("//MAYCHU/releases"),
        "--version", "1.2.0", "--notes", "Sửa lỗi",
        "--config", _under_root("cau_hinh.json"), "--key", os.path.normpath("D:/khoa/private_key.pem"),
        "--updater", _under_root("dist", "U.exe"), "--setup", _under_root("dist", "S.exe"),
        "--force-restart", "--no-self-test", "--no-updater", "--no-setup", "--yes"]


def test_network_share_is_kept_as_unc_path(monkeypatch):
    _set(monkeypatch, run_publish, RELEASE_ROOT="//172.16.1.2/Chung/Releases")
    arguments = run_publish.build_arguments()
    assert arguments[arguments.index("--release-root") + 1] == r"\\172.16.1.2\Chung\Releases"


@pytest.mark.parametrize("name", ["BUILD_DIR", "RELEASE_ROOT"])
def test_publish_requires_folders(monkeypatch, name):
    _set(monkeypatch, run_publish, **{name: "  "})
    with pytest.raises(SystemExit, match=name):
        run_publish.build_arguments()


def test_publish_runs_the_real_tool_and_appends_typed_arguments(monkeypatch, calls):
    _set(monkeypatch, run_publish, VERSION="", RELEASE_ROOT="D:/releases", CONFIRM=True)
    assert run_publish.main(["--version", "9.9.9"]) == 0
    (call,) = calls
    assert call[0] == str(launcher.ROOT / "tools" / "publish.py")
    assert call[-2:] == ["--version", "9.9.9"], "Tham số gõ tay phải đứng sau để thắng khối thông số"
    assert "--confirm" in call


def test_publish_arguments_are_understood_by_the_real_tool(monkeypatch, env):
    """Nối hai đầu: tham số do run_publish.py sinh ra phải phát hành được bằng tools/publish.py thật."""
    import sys

    import publish as publisher
    from conftest import APP, EXE

    env.write_files(env.tmp / "out", {EXE: "v2"})
    _set(monkeypatch, run_publish, VERSION="2.5.0", BUILD_DIR=str(env.tmp / "out"), RELEASE_ROOT=str(env.releases),
         NOTES="từ khối thông số", FORCE_RESTART=True, CONFIRM=False, SELF_TEST=False, INCLUDE_UPDATER=False,
         COPY_SETUP=False, CONFIG_FILE=str(env.template), KEY_FILE=str(env.key_file), UPDATER_EXE="", SETUP_EXE="")
    monkeypatch.setattr(sys, "argv", ["publish.py", *run_publish.build_arguments()])
    assert publisher.main() == 0
    import json
    latest = json.loads((env.releases / APP / "latest.json").read_text(encoding="utf-8"))
    assert (latest["version"], latest["notes"], latest["force_restart"], latest["self_test"]) == \
        ("2.5.0", "từ khối thông số", True, False)


# ----------------------------------------------------------------------------- run_keygen.py

def test_shipped_keygen_settings_are_safe():
    assert run_keygen.USE_PASSPHRASE is True, "Mẫu phải khuyên dùng mật khẩu cho khóa"
    assert run_keygen.OVERWRITE_EXISTING_KEY is False, "Mẫu không bao giờ được để sẵn chế độ ghi đè khóa"
    assert run_keygen.KEY_FILE == ""


@pytest.mark.parametrize("settings, expected", [
    ({"USE_PASSPHRASE": True, "OVERWRITE_EXISTING_KEY": False, "KEY_FILE": ""}, ["--passphrase"]),
    ({"USE_PASSPHRASE": False, "OVERWRITE_EXISTING_KEY": False, "KEY_FILE": ""}, []),
    ({"USE_PASSPHRASE": True, "OVERWRITE_EXISTING_KEY": True, "KEY_FILE": ""}, ["--passphrase", "--force"]),
])
def test_keygen_settings_become_arguments(monkeypatch, settings, expected):
    _set(monkeypatch, run_keygen, **settings)
    assert run_keygen.build_arguments() == expected


def test_keygen_custom_key_file_and_real_tool(monkeypatch, calls):
    _set(monkeypatch, run_keygen, USE_PASSPHRASE=False, OVERWRITE_EXISTING_KEY=False, KEY_FILE="khoa_thu/private_key.pem")
    assert run_keygen.main([]) == 0
    assert calls == [[str(launcher.ROOT / "tools" / "keygen.py"), "--out", _under_root("khoa_thu", "private_key.pem")]]


def test_keygen_arguments_are_understood_by_the_real_tool(monkeypatch, tmp_path):
    import sys

    import keygen

    target = tmp_path / "keys" / "private_key.pem"
    _set(monkeypatch, run_keygen, USE_PASSPHRASE=False, OVERWRITE_EXISTING_KEY=False, KEY_FILE=str(target))
    monkeypatch.setattr(sys, "argv", ["keygen.py", *run_keygen.build_arguments()])
    assert keygen.main() == 0
    assert target.is_file() and (target.parent / "public_key.txt").is_file()
    first = target.read_text(encoding="ascii")
    assert keygen.main() == 1, "Không có OVERWRITE_EXISTING_KEY thì phải từ chối ghi đè"
    assert target.read_text(encoding="ascii") == first
    _set(monkeypatch, run_keygen, OVERWRITE_EXISTING_KEY=True)
    monkeypatch.setattr(sys, "argv", ["keygen.py", *run_keygen.build_arguments()])
    assert keygen.main() == 0
    assert target.read_text(encoding="ascii") != first


def test_keygen_refuses_an_empty_passphrase(monkeypatch, tmp_path, capsys):
    """USE_PASSPHRASE = True mà nhấn Enter hai lần: không được ghi khóa bí mật không mã hóa."""
    import sys

    import keygen

    target = tmp_path / "keys" / "private_key.pem"
    _set(monkeypatch, run_keygen, USE_PASSPHRASE=True, OVERWRITE_EXISTING_KEY=False, KEY_FILE=str(target))
    monkeypatch.setattr(sys, "argv", ["keygen.py", *run_keygen.build_arguments()])
    monkeypatch.setattr(keygen.getpass, "getpass", lambda _prompt="": "")
    assert keygen.main() == 1
    assert "Mật khẩu trống" in capsys.readouterr().out
    assert not target.exists()


def test_keygen_refuses_mismatched_passphrases(monkeypatch, tmp_path, capsys):
    import sys

    import keygen

    target = tmp_path / "keys" / "private_key.pem"
    replies = iter(["mat-khau-1", "mat-khau-2"])
    monkeypatch.setattr(sys, "argv", ["keygen.py", "--passphrase", "--out", str(target)])
    monkeypatch.setattr(keygen.getpass, "getpass", lambda _prompt="": next(replies))
    assert keygen.main() == 1
    assert "không khớp" in capsys.readouterr().out
    assert not target.exists()


# ----------------------------------------------------------------------------- launcher.py

def _run_launcher(monkeypatch, main, *, keyboard=True):
    """Chạy launcher.run(main) như khi nhấp đúp; trả (mã thoát, số lần dừng chờ Enter)."""
    import sys

    waited = []
    monkeypatch.setattr(sys, "argv", ["build_exe.py"])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: keyboard, raising=False)
    monkeypatch.setattr("builtins.input", lambda _prompt="": waited.append(True) or "")
    with pytest.raises(SystemExit) as caught:
        launcher.run(main)
    return caught.value.code, len(waited)


def test_launcher_keeps_the_window_open_after_an_unexpected_error(monkeypatch, capsys):
    """Lỗi chưa lường trước (thiếu tệp, cấu hình sai): in lỗi rồi vẫn chờ Enter, mã thoát 1."""
    def broken(_argv):
        raise FileNotFoundError("thiếu tệp cấu hình")

    assert _run_launcher(monkeypatch, broken) == (1, 1)
    assert "thiếu tệp cấu hình" in capsys.readouterr().err


def test_launcher_prints_exit_messages_and_waits(monkeypatch, capsys):
    def stops(_argv):
        raise SystemExit("Thiếu thông số")

    assert _run_launcher(monkeypatch, stops) == (1, 1)
    assert "Thiếu thông số" in capsys.readouterr().err


def test_launcher_does_not_wait_without_a_keyboard(monkeypatch):
    assert _run_launcher(monkeypatch, lambda _argv: 0, keyboard=False) == (0, 0)


# ----------------------------------------------------------------------------- run_audit.py

def test_audit_passes_build_folder(monkeypatch, calls, tmp_path):
    _set(monkeypatch, run_audit, BUILD_DIR=str(tmp_path))
    assert run_audit.main([]) == 0
    assert calls == [[str(launcher.ROOT / "tools" / "audit.py"), os.path.normpath(str(tmp_path))]]


@pytest.mark.parametrize("value, message", [("", "BUILD_DIR"), ("khong-co-thu-muc-nay", "Không thấy thư mục build")])
def test_audit_explains_bad_build_folder(monkeypatch, calls, value, message):
    _set(monkeypatch, run_audit, BUILD_DIR=value)
    with pytest.raises(SystemExit, match=message):
        run_audit.main([])
    assert not calls


# ----------------------------------------------------------------------------- build_exe.py

@pytest.fixture
def built(monkeypatch):
    """Thay hai hàm đóng gói bằng hàm ghi tên; trả danh sách những gì "đã đóng gói"."""
    done = []
    monkeypatch.setattr(build_exe, "build_updater", lambda: done.append("updater"))
    monkeypatch.setattr(build_exe, "build_setup", lambda: done.append("setup"))
    return done


def test_shipped_build_target_builds_everything():
    assert build_exe.TARGET == "all"


@pytest.mark.parametrize("target, expected", [("all", ["updater", "setup"]), ("updater", ["updater"]),
                                              ("setup", ["setup"])])
def test_build_target_setting_is_used(monkeypatch, built, target, expected):
    _set(monkeypatch, build_exe, TARGET=target)
    assert build_exe.main([]) == 0
    assert built == expected


def test_typed_target_wins_over_setting(monkeypatch, built):
    _set(monkeypatch, build_exe, TARGET="all")
    assert build_exe.main(["setup"]) == 0
    assert built == ["setup"]


def test_invalid_build_target_is_explained(monkeypatch, built):
    _set(monkeypatch, build_exe, TARGET="tat-ca")
    with pytest.raises(SystemExit, match="TARGET"):
        build_exe.main([])
    assert not built
