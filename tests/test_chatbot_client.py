"""
Kiểm thử services/chatbot_client.py và phần cấp token của services/auth_adapter.py.
Không cần mạng, không cần SQL Server: HTTP và CSDL đều là đồ giả.

Chạy:  python -m unittest tests.test_chatbot_client -v
"""
import json
import os
import sys
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
import requests

from services import auth_adapter
from services.auth_adapter import AuthSession, DatabaseAuthAdapter
from services.chatbot_client import (ChatbotAuthError, ChatbotClient, ChatbotClosed, ChatbotConfigError, ChatbotError,
                                     ChatbotInterrupted, ChatbotNotFound, ChatbotUnavailable, chatbot_url,
                                     is_internal_host, normalize_url)


# --------------------------------------------------------------------------- #
# HTTP giả
# --------------------------------------------------------------------------- #
class FakeResponse:
    def __init__(self, status=200, body=None, lines=None, headers=None):
        self.status_code = status
        self._body = body
        self._lines = lines or []
        self.headers = headers or {}
        self.encoding = None
        self.closed = False

    def json(self):
        if self._body is None:
            raise ValueError("không phải JSON")
        return self._body

    def iter_lines(self, chunk_size=512):  # pylint: disable=unused-argument
        yield from self._lines

    def close(self):
        self.closed = True


class FakeHttp:
    """Thay requests.Session: ghi lại yêu cầu, trả lần lượt các phản hồi đã chuẩn bị."""

    def __init__(self, *responses, error=None):
        self.responses = list(responses)
        self.error = error
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if self.error is not None:
            raise self.error
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def sse(*events):
    """[(event, data), ...] -> các dòng SSE như server Chatbot gửi."""
    lines = []
    for event, data in events:
        lines += [f"event: {event}", f"data: {json.dumps(data, ensure_ascii=False)}", ""]
    return lines


def make_client(http, token="tok-123"):
    return ChatbotClient("http://chatbot:8090/", lambda: token, http=http)


