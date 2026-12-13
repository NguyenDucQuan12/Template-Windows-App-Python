"""Kiểm thử luồng cập nhật: tải ngầm, cài, khôi phục, chống giả mạo."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import zipfile

import pytest

from conftest import APP, EXE, ROOT
from updater import apply as applying, signing, stage as staging
from updater.errors import UpdateError, VerificationError

NEW_FILES = {EXE: "v2", "data/readme.txt": "new", "lib/extra.dll": "added"}


# ---------------------------------------------------------------- chữ ký
def test_signature_roundtrip(keypair):
    private_pem, public_key = keypair
    sig = signing.sign(b"hello", private_pem)
    signing.verify(b"hello", sig, public_key)
    with pytest.raises(VerificationError):
        signing.verify(b"hell0", sig, public_key)


# ---------------------------------------------------------------- luồng chuẩn
def test_stage_then_apply_installs_new_version(env):
    env.publish("1.0.1", NEW_FILES, notes="ghi chú")
    manifest = staging.stage(env.context())
    assert manifest.version == "1.0.1"
    staged = staging.read_staged(env.context())
    assert staged["version"] == "1.0.1" and staged["attempts"] == 0
    # Bản đang chạy chưa bị đụng tới
    assert env.read(EXE) == "v1"

    assert applying.apply_staged(env.context()) == "applied"
    assert env.read(EXE) == "v2"
    assert env.read("lib/extra.dll") == "added"
    assert env.installed_version() == "1.0.1"
    assert staging.read_staged(env.context()) is None
    assert (env.context().previous_dir / "journal.json").exists()
    # Gói mới mang theo khóa công khai đúng
    assert json.loads(env.read("data/update_information.json"))["Update_app"]["public_key"] == env.public_key


def test_stage_skips_when_up_to_date(env):
    env.publish("1.0.0", NEW_FILES)
    assert staging.stage(env.context()) is None
    assert applying.apply_staged(env.context()) == "nothing"


def test_stage_is_idempotent(env):
    env.publish("1.0.1", NEW_FILES)
    staging.stage(env.context())
    package = env.context().packages_dir / f"{APP}-1.0.1.zip"
    mtime = package.stat().st_mtime_ns
    staging.stage(env.context())
    assert package.stat().st_mtime_ns == mtime     # Không tải lại


def test_rollback_restores_previous_version(env):
    env.publish("1.0.1", NEW_FILES)
    staging.stage(env.context())
    applying.apply_staged(env.context())
    applying.rollback(env.context())
    assert env.read(EXE) == "v1"
    assert env.read("data/readme.txt") == "old"
    assert not (env.install / "lib" / "extra.dll").exists()
    assert env.installed_version() == "1.0.0"


# ---------------------------------------------------------------- chống giả mạo
def test_tampered_package_is_rejected(env):
    env.publish("1.0.1", NEW_FILES)
    package = env.releases / APP / "packages" / f"{APP}-1.0.1.zip"
    data = bytearray(package.read_bytes())
    data[-10] ^= 0xFF
    package.write_bytes(bytes(data))
    with pytest.raises(VerificationError):
        staging.stage(env.context())
    assert staging.read_staged(env.context()) is None


def test_tampered_manifest_is_rejected(env):
    env.publish("1.0.1", NEW_FILES)
    latest = env.releases / APP / "latest.json"
    latest.write_bytes(latest.read_bytes().replace(b"1.0.1", b"9.9.9", 1))
    with pytest.raises(VerificationError):
        staging.stage(env.context())


def test_wrong_public_key_is_rejected(env):
    env.publish("1.0.1", NEW_FILES)
    _other_private, other_public = signing.generate_keypair()
    env.write_config("1.0.0", public_key=other_public)
    with pytest.raises(VerificationError):
        staging.stage(env.context())


def test_unsigned_is_refused_by_default(env):
    env.publish("1.0.1", NEW_FILES)
    env.write_config("1.0.0", public_key="")
    with pytest.raises(VerificationError, match="public_key"):
        staging.stage(env.context())


def test_package_modified_after_staging_is_rejected(env):
    env.publish("1.0.1", NEW_FILES)
    staging.stage(env.context())
    package = env.context().packages_dir / f"{APP}-1.0.1.zip"
    package.write_bytes(package.read_bytes() + b"x")
    with pytest.raises(UpdateError):
        applying.apply_staged(env.context())
    assert env.read(EXE) == "v1"
    assert staging.read_staged(env.context()) is None


def test_zip_slip_is_blocked(tmp_path):
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as archive:
        archive.writestr("../outside.txt", "x")
    with pytest.raises(VerificationError):
        applying.extract_package(evil, tmp_path / "out")
    assert not (tmp_path / "outside.txt").exists()


# ---------------------------------------------------------------- lỗi giữa chừng
def test_locked_file_rolls_back_and_counts_attempt(env, monkeypatch):
    env.publish("1.0.1", NEW_FILES)
    staging.stage(env.context())
    real_replace = os.replace

    def locked(src, dst):
        if str(src).endswith("extra.dll"):
            raise PermissionError("đang bị khóa")
        return real_replace(src, dst)

    monkeypatch.setattr(applying.os, "replace", locked)
    with pytest.raises(UpdateError):
        applying.apply_staged(env.context())
    monkeypatch.setattr(applying.os, "replace", real_replace)

    assert env.read(EXE) == "v1"
    assert env.read("data/readme.txt") == "old"
    assert env.installed_version() == "1.0.0"
    assert staging.read_staged(env.context())["attempts"] == 1


def test_gives_up_after_max_attempts(env, monkeypatch):
    env.publish("1.0.1", NEW_FILES)
    staging.stage(env.context())
    monkeypatch.setattr(applying, "_swap", lambda *a: (_ for _ in ()).throw(OSError("khóa")))
    for _ in range(staging.MAX_APPLY_ATTEMPTS):
        with pytest.raises(UpdateError):
            applying.apply_staged(env.context())
    assert staging.read_staged(env.context()) is None
    assert "1.0.1" in staging.bad_versions(env.context())


class _PowerCut(BaseException):
    """Giả lập mất điện: không khối except Exception nào bắt được."""


def test_power_cut_mid_swap_is_recovered_next_run(env, monkeypatch):
    env.publish("1.0.1", NEW_FILES)
    staging.stage(env.context())
    real_replace = os.replace
    calls = {"n": 0}

    def cut(src, dst):
        calls["n"] += 1
        if calls["n"] == 4:
            raise _PowerCut()
        return real_replace(src, dst)

    monkeypatch.setattr(applying.os, "replace", cut)
    with pytest.raises(_PowerCut):
        applying.apply_staged(env.context())
    monkeypatch.setattr(applying.os, "replace", real_replace)

    # Lần chạy sau: tự khôi phục, rồi cài lại thành công
    applying.recover_interrupted(env.context())
    assert env.read(EXE) == "v1" and env.installed_version() == "1.0.0"
    assert applying.apply_staged(env.context()) == "applied"
    assert env.read(EXE) == "v2"


def test_new_version_crashing_is_rolled_back(env, monkeypatch):
    env.publish("1.0.1", NEW_FILES)
    staging.stage(env.context())
    launched = []

    def fake_launch(_ctx, args):
        launched.append(list(args))
        code = 3 if len(launched) == 1 else 0     # Bản mới chết ngay, bản cũ chạy bình thường
        return subprocess.Popen([sys.executable, "-c", f"raise SystemExit({code})"])

    monkeypatch.setattr(applying, "launch_app", fake_launch)
    result = applying.apply_staged(env.context(), relaunch_args=["--x"], health_seconds=10)
    assert result == "rolled_back"
    assert env.read(EXE) == "v1" and env.installed_version() == "1.0.0"
    assert "1.0.1" in staging.bad_versions(env.context())
    assert len(launched) == 2
    # Bản lỗi không được tải lại
    assert staging.stage(env.context()) is None


# ---------------------------------------------------------------- chạy thử bản mới
def _publish_with_self_test(env, monkeypatch, version="1.0.1"):
    """Phát hành có bật self_test (bỏ qua bước chạy thử trên máy phát hành vì exe là giả)."""
    import publish as publisher  # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(publisher, "self_test_build", lambda _exe: None)
    return env.publish(version, NEW_FILES, self_test=True)


def test_self_test_pass_keeps_new_version(env, monkeypatch):
    manifest = _publish_with_self_test(env, monkeypatch)
    assert manifest["self_test"] is True
    staging.stage(env.context())
    calls = []
    monkeypatch.setattr(applying, "run_self_test", lambda ctx: calls.append(ctx.exe_path) or True)
    assert applying.apply_staged(env.context()) == "applied"
    assert calls and env.read(EXE) == "v2"


def test_self_test_fail_restores_old_version_and_marks_bad(env, monkeypatch):
    _publish_with_self_test(env, monkeypatch)
    staging.stage(env.context())
    # Lúc chạy thử, tệp mới đã nằm đúng chỗ
    monkeypatch.setattr(applying, "run_self_test", lambda ctx: (ctx.exe_path.read_text("utf-8") == "v2") and False)
    with pytest.raises(UpdateError):
        applying.apply_staged(env.context())
    assert env.read(EXE) == "v1" and env.installed_version() == "1.0.0"
    assert not (env.install / "lib" / "extra.dll").exists()
    assert "1.0.1" in staging.bad_versions(env.context())
    assert staging.read_staged(env.context()) is None
    assert staging.stage(env.context()) is None     # Không tải lại bản hỏng


def test_self_test_not_run_when_manifest_does_not_ask(env, monkeypatch):
    env.publish("1.0.1", NEW_FILES)
    staging.stage(env.context())
    monkeypatch.setattr(applying, "run_self_test", lambda _ctx: pytest.fail("không được chạy thử"))
    assert applying.apply_staged(env.context()) == "applied"


def test_run_self_test_reads_exit_code(env, monkeypatch):
    ctx = env.context()
    results = [0, 3, subprocess.TimeoutExpired("x", 1)]
    commands = []

    def fake_run(command, **_kwargs):
        commands.append(command)
        outcome = results.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return subprocess.CompletedProcess(command, outcome)

    monkeypatch.setattr(applying.subprocess, "run", fake_run)
    assert applying.run_self_test(ctx) is True
    assert applying.run_self_test(ctx) is False      # mã thoát khác 0
    assert applying.run_self_test(ctx) is False      # quá thời gian
    assert commands[0] == [str(ctx.exe_path), applying.SELF_TEST_FLAG]


# ---------------------------------------------------------------- dòng lệnh
def _cli(env, *args):
    return subprocess.run([sys.executable, "-m", "updater", "--install-dir", str(env.install), *args],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120, check=False)


def test_cli_stage_apply_status(env):
    env.publish("1.0.1", NEW_FILES)
    assert _cli(env, "stage").returncode == 10
    status = json.loads(_cli(env, "status").stdout)
    assert status["staged"]["version"] == "1.0.1"
    result = _cli(env, "apply", "--wait-pid", "999999")
    assert result.returncode == 10, result.stderr
    assert env.read(EXE) == "v2"
    assert _cli(env, "stage").returncode == 0


def test_cli_missing_config_returns_config_error(tmp_path):
    result = subprocess.run([sys.executable, "-m", "updater", "--install-dir", str(tmp_path), "stage"],
                            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
    assert result.returncode == 2
