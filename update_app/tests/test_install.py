"""Kiểm thử trình cài lần đầu (updater/install.py): máy trống, cài đè, chữ ký sai, bản hỏng, chọn nguồn."""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

import pytest

import publish as publisher
from conftest import APP, EXE
from updater import apply as applying, install as installing, signing
from updater.config import UpdateConfig
from updater.errors import BusyError, UpdateError, VerificationError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "update_server"))


def _config(env, **overrides) -> UpdateConfig:
    values = {"server": str(env.releases), "app_name": APP, "current_version": "0", "exe_name": EXE,
              "public_key": env.public_key, **overrides}
    return UpdateConfig(**values)


def _install(env, target, **overrides):
    config = _config(env, **overrides)
    return installing.install(config, target, installing.choose_source("", env.tmp, config))


def test_installs_on_a_clean_machine(env):
    env.publish("1.0.1", {EXE: "v2", "data/a.txt": "a"})
    target = env.tmp / "Máy mới" / APP
    assert _install(env, target).version == "1.0.1"
    assert (target / EXE).read_text(encoding="utf-8") == "v2"
    installed = installing.load_config(target)
    assert (installed.current_version, installed.public_key) == ("1.0.1", env.public_key)
    # Không có "bản trước": lệnh rollback không được phép xóa sạch phần mềm vừa cài
    assert not (target / ".updates" / "previous").exists()


def test_reinstall_repairs_same_version_even_if_marked_bad(env):
    env.publish("1.0.0", {EXE: "bản tốt"})
    env.write_files(env.install, {".updates/bad_versions.json": '["1.0.0"]'})
    _install(env, env.install)
    assert env.read(EXE) == "bản tốt"


def test_wrong_signature_installs_nothing(env):
    env.publish("1.0.1", {EXE: "v2"})
    target = env.tmp / "moi"
    with pytest.raises(VerificationError):
        _install(env, target, public_key=signing.generate_keypair()[1])
    assert not target.exists()


def test_broken_build_leaves_machine_as_before(env, monkeypatch):
    monkeypatch.setattr(publisher, "self_test_build", lambda _exe: None)
    env.publish("1.0.1", {EXE: "hỏng", "moi.txt": "x"}, self_test=True)
    monkeypatch.setattr(applying, "run_self_test", lambda _ctx: False)
    with pytest.raises(UpdateError, match="không chạy được"):
        _install(env, env.install)                  # Cài đè: tệp cũ được trả lại
    assert (env.read(EXE), env.installed_version()) == ("v1", "1.0.0")
    assert not (env.install / "moi.txt").exists()
    with pytest.raises(UpdateError, match="không chạy được"):
        _install(env, env.tmp / "moi")              # Máy trống: không để lại gì
    assert not (env.tmp / "moi").exists()


@pytest.mark.skipif(os.name != "nt", reason="Chỉ Windows khóa tệp đang mở")
def test_running_app_is_reported_and_untouched(env, monkeypatch):
    env.publish("1.0.1", {EXE: "v2"})

    def locked(path, mode="r", *args, **kwargs):
        if Path(path).name == EXE and mode == "r+b":
            raise PermissionError(13, "đang chạy")
        return open(path, mode, *args, **kwargs)
    monkeypatch.setattr(installing, "open", locked, raising=False)
    with pytest.raises(BusyError, match="đang chạy"):
        _install(env, env.install)
    assert env.read(EXE) == "v1"


def test_empty_release_folder_is_reported(env):
    env.releases.mkdir()
    with pytest.raises(UpdateError):
        _install(env, env.tmp / "moi")


def test_source_priority(env):
    config = _config(env, server="http://may-chu:3838")
    assert installing.choose_source("X:/khac", env.tmp, config) == "X:/khac"
    assert installing.choose_source("", env.tmp, config) == f"http://may-chu:3838/{APP}"
    (env.tmp / "latest.json").write_text("{}", encoding="utf-8")
    assert installing.choose_source("", env.tmp, config) == str(env.tmp)


def test_install_over_http_from_update_server(env):
    """Trình cài đặt và Updater tải được từ update_server/server.py (cả tên có dấu cách)."""
    from server import UpdateServer  # pylint: disable=import-outside-toplevel
    env.publish("1.0.1", {EXE: "v2"})
    with UpdateServer("127.0.0.1", 0, env.releases) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            address = f"http://127.0.0.1:{server.server_port}"
            assert _install(env, env.tmp / "moi", server=address).version == "1.0.1"
        finally:
            server.shutdown()
    assert (env.tmp / "moi" / EXE).read_text(encoding="utf-8") == "v2"


@pytest.mark.skipif(os.name != "nt", reason="Lối tắt .lnk chỉ có trên Windows")
def test_shortcut_with_vietnamese_path(tmp_path):
    pythoncom = pytest.importorskip("pythoncom")
    shell = pytest.importorskip("win32com.shell.shell")
    target = tmp_path / "Nguyễn Đức" / EXE
    env_link = tmp_path / "Phần mềm.lnk"
    target.parent.mkdir()
    target.write_text("x", encoding="utf-8")
    installing.create_shortcut(env_link, target)
    item = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                      shell.IID_IShellLink)
    item.QueryInterface(pythoncom.IID_IPersistFile).Load(str(env_link))
    assert Path(item.GetPath(0)[0]) == target
    assert Path(item.GetWorkingDirectory()) == target.parent
