"""Dựng một "máy cài đặt" và "nơi phát hành" giả trong thư mục tạm cho kiểm thử."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from updater import signing  # noqa: E402  pylint: disable=wrong-import-position
from updater.config import load_context  # noqa: E402  pylint: disable=wrong-import-position
import publish as publisher  # noqa: E402  pylint: disable=wrong-import-position

APP = "TestApp"
EXE = "TestApp.exe"


@pytest.fixture(scope="session")
def keypair():
    return signing.generate_keypair()


def _config(version: str, public_key: str, server: str) -> dict:
    return {"Update_app": {"server": server, "app_name": APP, "current_version": version,
                           "exe_name": EXE, "public_key": public_key}}


class Env:
    """Môi trường kiểm thử: install_dir, release_root, khóa và các hàm tiện ích."""

    def __init__(self, tmp: Path, keypair):
        self.tmp = tmp
        self.private_pem, self.public_key = keypair
        self.install = tmp / "install"
        self.releases = tmp / "releases"
        self.key_file = tmp / "private_key.pem"
        self.key_file.write_text(self.private_pem, encoding="ascii")
        self.template = tmp / "template.json"
        self.template.write_text(json.dumps(_config("0.0.0", "", str(self.releases))), encoding="utf-8")
        # Máy người dùng đang cài bản 1.0.0
        self.write_files(self.install, {EXE: "v1", "data/readme.txt": "old"})
        self.write_config("1.0.0")

    @staticmethod
    def write_files(base: Path, files: dict) -> None:
        for rel, content in files.items():
            path = base / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    def write_config(self, version: str, **overrides) -> None:
        config = _config(version, self.public_key, str(self.releases))
        config["Update_app"].update(overrides)
        path = self.install / "data" / "update_information.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(config), encoding="utf-8")

    def context(self):
        return load_context(self.install)

    def publish(self, version: str, files: dict, **kwargs) -> dict:
        build = self.tmp / f"build-{version}"
        self.write_files(build, files)
        return publisher.publish(version=version, build_dir=build, release_root=self.releases,
                                 config_path=self.template, key_path=self.key_file,
                                 updater_exe=None, **kwargs)

    def read(self, rel: str) -> str:
        return (self.install / rel).read_text(encoding="utf-8")

    def installed_version(self) -> str:
        return json.loads(self.read("data/update_information.json"))["Update_app"]["current_version"]


@pytest.fixture
def env(tmp_path, keypair, monkeypatch):
    # Thử lại nhanh để kiểm thử lỗi khóa tệp không phải chờ lâu
    monkeypatch.setattr("updater.fsutil.time.sleep", lambda _s: None)
    return Env(tmp_path, keypair)