class ChatbotClientTests(unittest.TestCase):
    def test_sends_bearer_token_and_no_user_id(self):
        http = FakeHttp(FakeResponse(201, {"id": "c1", "title": "Xin chào"}))
        conv = make_client(http).create_conversation("Xin chào")
        method, url, kwargs = http.calls[0]
        self.assertEqual((method, url), ("POST", "http://chatbot:8090/api/v1/conversations"))
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer tok-123")
        self.assertNotIn("user_id", kwargs["json"])          # danh tính chỉ đến từ token
        self.assertEqual(conv["id"], "c1")

    def test_list_conversations(self):
        http = FakeHttp(FakeResponse(200, {"items": [{"id": "a"}, {"id": "b"}], "count": 2}))
        self.assertEqual([c["id"] for c in make_client(http).list_conversations()], ["a", "b"])

    def test_admin_endpoints(self):
        http = FakeHttp(FakeResponse(200, {"items": [{"id": "x", "user_id": "app:U2"}], "count": 1}),
                        FakeResponse(200, {"conversation": {"id": "x"}, "messages": []}))
        client = make_client(http)
        self.assertEqual(client.admin_list_conversations(owner="app:U2")[0]["id"], "x")
        method, url, kwargs = http.calls[0]
        self.assertEqual((method, url), ("GET", "http://chatbot:8090/api/v1/admin/conversations"))
        self.assertEqual(kwargs["params"]["owner"], "app:U2")
        self.assertEqual(client.admin_get_conversation("x")["conversation"]["id"], "x")
        self.assertEqual(http.calls[1][1], "http://chatbot:8090/api/v1/admin/conversations/x")

    def test_admin_disabled_on_server_is_404(self):
        """Server tắt CHAT_ADMIN_VIEW (hoặc không phải Admin) -> 404, client báo lỗi bình thường."""
        http = FakeHttp(FakeResponse(404, {"detail": "Not Found"}))
        with self.assertRaises(ChatbotError) as caught:
            make_client(http).admin_list_conversations()
        self.assertEqual(caught.exception.status, 404)

    def test_missing_token_is_auth_error_without_network(self):
        http = FakeHttp()
        with self.assertRaises(ChatbotAuthError):
            make_client(http, token=None).list_conversations()
        self.assertEqual(http.calls, [])

    def test_http_errors_are_translated(self):
        cases = [(401, ChatbotAuthError), (403, ChatbotError), (404, ChatbotNotFound), (410, ChatbotClosed),
                 (413, ChatbotError), (429, ChatbotUnavailable), (503, ChatbotUnavailable), (500, ChatbotError)]
        for status, kind in cases:
            response = FakeResponse(status, {"detail": "chi tiết"})
            with self.subTest(status=status):
                with self.assertRaises(kind) as ctx:
                    make_client(FakeHttp(response)).get_conversation("c1")
                self.assertEqual(ctx.exception.status, status)
                self.assertTrue(response.closed)

    def test_connection_error_is_unavailable(self):
        http = FakeHttp(error=requests.ConnectionError("không tới được"))
        with self.assertRaises(ChatbotUnavailable):
            make_client(http).me()

    def test_ask_stream_events(self):
        lines = sse(("status", {"text": "Đang tìm..."}), ("delta", {"text": "Xin "}), ("delta", {"text": "chào"}),
                    ("done", {"answer": "Xin chào", "sources": [], "turn": 1}))
        http = FakeHttp(FakeResponse(200, lines=lines))
        events = []
        final = make_client(http).ask_stream("c1", "hi", lambda kind, data: events.append((kind, data["text"]
                                                                                         if "text" in data else None)))
        self.assertEqual(final["answer"], "Xin chào")
        self.assertEqual([e[0] for e in events], ["status", "delta", "delta", "done"])
        self.assertTrue(http.calls[0][2]["stream"])
        self.assertEqual(http.calls[0][2]["json"], {"question": "hi", "stream": True})

    def test_ask_stream_error_event(self):
        lines = sse(("delta", {"text": "x"}), ("error", {"status": 500, "detail": "LLM lỗi"}))
        with self.assertRaises(ChatbotError):
            make_client(FakeHttp(FakeResponse(200, lines=lines))).ask_stream("c1", "q", lambda *_: None)

    def test_ask_stream_stops_when_page_closed(self):
        lines = sse(("delta", {"text": "x"}), ("done", {"answer": "x"}))
        final = make_client(FakeHttp(FakeResponse(200, lines=lines))).ask_stream(
            "c1", "q", lambda *_: None, should_stop=lambda: True)
        self.assertIsNone(final)

    def test_ask_stream_without_done_is_not_a_complete_answer(self):
        """Server tắt giữa chừng: kết nối đóng êm, không có "done" -> phải báo lỗi, không coi là xong."""
        lines = sse(("delta", {"text": "Mới được nửa"}))
        with self.assertRaises(ChatbotInterrupted):
            make_client(FakeHttp(FakeResponse(200, lines=lines))).ask_stream("c1", "q", lambda *_: None)

    def test_ask_stream_keeps_unicode_line_separators(self):
        """U+2028, U+0085 nằm trong câu trả lời không được cắt đôi sự kiện."""
        answer = "dòng 1\u2028dòng 2\u0085hết"
        body = "\n".join(sse(("delta", {"text": answer}), ("done", {"answer": answer}))).encode("utf-8")
        response = FakeResponse(200, lines=body.split(b"\n"))
        texts = []
        final = make_client(FakeHttp(response)).ask_stream("c1", "q", lambda _kind, data: texts.append(data.get("text")))
        self.assertEqual(final["answer"], answer)
        self.assertEqual(texts[0], answer)

    def test_ask_stream_ignores_malformed_events(self):
        lines = ["event: delta", "data: {hỏng", "", ": giữ kết nối", "", "event: delta", "data: [1, 2]", ""]
        lines += sse(("done", {"answer": "ổn"}))
        final = make_client(FakeHttp(FakeResponse(200, lines=lines))).ask_stream("c1", "q", lambda *_: None)
        self.assertEqual(final["answer"], "ổn")

    def test_ask_stream_accepts_plain_json_answer(self):
        response = FakeResponse(200, {"answer": "Một lần"}, headers={"Content-Type": "application/json"})
        self.assertEqual(make_client(FakeHttp(response)).ask_stream("c1", "q", lambda *_: None)["answer"], "Một lần")

    def test_validation_error_list_is_readable(self):
        response = FakeResponse(422, {"detail": [{"loc": ["body", "question"], "msg": "Câu hỏi trống"}]})
        with self.assertRaisesRegex(ChatbotError, "Câu hỏi trống"):
            make_client(FakeHttp(response)).rename("c1", "x")

    def test_only_reads_are_retried(self):
        """GET thử lại một lần khi kết nối giữ sẵn bị đóng; POST thì không (tránh hỏi hai lần)."""
        dropped = requests.ConnectionError("đóng")
        http = FakeHttp(dropped, FakeResponse(200, {"items": []}))
        self.assertEqual(make_client(http).list_conversations(), [])
        self.assertEqual(len(http.calls), 2)
        http = FakeHttp(dropped, FakeResponse(201, {"id": "c1"}))
        with self.assertRaises(ChatbotUnavailable):
            make_client(http).create_conversation("x")
        self.assertEqual(len(http.calls), 1)

    def test_redirect_is_not_followed(self):
        """Không gửi token sang địa chỉ khác; báo để người cấu hình điền thẳng địa chỉ mới."""
        http = FakeHttp(FakeResponse(307, headers={"Location": "https://noi-khac/api"}))
        with self.assertRaisesRegex(ChatbotConfigError, "noi-khac"):
            make_client(http).me()
        self.assertFalse(http.calls[0][2]["allow_redirects"])


