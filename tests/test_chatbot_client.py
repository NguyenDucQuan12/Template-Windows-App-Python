"""
Kiểm thử services/chatbot_client.py và phần cấp token của services/auth_adapter.py.
Không cần mạng, không cần SQL Server: HTTP và CSDL đều là đồ giả.

Chạy:  python -m unittest tests.test_chatbot_client -v
"""
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
import requests

from services import auth_adapter
from services.auth_adapter import AuthSession, DatabaseAuthAdapter
from services.chatbot_client import (ChatbotAuthError, ChatbotClient, ChatbotError, ChatbotUnavailable)


# --------------------------------------------------------------------------- #
# HTTP giả
# --------------------------------------------------------------------------- #
class FakeResponse:
    def __init__(self, status=200, body=None, lines=None):
        self.status_code = status
        self._body = body
        self._lines = lines or []
        self.encoding = None
        self.closed = False

    def json(self):
        if self._body is None:
            raise ValueError("không phải JSON")
        return self._body

    def iter_lines(self, decode_unicode=False):  # pylint: disable=unused-argument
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
        return self.responses.pop(0)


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
        cases = [(401, ChatbotAuthError), (404, ChatbotError), (410, ChatbotError), (503, ChatbotUnavailable),
                 (500, ChatbotError)]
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
