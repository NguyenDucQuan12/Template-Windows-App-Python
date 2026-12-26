"""
Máy chủ cập nhật nhỏ gọn: cho các máy trong mạng nội bộ TẢI bản phát hành qua HTTP. Chỉ đọc, không nhận
tệp gửi lên. Chỉ dùng thư viện có sẵn của Python (3.9 trở lên) nên chép riêng thư mục update_server sang
máy chủ là chạy được, không cần cài thêm gì.

CÁCH DÙNG: sửa khối THÔNG SỐ ngay bên dưới (HOST, PORT, RELEASE_ROOT) rồi CHẠY tệp này: nhấp đúp, nút Run
của trình soạn thảo, hoặc `python server.py`. Không có tham số dòng lệnh.

Một máy chủ phục vụ được nhiều phần mềm, mỗi phần mềm một thư mục do update_app/run_publish.py ghi ra:

    <RELEASE_ROOT>/DucQuan/latest.json, latest.json.sig, DucQuan-Setup.exe, packages/*.zip, history/*

Mở bằng trình duyệt: `/` là danh sách phần mềm kèm link tải trình cài đặt, `/health` để kiểm tra máy chủ.
Hướng dẫn từng bước: docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md.
"""
from __future__ import annotations

import html
import json
import logging
import os
import re
import shutil
import socket
import socketserver
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import List, Optional
from urllib.parse import quote, unquote, urlsplit

# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ MÁY CHỦ — sửa ở đây rồi chạy tệp                                                          ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Địa chỉ lắng nghe:
#   "0.0.0.0"    mọi máy trong mạng nội bộ vào được (dùng khi chạy thật)
#   "127.0.0.1"  chỉ chính máy này vào được (dùng khi chạy thử)
HOST = "0.0.0.0"

# Cổng HTTP. Đổi cổng thì phải đổi cả "server" trong data/update_information.json của phần mềm
# (ví dụ "http://192.168.1.50:3838") và mở cổng mới trên tường lửa.
PORT = 3838

# Thư mục chứa các bản phát hành: CHÍNH LÀ thư mục mà RELEASE_ROOT trong update_app/run_publish.py trỏ tới.
# Đường dẫn tương đối được tính từ thư mục chứa tệp này; hoặc ghi đường dẫn đầy đủ, ví dụ "D:/releases".
RELEASE_ROOT = "releases"

# Thư mục ghi nhật ký server.log (máy nào tải gì, lúc nào; tự xoay vòng 5 tệp x 2 MB).
# Đường dẫn tương đối được tính từ thư mục chứa tệp này.
LOG_DIR = "logs"

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════

HERE = Path(__file__).resolve().parent

# Chỉ trả các loại tệp do publish.py tạo. Lỡ để khóa ký hay tệp khác trong thư mục thì cũng không tải được.
CONTENT_TYPES = {
    ".json": "application/json; charset=utf-8",
    ".sig": "text/plain; charset=us-ascii",
    ".zip": "application/zip",
    ".exe": "application/vnd.microsoft.portable-executable",
}
# Một phần của đường dẫn: không chứa ký tự đặc biệt của Windows, không kết thúc bằng dấu chấm/cách (gồm cả '..')
_SAFE_PART = re.compile(r'[^\\/:*?"<>|\x00-\x1f]*[^\\/:*?"<>|\x00-\x1f. ]')
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")

logger = logging.getLogger("update_server")


def resolve(root: Path, url_path: str) -> Optional[Path]:
    """Tệp ứng với đường dẫn URL, None nếu không có hoặc không được phép tải. `root` phải là đường dẫn thật."""
    parts = [part for part in unquote(urlsplit(url_path).path).split("/") if part]
    if len(parts) < 2 or any(part.startswith(".") or not _SAFE_PART.fullmatch(part) for part in parts):
        return None
    if Path(parts[-1]).suffix.lower() not in CONTENT_TYPES:
        return None
    try:
        path = root.joinpath(*parts).resolve(strict=True)
        path.relative_to(root)      # Chặn lối tắt/junction trỏ ra ngoài nơi phát hành
    except (OSError, ValueError):
        return None
    return path if path.is_file() else None


