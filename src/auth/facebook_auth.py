"""
Dịch vụ OAuth Facebook cho ứng dụng desktop, chạy trong một worker thread.

LƯU Ý: on_success/on_error được gọi từ luồng OAuth -> nơi nhận phải tự chuyển về luồng giao diện.
"""
import hmac
import http.server
import logging
import secrets
import socketserver
import string
import threading
import time
import urllib.parse
import webbrowser

logger = logging.getLogger(__name__)


class FacebookAuthError(RuntimeError):
    """Thông báo đã làm sạch, có thể hiển thị trên giao diện."""


class _CallbackServer(socketserver.TCPServer):
    """Server cục bộ nhận callback OAuth. allow_reuse_address phải đặt TRƯỚC khi bind."""
    allow_reuse_address = True


class FacebookAuthService:
    """
    Dịch vụ login Facebook cho desktop app.
    """

    def __init__(self, app_id: str, app_secret: str, redirect_uri: str, scopes: list[str],
                 redirect_port: int, redirect_path: str):
        self.app_id = app_id
        self.app_secret = app_secret
        self.redirect_uri = redirect_uri
        self.scopes = list(scopes)
        self.redirect_port = redirect_port
        self.redirect_path = redirect_path
        # Một instance chỉ thực hiện một lần OAuth tại một thời điểm (cổng callback là cố định).
        self._login_lock = threading.Lock()

    def start_login(self, on_success, on_error, timeout_seconds: int = 30) -> bool:
        """
        Bắt đầu login Facebook ở background thread.
        Trả True nếu đã bắt đầu; False nếu đang có một lần đăng nhập khác chưa kết thúc.
        """
        if not self._login_lock.acquire(blocking=False):
            return False
        worker = threading.Thread(
            target=self._oauth_worker,
            args=(on_success, on_error, timeout_seconds),
            name="FacebookOAuth",
            daemon=True,
        )
        try:
            worker.start()
        except Exception:
            self._login_lock.release()
            raise
        return True

    def _oauth_worker(self, on_success, on_error, timeout_seconds):
        """
        Worker chạy OAuth Facebook.
        """
        user_info = None
        error = None
        try:
            user_info = self._authenticate(timeout_seconds)
        except FacebookAuthError as exc:
            error = exc
        except Exception:  # pylint: disable=broad-except
            # Không đưa nguyên exception HTTP lên UI: có thể chứa access token/URL callback.
            logger.error("Đăng nhập Facebook thất bại do lỗi kết nối hoặc phản hồi không hợp lệ")
            error = FacebookAuthError("Không hoàn tất xác thực Facebook. Vui lòng thử lại.")
        finally:
            self._login_lock.release()

        try:
            if error is not None:
                on_error(error)
            else:
                on_success(user_info)
        except Exception:  # pylint: disable=broad-except
            logger.exception("Lỗi trong callback sau khi xác thực Facebook")

    def _authenticate(self, timeout_seconds):
        """Mở trình duyệt, chờ callback, đổi code lấy access token rồi lấy thông tin người dùng."""
        import requests  # pylint: disable=import-outside-toplevel

        auth_result = {"code": None, "error": None}
        # Sinh state chống CSRF
        state = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32))
        redirect_path = self.redirect_path

        class FacebookOAuthHandler(http.server.BaseHTTPRequestHandler):
            """Handler nhận callback từ Facebook."""

            def do_GET(self):  # pylint: disable=invalid-name
                """Đọc code/state từ URL callback."""
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != redirect_path:
                    self.send_response(404)
                    self.end_headers()
                    return

                query = urllib.parse.parse_qs(parsed.query)
                code = (query.get("code") or [None])[0]
                returned_state = (query.get("state") or [None])[0]
                if query.get("error"):
                    auth_result["error"] = "Bạn đã hủy hoặc Facebook từ chối đăng nhập."
                elif not code or not returned_state:
                    auth_result["error"] = "Facebook trả thiếu thông tin xác thực."
                elif not hmac.compare_digest(returned_state, state):
                    auth_result["error"] = "Phản hồi xác thực không hợp lệ."
                else:
                    auth_result["code"] = code

                ok = auth_result["code"] is not None
                self.send_response(200 if ok else 400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                message = ("Dang nhap Facebook thanh cong. Ban co the dong tab nay."
                           if ok else "Dang nhap Facebook that bai. Hay quay lai ung dung.")
                self.wfile.write(f"<html><body><h3>{message}</h3></body></html>".encode("ascii"))

            def log_message(self, format, *args):  # pylint: disable=redefined-builtin
                """Tắt log console."""
                return

        # Chỉ lắng nghe trên loopback
        with _CallbackServer(("127.0.0.1", self.redirect_port), FacebookOAuthHandler) as httpd:
            httpd.timeout = 1.0
            params = {
                "client_id": self.app_id,
                "redirect_uri": self.redirect_uri,
                "state": state,
                "scope": ",".join(self.scopes),
                "response_type": "code",
            }
            webbrowser.open("https://www.facebook.com/v20.0/dialog/oauth?"
                            + urllib.parse.urlencode(params))

            # Chờ callback theo đồng hồ thật (handle_request trả về ngay khi có request bất kỳ)
            deadline = time.monotonic() + timeout_seconds
            while (time.monotonic() < deadline and auth_result["code"] is None
                   and auth_result["error"] is None):
                httpd.handle_request()

        if auth_result["error"]:
            raise FacebookAuthError(auth_result["error"])
        if auth_result["code"] is None:
            raise FacebookAuthError("Đăng nhập Facebook đã bị hủy hoặc quá thời gian.")

        # Đổi code -> access_token
        token_response = requests.get(
            "https://graph.facebook.com/v20.0/oauth/access_token",
            params={
                "client_id": self.app_id,
                "redirect_uri": self.redirect_uri,
                "client_secret": self.app_secret,
                "code": auth_result["code"],
            },
            timeout=(5, 15),
        )
        token_response.raise_for_status()
        access_token = token_response.json().get("access_token")
        if not access_token:
            raise FacebookAuthError("Không nhận được access_token từ Facebook.")

        # Lấy user info (access token chỉ dùng trong bộ nhớ)
        user_response = requests.get(
            "https://graph.facebook.com/me",
            params={"fields": "id,name,email", "access_token": access_token},
            timeout=(5, 15),
        )
        user_response.raise_for_status()
        user_info = user_response.json()
        if not isinstance(user_info, dict) or not user_info.get("id"):
            raise FacebookAuthError("Facebook trả thông tin tài khoản không hợp lệ.")
        return user_info
