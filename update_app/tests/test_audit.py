"""Kiểm thử tools/audit.py và việc publish.py từ chối bản build chứa bí mật."""
from __future__ import annotations

import json

import pytest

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


def test_secret_values_inside_json_are_blocked(tmp_path):
    _write(tmp_path, "data/settings.json", json.dumps({"db": {"server": "x", "password": "p"}}))
    _write(tmp_path, "data/empty.json", json.dumps({"password": ""}))
    errors, _warnings = audit_build(tmp_path)
    assert errors == ["data/settings.json: có giá trị bí mật ở 'db.password'"]


def test_publish_refuses_build_with_secrets(env):
    with pytest.raises(SystemExit, match="DỪNG PHÁT HÀNH"):
        env.publish("1.0.1", {EXE: "v2", "data/db_provision.json": '{"password": "x"}'})
    assert not (env.releases / "TestApp" / "latest.json").exists()