def list_apps(root: Path) -> List[dict]:
    """Các phần mềm đang phát hành (đọc latest.json của từng thư mục con)."""
    apps = []
    for folder in sorted(item for item in root.iterdir() if item.is_dir()):
        try:
            manifest = json.loads((folder / "latest.json").read_text(encoding="utf-8"))
            app = {key: str(manifest.get(key) or "") for key in ("version", "released_at", "notes")}
        except (OSError, ValueError, AttributeError):
            continue        # Thư mục chưa phát hành bản nào
        setup = folder / f"{folder.name}-Setup.exe"
        apps.append({"name": folder.name, **app, "setup": setup.name if setup.is_file() else ""})
    return apps


def index_page(apps: List[dict]) -> str:
    """Trang chủ: bảng phần mềm và link tải trình cài đặt."""
    rows = []
    for app in apps:
        cells = [html.escape(text) for text in (app["name"], app["version"], app["released_at"], app["notes"])]
        link = quote(f"/{app['name']}/{app['setup']}")
        cells.append(f'<a href="{link}">Tải trình cài đặt</a>' if app["setup"] else "")
        rows.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")
    body = "".join(rows) or '<tr><td colspan="5">Chưa phát hành phần mềm nào.</td></tr>'
    return ('<!DOCTYPE html><html lang="vi"><meta charset="utf-8"><title>Máy chủ cập nhật</title>'
            "<style>body{font:16px Segoe UI,sans-serif;margin:2rem}td,th{padding:.5rem 1rem;text-align:left;"
            "border-bottom:1px solid #ccc}</style><h1>Phần mềm đang phát hành</h1><table><tr><th>Phần mềm"
            f"<th>Phiên bản<th>Phát hành lúc (UTC)<th>Ghi chú<th></tr>{body}</table></html>")


class UpdateHandler(BaseHTTPRequestHandler):
    """Xử lý GET/HEAD; mọi phương thức khác bị từ chối (501)."""
    server_version = "UpdateServer/1.0"
    sys_version = ""
    timeout = 60        # Máy khách treo quá lâu thì ngắt, không giữ luồng mãi

    def do_GET(self) -> None:  # pylint: disable=invalid-name
        """Trả tệp phát hành, trang danh sách hoặc trạng thái."""
        self._respond(with_body=True)

    def do_HEAD(self) -> None:  # pylint: disable=invalid-name
        """Như GET nhưng không gửi nội dung."""
        self._respond(with_body=False)

    def _respond(self, with_body: bool) -> None:
        root = self.server.release_root
        route = urlsplit(self.path).path
        if route == "/":
            self._send_bytes(index_page(list_apps(root)).encode("utf-8"), "text/html; charset=utf-8", with_body)
            return
        if route == "/health":
            versions = {app["name"]: app["version"] for app in list_apps(root)}
            data = json.dumps({"status": "ok", "apps": versions}, ensure_ascii=False).encode("utf-8")
            self._send_bytes(data, "application/json; charset=utf-8", with_body)
            return
        path = resolve(root, self.path)
        if path is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content_type = CONTENT_TYPES[path.suffix.lower()]
        try:
            if path.suffix.lower() in (".json", ".sig"):
                # Đọc trọn rồi đóng ngay: publish.py thay các tệp này, không để máy khách chậm giữ chúng
                self._send_bytes(path.read_bytes(), content_type, with_body)
                return
            stream = open(path, "rb")   # pylint: disable=consider-using-with
        except OSError:
            logger.exception("Không đọc được %s", path)
            self.send_error(HTTPStatus.SERVICE_UNAVAILABLE)
            return
        with stream:
            self._send_headers(content_type, os.fstat(stream.fileno()).st_size)
            if with_body:
                shutil.copyfileobj(stream, self.wfile, 256 * 1024)

    def _send_bytes(self, data: bytes, content_type: str, with_body: bool) -> None:
        self._send_headers(content_type, len(data))
        if with_body:
            self.wfile.write(data)

    def _send_headers(self, content_type: str, length: int) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        # Proxy/trình duyệt không được giữ latest.json cũ, nếu không máy khách sẽ không thấy bản mới
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()

    def log_message(self, format: str, *args) -> None:  # pylint: disable=redefined-builtin
        """Ghi qua logging (có tệp nhật ký) thay cho stderr."""
        logger.info("%s %s", self.client_address[0], _CONTROL.sub("?", format % args))


