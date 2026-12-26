"""Kiểm thử tools/audit.py và việc publish.py từ chối bản build chứa bí mật."""
from __future__ import annotations

import json
import sys

import pytest

import audit as auditing
from audit import audit_build
from conftest import EXE


def _write(base, rel, content):
    path = base / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_clean_build_passes(tmp_path):
    _write(tmp_path, EXE, "exe")
    _write(tmp_path, ".env.example", "DB_PASSWORD=")
    _write(tmp_path, "data/update_information.json", json.dumps({"Update_app": {"public_key": "abc"}}))
    assert audit_build(tmp_path) == ([], [])


@pytest.mark.parametrize("rel", ["data/db_provision.json", "data/backup/scheduler.json", ".env",
                                 "assets/config/google_client_secret.json", "keys/private_key.pem"])
def test_sensitive_file_names_are_blocked(tmp_path, rel):
    _write(tmp_path, rel, "{}")
    errors, _warnings = audit_build(tmp_path)
    assert errors and rel in errors[0]


CERT = "# Tên nhà phát hành\n-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n"
KEY = "-----BEGIN PRIVATE KEY-----\nMC4C\n-----END PRIVATE KEY-----\n"


def test_public_certificates_are_allowed(tmp_path, monkeypatch):
    """requests kéo theo certifi/cacert.pem (chứng chỉ công khai): từng làm mọi lần phát hành bị dừng."""
    _write(tmp_path, EXE, "exe")
    _write(tmp_path, "_internal/certifi/cacert.pem", CERT * 3)
    monkeypatch.setattr(auditing, "_exe_entries", lambda _exe: [("certifi\\cacert.pem", CERT.encode(), "x")])
    assert audit_build(tmp_path) == ([], [])


@pytest.mark.parametrize("content", [KEY, CERT + KEY, CERT + KEY.replace("PRIVATE", "ENCRYPTED PRIVATE"), "", "MC4C",
                                     CERT + "-----BEGIN DH PARAMETERS-----\nMEYC\n-----END DH PARAMETERS-----\n"])
def test_pem_with_anything_but_certificates_is_blocked(tmp_path, monkeypatch, content):
    """Xét nội dung chứ không xét tên: khóa bí mật đội tên certifi/cacert.pem vẫn bị chặn."""
    _write(tmp_path, EXE, "exe")
    _write(tmp_path, "certifi/cacert.pem", content)
    monkeypatch.setattr(auditing, "_exe_entries", lambda _exe: [("certifi/cacert.pem", content.encode(), "x"),
                                                               ("khong_doc_duoc.pem", None, "x"),
                                                               ("server.key", CERT.encode(), "x")])
    errors, _warnings = audit_build(tmp_path)
    assert len(errors) == 4


def test_secret_values_inside_json_are_blocked(tmp_path):
    _write(tmp_path, "data/settings.json", json.dumps({"db": {"server": "x", "password": "p"}}))
    _write(tmp_path, "data/empty.json", json.dumps({"password": ""}))
    errors, _warnings = audit_build(tmp_path)
    assert errors == ["data/settings.json: có giá trị bí mật ở 'db.password'"]


def test_publish_refuses_build_with_secrets(env):
    with pytest.raises(SystemExit, match="DỪNG PHÁT HÀNH"):
        env.publish("1.0.1", {EXE: "v2", "data/db_provision.json": '{"password": "x"}'})
    assert not (env.releases / "TestApp" / "latest.json").exists()


def test_command_line_refuses_a_missing_folder(tmp_path, monkeypatch, capsys):
    """Gõ sai thư mục build thì phải báo lỗi; không được in "Không phát hiện tệp nhạy cảm" như một bản sạch."""
    monkeypatch.setattr(sys, "argv", ["audit.py", str(tmp_path / "khong-co")])
    assert auditing.main() == 2
    output = capsys.readouterr().out
    assert "không thấy thư mục build" in output
    assert "Không phát hiện" not in output

    monkeypatch.setattr(sys, "argv", ["audit.py", str(tmp_path)])
    assert auditing.main() == 0
    assert "Không phát hiện tệp nhạy cảm." in capsys.readouterr().out