class ServerAddressTests(unittest.TestCase):
    """Đổi máy chủ = chỉ điền CHATBOT_API_URL: chấp nhận các cách ghi hay gặp, sai thì báo rõ."""

    def test_accepted_forms(self):
        expected = "http://172.16.34.250:8090"
        for raw in ("http://172.16.34.250:8090", "172.16.34.250:8090", " http://172.16.34.250:8090/ ",
                    '"http://172.16.34.250:8090"', "http://172.16.34.250:8090/api/v1/",
                    "http://172.16.34.250:8090/docs", "HTTP://172.16.34.250:8090/api/v1/health"):
            self.assertEqual(normalize_url(raw), expected, raw)
        self.assertEqual(normalize_url("https://chat.example.com/bot/"), "https://chat.example.com/bot")
        self.assertIsNone(normalize_url("  "))
        self.assertIsNone(normalize_url(None))

    def test_rejected_forms(self):
        for raw in ("http://", "http://may chu:8090", "ftp://may:21", "http://may:cong", "http://may:99999"):
            with self.subTest(raw=raw), self.assertRaises(ChatbotConfigError):
                normalize_url(raw)

    def test_read_from_environment(self):
        with mock.patch("services.chatbot_client.env_text", return_value="may-chat:9000"):
            self.assertEqual(chatbot_url(), "http://may-chat:9000")
        with mock.patch("services.chatbot_client.env_text", return_value=""):
            self.assertIsNone(chatbot_url())
            with self.assertRaises(ChatbotConfigError):
                ChatbotClient.from_env(lambda: "t")

    def test_internal_servers_bypass_windows_proxy(self):
        for url in ("http://172.16.34.250:8090", "http://localhost:8090", "http://may-chat:8090", "http://chat.lan"):
            self.assertTrue(is_internal_host(url), url)
            self.assertFalse(ChatbotClient(url, lambda: "t").http.trust_env)
        self.assertFalse(is_internal_host("https://chat.example.com"))


class ConnectTests(unittest.TestCase):
    """connect(): mỗi loại cấu hình sai cho một thông báo riêng, chỉ ra phải sửa ở đâu."""

    HEALTH = {"ok": True, "collection": "tai_lieu", "chat_store": True}

    def connect(self, *responses):
        return make_client(FakeHttp(*responses)).connect()

    def test_ok(self):
        info = self.connect(FakeResponse(200, self.HEALTH),
                            FakeResponse(200, {"mode": "app_session", "user": {"user_id": "U1"}}))
        self.assertEqual(info["user"]["user_id"], "U1")

    def test_not_a_chatbot_server(self):
        for response in (FakeResponse(404), FakeResponse(200), FakeResponse(200, {"hello": 1})):
            with self.assertRaisesRegex(ChatbotConfigError, "không phải API Chatbot"):
                self.connect(response)

    def test_chat_store_disabled(self):
        with self.assertRaisesRegex(ChatbotConfigError, "CHAT_STORE_ENABLED"):
            self.connect(FakeResponse(200, {**self.HEALTH, "chat_store": False}))

    def test_server_uses_api_key_mode(self):
        for me in (FakeResponse(200, {"mode": "api_key", "user": None}),
                   FakeResponse(401, {"detail": "Thiếu hoặc sai API key"})):
            with self.assertRaisesRegex(ChatbotConfigError, "API_AUTH_MODE=app_session"):
                self.connect(FakeResponse(200, self.HEALTH), me)

    def test_expired_token(self):
        with self.assertRaises(ChatbotAuthError):
            self.connect(FakeResponse(200, self.HEALTH), FakeResponse(401, {"detail": "Phiên đăng nhập hết hạn"}))