class UpdateServer(ThreadingHTTPServer):
    """Mỗi máy khách một luồng; `release_root` là thư mục phát hành."""
    daemon_threads = True
    # Trên Windows, tùy chọn này cho HAI máy chủ cùng nghe một cổng mà không báo lỗi
    allow_reuse_address = os.name != "nt"

    def __init__(self, host: str, port: int, root: Path) -> None:
        self.release_root = root.resolve()
        super().__init__((host, port), UpdateHandler)

    def server_bind(self) -> None:
        """Giữ độc quyền cổng; bỏ bước tra tên máy của HTTPServer vì nó có thể treo vài giây khi DNS chậm."""
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address) -> None:
        """Máy khách ngắt giữa chừng là chuyện thường: một dòng nhật ký là đủ."""
        error = sys.exc_info()[1]
        if isinstance(error, (ConnectionError, TimeoutError)):
            logger.info("%s ngắt kết nối giữa chừng", client_address[0])
        else:
            logger.exception("Lỗi khi phục vụ %s", client_address[0])


def local_path(value: str) -> Path:
    """Đường dẫn ghi trong khối THÔNG SỐ: tương đối thì tính từ thư mục chứa tệp này, đầy đủ thì giữ nguyên."""
    return HERE / value.strip()


def check_settings() -> Path:
    """Kiểm tra khối THÔNG SỐ, trả thư mục phát hành. Sai thì dừng kèm lời giải thích cách sửa."""
    if not isinstance(HOST, str) or not HOST.strip():
        raise SystemExit('HOST ở đầu tệp phải là chuỗi, ví dụ "0.0.0.0" hoặc "127.0.0.1".')
    if isinstance(PORT, bool) or not isinstance(PORT, int) or not 0 <= PORT <= 65535:
        raise SystemExit(f"PORT = {PORT!r} không hợp lệ: phải là số nguyên từ 1 đến 65535, ví dụ 3838 "
                         "(0 = để Windows tự chọn một cổng trống, chỉ dùng khi chạy thử).")
    if not isinstance(RELEASE_ROOT, str) or not RELEASE_ROOT.strip():
        raise SystemExit("Chưa điền RELEASE_ROOT ở đầu tệp (thư mục chứa các bản phát hành).")
    root = local_path(RELEASE_ROOT)
    if not root.is_dir():
        raise SystemExit(f"Không thấy thư mục phát hành {root}. Tạo thư mục đó, hoặc sửa RELEASE_ROOT ở đầu tệp.")
    return root


def lan_addresses() -> List[str]:
    """Địa chỉ IPv4 của máy này trong mạng nội bộ (để in ra cho dễ chép)."""
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return []
    return sorted({info[4][0] for info in infos if not info[4][0].startswith("127.")})


def setup_logging(log_dir: Path) -> None:
    """Nhật ký ra màn hình và logs/server.log (xoay vòng 5 tệp x 2 MB)."""
    formatter = logging.Formatter("%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    handlers: List[logging.Handler] = []
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler(sys.stderr))
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(RotatingFileHandler(log_dir / "server.log", maxBytes=2_000_000, backupCount=5,
                                            encoding="utf-8"))
    except OSError as exc:
        print(f"Không ghi được nhật ký vào {log_dir}: {exc}")
    for handler in handlers:
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def main() -> int:
    """Chạy máy chủ theo khối THÔNG SỐ ở đầu tệp cho tới khi nhấn Ctrl+C."""
    root = check_settings()
    host = HOST.strip()
    try:
        server = UpdateServer(host, PORT, root)
    except (OSError, OverflowError, TypeError) as exc:
        raise SystemExit(f"Không mở được {host}:{PORT} ({exc}). Cổng có thể đang được chương trình khác dùng: "
                         "đổi PORT ở đầu tệp hoặc tắt chương trình đó.") from exc

    setup_logging(local_path(LOG_DIR))
    print(f"Thư mục phát hành: {server.release_root}")
    for app in list_apps(server.release_root):
        print(f"  {app['name']} {app['version']}")
    addresses = lan_addresses() if host == "0.0.0.0" else [host]
    print("Điền một trong các địa chỉ sau vào \"server\" trong data/update_information.json:")
    for address in addresses:
        print(f"  http://{address}:{server.server_port}")
    print("Dừng máy chủ: Ctrl+C", flush=True)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Đã dừng.")
    return 0


if __name__ == "__main__":
    for output in (sys.stdout, sys.stderr):
        if output is not None:
            output.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main())
    except SystemExit as stop:
        if isinstance(stop.code, str) and sys.stdin is not None and sys.stdin.isatty():
            print(stop.code)
            try:
                input("Nhấn Enter để đóng...")      # Nhấp đúp: kịp đọc lỗi trước khi cửa sổ đóng
            except EOFError:
                pass        # stdin là NUL (chạy từ Task Scheduler): Windows vẫn coi là bàn phím
            sys.exit(1)
        raise
