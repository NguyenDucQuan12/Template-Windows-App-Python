"""
Kiểm thử máy chủ cập nhật (update_server/server.py) qua HTTP thật trên 127.0.0.1, cổng ngẫu nhiên.

Chạy:  python -m unittest tests.test_update_server -v
"""
import http.client
import importlib.util
import json
import logging
import os
import tempfile
import threading
import unittest
from pathlib import Path

SERVER_FILE = Path(__file__).resolve().parents[1] / "update_server" / "server.py"
_spec = importlib.util.spec_from_file_location("update_server_module", SERVER_FILE)
server_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(server_module)


class UpdateServerTests(unittest.TestCase):
    """Tải được đúng những gì publish.py tạo ra, và không gì khác."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name, "releases")
        app = self.root / "DucQuan"
        (app / "packages").mkdir(parents=True)
        manifest = {"app_name": "DucQuan", "version": "1.2.3", "notes": "<b>Sửa lỗi</b>"}
        (app / "latest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (app / "latest.json.sig").write_text("chuky", encoding="utf-8")
        (app / "packages" / "DucQuan-1.2.3.zip").write_bytes(b"goi" * 1000)
        (app / "DucQuan-Setup.exe").write_bytes(b"MZ")
        (app / "private_key.pem").write_text("BI MAT", encoding="utf-8")
        (app / ".an.json").write_text("{}", encoding="utf-8")
        (self.root / "goc.json").write_text("{}", encoding="utf-8")
        Path(folder.name, "ngoai.json").write_text("BI MAT", encoding="utf-8")
        logging.getLogger("update_server").addHandler(logging.NullHandler())
        self.server = server_module.UpdateServer("127.0.0.1", 0, self.root)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, path, method="GET"):
        """Gửi nguyên văn `path` (http.client không tự rút gọn '..')."""
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request(method, path)
        response = connection.getresponse()
        return response, response.read()

    def test_serves_release_files(self):
        for path, body in (("/DucQuan/latest.json.sig", b"chuky"),
                           ("/DucQuan/packages/DucQuan-1.2.3.zip", b"goi" * 1000),
                           ("/DucQuan/DucQuan-Setup.exe", b"MZ")):
            response, data = self.request(path)
            self.assertEqual((response.status, data), (200, body), path)
            self.assertEqual(response.getheader("Cache-Control"), "no-cache")
        response, data = self.request("/DucQuan/packages/DucQuan-1.2.3.zip", "HEAD")
        self.assertEqual((response.status, data, response.getheader("Content-Length")), (200, b"", "3000"))

    def test_hides_everything_else(self):
        for path in ("/DucQuan/private_key.pem", "/DucQuan/.an.json", "/goc.json", "/DucQuan/", "/DucQuan",
                     "/DucQuan/../../ngoai.json", "/DucQuan/%2e%2e/%2e%2e/ngoai.json",
                     "/DucQuan/..%5C..%5Cngoai.json", "/DucQuan/latest.json::$DATA", "/DucQuan/latest.json.",
                     "/C:/Windows/x.json", "//DucQuan/khong-co.json", "/DucQuan/NUL.json", "/DucQuan/a%00.json"):
            response, data = self.request(path)
            self.assertEqual(response.status, 404, path)
            self.assertNotIn(b"BI MAT", data)

    def test_is_read_only(self):
        for method in ("POST", "PUT", "DELETE"):
            self.assertEqual(self.request("/DucQuan/latest.json", method)[0].status, 501)

    def test_index_and_health(self):
        page = self.request("/")[1].decode("utf-8")
        self.assertIn("/DucQuan/DucQuan-Setup.exe", page)
        self.assertIn("&lt;b&gt;Sửa lỗi&lt;/b&gt;", page)
        self.assertEqual(json.loads(self.request("/health")[1]), {"status": "ok", "apps": {"DucQuan": "1.2.3"}})

    def test_latest_json_can_be_replaced_while_client_is_slow(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("GET", "/DucQuan/latest.json")
        response = connection.getresponse()     # Chưa đọc nội dung
        new = self.root / "DucQuan" / "latest.json.tmp"
        new.write_text("{}", encoding="utf-8")
        os.replace(new, self.root / "DucQuan" / "latest.json")
        self.assertIn(b"1.2.3", response.read())

    def test_second_server_on_same_port_is_refused(self):
        with self.assertRaises(OSError):
            server_module.UpdateServer("127.0.0.1", self.server.server_port, self.root).server_close()


class SettingsTests(unittest.TestCase):
    """Tệp cài đặt đi kèm và giá trị mặc định."""

    def test_shipped_settings_are_valid(self):
        settings = server_module.load_settings(server_module.SETTINGS_FILE)
        self.assertEqual(set(settings), {"host", "port", "root"})
        self.assertTrue((server_module.HERE / settings["root"]).is_dir())

    def test_missing_file_uses_defaults(self):
        self.assertEqual(server_module.load_settings(Path("khong-co.json")), server_module.DEFAULTS)


if __name__ == "__main__":
    unittest.main()