class RealSocketTests(unittest.TestCase):
    """Dùng máy chủ HTTP thật trên localhost: những thứ HTTP giả không kiểm được (ngắt kết nối, treo)."""

    def setUp(self):
        self.release = threading.Event()
        test = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # pylint: disable=invalid-name
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write("\n".join(sse(("delta", {"text": "Mới"}))).encode("utf-8") + b"\n")
                self.wfile.flush()
                test.release.wait(10)

            def log_message(self, *_args):  # pylint: disable=arguments-differ
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.release.set)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def test_words_arrive_one_by_one_without_chunked_encoding(self):
        """Máy chủ/proxy không gửi kiểu chunked: chữ vẫn phải tới ngay, không đợi gom đủ 512 byte."""
        thread, result = self.ask(ChatbotClient(self.url, lambda: "t", read_timeout=30))
        self.assertEqual(result, {})                            # đã nhận chữ đầu trong khi server còn đang trả lời
        self.assertTrue(thread.is_alive())

    def ask(self, client, should_stop=lambda: False):
        """Hỏi trong luồng nền; trả về (luồng, sự kiện đã nhận chữ đầu tiên, kết quả)."""
        first, result = threading.Event(), {}

        def run():
            try:
                result["value"] = client.ask_stream("c1", "q", lambda *_: first.set(), should_stop)
            except Exception as exc:  # pylint: disable=broad-except
                result["error"] = exc

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        self.assertTrue(first.wait(5))
        return thread, result

    def test_cancel_ends_a_blocked_read_at_once(self):
        stop = threading.Event()
        client = ChatbotClient(self.url, lambda: "t", read_timeout=30)
        thread, result = self.ask(client, stop.is_set)
        began = time.monotonic()
        stop.set()
        client.cancel()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertLess(time.monotonic() - began, 2)
        self.assertEqual(result, {"value": None})
        client.cancel()                                         # không có gì đang chạy: bỏ qua

    def test_server_closing_midway(self):
        thread, result = self.ask(ChatbotClient(self.url, lambda: "t", read_timeout=30))
        self.release.set()                                      # handler trả về -> server đóng kết nối
        thread.join(5)
        self.assertIsInstance(result.get("error"), ChatbotInterrupted)

    def test_server_hanging_midway(self):
        thread, result = self.ask(ChatbotClient(self.url, lambda: "t", read_timeout=0.5))
        thread.join(5)
        self.assertIsInstance(result.get("error"), ChatbotInterrupted)
        self.assertIn("quá lâu", str(result["error"]))


# --------------------------------------------------------------------------- #
# auth_adapter: luôn cấp token, chỉ phiên ghi nhớ mới được lưu
# --------------------------------------------------------------------------- #
class FakeSessionDatabase:
    def __init__(self, fail=False):
        self.fail = fail
        self.created = []
        self.revoked = []

    def create_session_by_email(self, email, days, device_info, expected_auth_version):
        self.created.append((email, days, device_info, expected_auth_version))
        if self.fail:
            return {"success": False, "message": "lỗi"}
        return {"success": True, "token": f"token-{len(self.created)}"}

    def get_user_by_session(self, token):  # pylint: disable=unused-argument
        expires = datetime.now(timezone.utc) + timedelta(days=1)
        # User_Name, Email, IsActive, Privilege, Status, ExpiresAt
        return {"success": True, "data": [("An", "an@example.com", True, "User", 1, expires)]}

    def revoke_session(self, token):
        self.revoked.append(token)
        return {"success": True}


class AuthAdapterSessionTests(unittest.TestCase):
    def _issue(self, remember, database=None):
        database = database or FakeSessionDatabase()
        adapter = DatabaseAuthAdapter(database)
        session = adapter._remember(database, AuthSession("an@example.com", "User"), remember,  # pylint: disable=protected-access
                                    expected_auth_version=3)
        return session, database

    def test_not_remembered_still_gets_short_token(self):
        session, database = self._issue(False)
        self.assertTrue(session.token)
        self.assertFalse(session.remembered)
        self.assertTrue(session.newly_issued)
        self.assertEqual(database.created[0][1], auth_adapter.SESSION_DAYS)

    def test_remembered_gets_long_token(self):
        session, database = self._issue(True)
        self.assertTrue(session.remembered)
        self.assertEqual(database.created[0][1], auth_adapter.REMEMBER_DAYS)

    def test_failure_warns_chat_will_not_work(self):
        session, _database = self._issue(False, FakeSessionDatabase(fail=True))
        self.assertIsNone(session.token)
        self.assertIn("Trò chuyện", session.warning)

    def test_restore_marks_remembered(self):
        adapter = DatabaseAuthAdapter(FakeSessionDatabase())
        session = adapter.restore({"session_token": "t", "provider": "local", "email": "AN@example.com"})
        self.assertTrue(session.remembered)
        self.assertEqual(session.token, "t")


if __name__ == "__main__":
    unittest.main()
