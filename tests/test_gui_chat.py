"""
Kiểm thử trang Trò chuyện (gui/chat_window.py, gui/chat_widgets.py) với Chatbot GIẢ LẬP: không cần mạng,
không cần máy chủ Chatbot, không cần SQL Server.

Chạy:  python -m unittest tests.test_gui_chat -v
(Cần màn hình: các cửa sổ sẽ hiện lên trong vài giây rồi tự đóng.)
"""
import logging
import threading
import time
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock

# Nhập tests.test_gui_smoke trước: tệp đó thêm src vào sys.path và giữ cửa sổ gốc dùng chung
from tests.test_gui_smoke import FakeDatabase, GuiTestCase

# pylint: disable=wrong-import-position,wrong-import-order,protected-access
from gui import chat_widgets, chat_window
from services.chatbot_client import (ChatbotAuthError, ChatbotClosed, ChatbotConfigError, ChatbotInterrupted,
                                     ChatbotNotFound, ChatbotUnavailable)


class FakeChatbotClient:
    """Giả lập services.chatbot_client.ChatbotClient (không gọi mạng)."""

    def __init__(self, admin_view=False):
        self.calls = []
        self.admin_view = admin_view
        self.cancelled = threading.Event()
        self.items = [{"id": "c1", "title": "Lỗi tem", "last_activity_at": "2026-12-17T09:30:00",
                       "user_id": "app:U001"}]
        # Hội thoại của người khác (U002) – chỉ admin xem được
        self.others = [{"id": "c9", "title": "Hỏi của U002", "last_activity_at": "2026-12-17T08:00:00",
                        "user_id": "app:U002", "is_active": True}]

    def connect(self):
        self.calls.append("connect")
        return {"mode": "app_session", "admin_view": self.admin_view,
                "user": {"user_id": "U001", "email": "admin@example.com", "name": "Quản trị",
                         "privilege": "Admin", "owner": "app:U001"}}

    def admin_list_conversations(self, include_disabled=True, limit=300, owner=None):  # pylint: disable=unused-argument
        self.calls.append("admin_list")
        return list(self.items) + list(self.others)

    def admin_get_conversation(self, conversation_id, last_turns=None):  # pylint: disable=unused-argument
        self.calls.append(("admin_get", conversation_id))
        return {"conversation": {"id": conversation_id, "title": "Hỏi của U002", "is_active": True,
                                 "user_id": "app:U002"},
                "messages": [{"turn": 1, "role": "user", "content": "Bí mật của U002"},
                             {"turn": 1, "role": "assistant", "content": "**Trả lời** cho U002"}]}

    def list_conversations(self, include_disabled=False, limit=100):  # pylint: disable=unused-argument
        self.calls.append("list")
        return [dict(item) for item in self.items]

    def get_conversation(self, conversation_id, last_turns=None):
        self.calls.append(("get", conversation_id, last_turns))
        return {"conversation": {"id": conversation_id, "title": "Lỗi tem", "is_active": True},
                "messages": [{"turn": 1, "role": "user", "content": "Tem lỗi?"},
                             {"turn": 1, "role": "assistant", "content": "Có 3 lỗi [1].",
                              "sources": [{"n": 1, "type": "document", "cited": True, "file_name": "a.pdf",
                                           "location": "trang 2"}], "warnings": []}]}

    def create_conversation(self, title=None):
        self.calls.append(("create", title))
        conv = {"id": f"n{len(self.items)}", "title": title, "last_activity_at": datetime.now().isoformat()}
        self.items.insert(0, conv)
        return dict(conv)

    def disable(self, conversation_id, reason=""):  # pylint: disable=unused-argument
        self.calls.append(("disable", conversation_id))
        return {"id": conversation_id}

    def rename(self, conversation_id, title):
        self.calls.append(("rename", conversation_id, title))
        return {"id": conversation_id, "title": title}

    def ask_stream(self, conversation_id, question, on_event, should_stop=lambda: False):
        self.calls.append(("ask", conversation_id, question))
        on_event("status", {"text": "Đang tìm..."})
        time.sleep(0.05)
        on_event("delta", {"text": "Trả "})
        on_event("delta", {"text": "lời"})
        final = {"answer": "Trả lời đầy đủ [1].", "warnings": [],
                 "sources": [{"n": 1, "type": "database", "cited": True, "database": "LabelInspection", "rows": 3}]}
        on_event("done", final)
        return None if should_stop() else final

    def cancel(self):
        self.calls.append("cancel")
        self.cancelled.set()

    def count(self, kind):
        """Số lần đã gọi một lệnh."""
        return sum(1 for call in self.calls if (call if isinstance(call, str) else call[0]) == kind)


class ChatTestCase(GuiTestCase):
    """Dựng trang với client giả và dọn dẹp sau mỗi test."""

    def setUp(self):
        super().setUp()
        # Lỗi trong callback của run_async/ui chỉ được ghi nhật ký (không tới report_callback_exception)
        handler = logging.Handler(logging.ERROR)
        handler.emit = lambda record: self.errors.append(record.getMessage())
        dispatcher = logging.getLogger("core.ui_dispatcher")
        dispatcher.addHandler(handler)
        self.addCleanup(dispatcher.removeHandler, handler)

    def open_page(self, client=None, permission="User", token="tok", ready=True, **context):
        self.client = client or FakeChatbotClient()  # pylint: disable=attribute-defined-outside-init
        patcher = mock.patch.object(chat_window.ChatbotClient, "from_env", side_effect=self.make_client)
        patcher.start()
        self.addCleanup(patcher.stop)
        page = chat_window.ChatPage(self.root, FakeDatabase(), app_context=SimpleNamespace(
            session=SimpleNamespace(token=token), permission=permission, **context))
        page.pack(fill="both", expand=True)
        self.addCleanup(self._close_page, page)
        page.on_show()
        if ready:
            self.wait(lambda: page.connection == "ok" and page.list.buttons)
        return page

    def make_client(self, _token_provider):
        return self.client

    def _close_page(self, page):
        page.destroy()
        self.settle(0.2)
        self.assert_no_tk_errors()

    def wait(self, condition, timeout=5.0):
        self.assertTrue(self.pump(condition, timeout), "Hết thời gian chờ")

    def ask(self, page, question="Hôm nay bao nhiêu tem NG?"):
        page.composer.set_text(question)
        page.send()

    @staticmethod
    def text(page):
        return page.messages.get("1.0", "end")

    def click(self, page, label):
        """Bấm vào chữ bấm được (Thử lại, Sao chép...) đầu tiên có nhãn này trong khung chat."""
        inner = page._text
        index = inner.search(label, "1.0", "end")
        self.assertTrue(index, f"Không thấy {label!r} trong khung chat")
        inner.see(index)
        self.root.update()
        x, y, width, height = inner.bbox(index)
        inner.event_generate("<Motion>", x=x + width // 2, y=y + height // 2)
        inner.event_generate("<ButtonPress-1>", x=x + width // 2, y=y + height // 2)
        inner.event_generate("<ButtonRelease-1>", x=x + width // 2, y=y + height // 2)
        self.root.update()


class ChatConversationTests(ChatTestCase):
    def test_list_open_and_ask_in_new_conversation(self):
        page = self.open_page()
        self.assertIn("Xin chào Quản trị", self.text(page))
        page.open_conversation("c1")
        self.wait(lambda: "Có 3 lỗi" in self.text(page))
        self.assertIn("a.pdf – trang 2", self.text(page))
        self.assertIn(("get", "c1", chat_window.HISTORY_TURNS), self.client.calls)

        # Cuộc trò chuyện mới: gửi câu hỏi -> tạo trên server rồi stream câu trả lời
        page.new_conversation()
        self.ask(page)
        self.wait(lambda: "Trả lời đầy đủ" in self.text(page))
        text = self.text(page)
        self.assertNotIn("Trả lời\n", text)                               # phần stream đã được thay
        self.assertNotIn("Xin chào", text)                                # màn hình chào đã xóa
        self.assertIn("CSDL LabelInspection (3 dòng)", text)
        self.assertEqual(page.current_id, "n1")
        self.assertEqual(list(page.list.buttons), ["n1", "c1"])           # cuộc mới nằm trên cùng
        self.assertIn(("create", "Hôm nay bao nhiêu tem NG?"), self.client.calls)
        self.assertEqual(page.notice.message, "")
        self.assertEqual(page.composer.text(), "")

    def test_answer_is_never_glued_to_chatbot_label(self):
        """Lỗi cũ: vẽ lại câu trả lời xóa luôn dấu xuống dòng sau chữ "Chatbot" -> "ChatbotTrả lời..."."""
        client = FakeChatbotClient()
        seen = []

        def slow(_cid, _question, on_event, should_stop=lambda: False):  # pylint: disable=unused-argument
            on_event("status", {"text": "Đang tìm..."})
            for word in ("Một ", "hai ", "ba ", "bốn"):
                time.sleep(0.15)                                          # đủ lâu để mỗi mẩu là một lần vẽ lại
                on_event("delta", {"text": word})
            time.sleep(0.15)
            return {"answer": "Một hai ba bốn năm.", "sources": [], "warnings": []}

        client.ask_stream = slow
        page = self.open_page(client)
        self.ask(page, "Đếm đi")

        def finished():
            seen.append(self.text(page))
            return page._ask is None
        self.wait(finished)
        self.assertGreater(len({t for t in seen if "Một" in t}), 2)       # đã vẽ lại nhiều lần
        for text in seen:
            line = next(line for line in text.splitlines() if line.startswith("Chatbot"))
            self.assertRegex(line, r"^Chatbot  ·  \d\d:\d\d$")
        lines = self.text(page).splitlines()
        self.assertEqual(lines[[i for i, line in enumerate(lines) if line.startswith("Chatbot")][0] + 1],
                         "Một hai ba bốn năm.")

    def test_fast_stream_is_drawn_while_still_arriving(self):
        """Lỗi cũ: chữ về nhanh hơn 120 ms/lần thì màn hình đứng im tới lúc xong."""
        client = FakeChatbotClient()
        release = threading.Event()
        self.addCleanup(release.set)

        def fast(_cid, _question, on_event, should_stop=lambda: False):  # pylint: disable=unused-argument
            count = 0
            while not release.is_set() and count < 500:
                on_event("delta", {"text": f"chữ{count} "})
                count += 1
                time.sleep(0.01)
            return {"answer": "xong", "sources": [], "warnings": []}

        client.ask_stream = fast
        page = self.open_page(client)
        self.ask(page)
        self.wait(lambda: "chữ5 " in self.text(page), 3)
        self.assertIsNotNone(page._ask)                                   # vẫn đang nhận, đã thấy chữ
        release.set()
        self.wait(lambda: page._ask is None)

    def test_switching_quickly_shows_only_the_last_one(self):
        """Kết quả mở cuộc trước về muộn không được đè lên cuộc vừa bấm sau."""
        client = FakeChatbotClient()
        client.items.append({"id": "c2", "title": "Cuộc hai", "last_activity_at": "2026-12-16T09:30:00"})
        gate = threading.Event()
        self.addCleanup(gate.set)

        def get(cid, last_turns=None):  # pylint: disable=unused-argument
            if cid == "c1":
                gate.wait(5)
            return {"conversation": {"id": cid, "title": f"Tiêu đề {cid}", "is_active": True},
                    "messages": [{"turn": 1, "role": "user", "content": f"nội dung {cid}"}]}

        client.get_conversation = get
        page = self.open_page(client)
        page.open_conversation("c1")
        page.open_conversation("c2")
        self.wait(lambda: "nội dung c2" in self.text(page))
        gate.set()
        self.settle(0.3)
        self.assertEqual(page.current_id, "c2")
        self.assertNotIn("nội dung c1", self.text(page))

    def test_old_turns_are_loaded_on_demand(self):
        client = FakeChatbotClient()

        def get(cid, last_turns=None):
            turns = range(5, 7) if last_turns else range(1, 7)
            return {"conversation": {"id": cid, "title": "Dài", "is_active": True},
                    "messages": [{"turn": t, "role": "user", "content": f"câu số {t}"} for t in turns]}

        client.get_conversation = get
        page = self.open_page(client)
        page.open_conversation("c1")
        self.wait(lambda: "câu số 6" in self.text(page))
        self.assertNotIn("câu số 1", self.text(page))
        self.click(page, "Tải các tin nhắn cũ hơn")
        self.wait(lambda: "câu số 1" in self.text(page))
        self.assertNotIn("Tải các tin nhắn cũ hơn", self.text(page))

    def test_rename_and_archive(self):
        page = self.open_page()
        page.open_conversation("c1")
        self.wait(lambda: page.current_id == "c1")
        page._ask_title = lambda current: f"{current} (mới)"
        page.rename_current()
        self.wait(lambda: page.title_label.cget("text") == "Lỗi tem (mới)")
        self.assertIn("Lỗi tem (mới)", page.list.buttons["c1"].cget("text"))
        page.ask_yes_no = lambda *_args, **_kwargs: True
        page.archive_current()
        self.wait(lambda: page.current_id is None)
        self.wait(lambda: not page.list.buttons)
        self.assertIn(("disable", "c1"), self.client.calls)

    def test_rename_dialog_is_prefilled_and_its_answer_is_tidied(self):
        page = self.open_page()
        opened = []

        class FakeDialog:
            answer = "  Tên   mới "

            def __init__(self, master, **options):
                opened.append((master, options))

            def get_input(self):
                return self.answer

        with mock.patch.object(chat_window, "AppInputDialog", FakeDialog):
            self.assertEqual(page._ask_title("Lỗi tem"), "Tên mới")
            FakeDialog.answer = None                        # người dùng bấm Hủy
            self.assertEqual(page._ask_title("Lỗi tem"), "")
        self.assertIs(opened[0][0], page, "hộp thoại phải mở phía trên cửa sổ chứa trang")
        self.assertEqual(opened[0][1]["initial_value"], "Lỗi tem")

    def test_copy_answer_and_suggestion(self):
        page = self.open_page()
        self.click(page, chat_window.SUGGESTIONS[0][:12])
        self.assertEqual(page.composer.text(), chat_window.SUGGESTIONS[0])   # chỉ điền sẵn, chưa gửi
        self.assertEqual(self.client.count("ask"), 0)
        copied = []
        page._copy = lambda text, message="": copied.append(text)
        page.send()
        self.wait(lambda: "Trả lời đầy đủ" in self.text(page))
        self.click(page, "Sao chép")
        self.assertEqual(copied, ["Trả lời đầy đủ [1].\n\nNguồn:\n[1] CSDL LabelInspection (3 dòng)"])


class ChatFailureTests(ChatTestCase):
    def blocking_client(self):
        """Chatbot trả một ít chữ rồi "nghĩ" tới khi bị cancel()."""
        client = FakeChatbotClient()

        def ask(cid, question, on_event, should_stop=lambda: False):
            client.calls.append(("ask", cid, question))
            on_event("delta", {"text": "Phần đầu"})
            client.cancelled.wait(5)
            if should_stop():
                return None
            raise AssertionError("không bị dừng")
        client.ask_stream = ask
        self.addCleanup(client.cancelled.set)
        return client

    def test_stop_unlocks_at_once_and_keeps_partial_answer(self):
        page = self.open_page(self.blocking_client())
        self.ask(page)
        self.wait(lambda: "Phần đầu" in self.text(page))
        self.assertEqual(page.send_button.cget("text"), "■ Dừng")
        page.open_conversation("c1")                                      # đang trả lời: nhắc, không chuyển
        self.assertIn("đang trả lời", page.status_label.cget("text"))
        page.composer.set_text("câu kế tiếp")
        page.send()                                                       # không gửi chồng, không mất chữ
        self.assertEqual(page.composer.text(), "câu kế tiếp")
        page.stop()
        self.assertIn("cancel", self.client.calls)
        self.assertEqual(page.send_button.cget("text"), "Gửi")
        self.assertIn("Phần đầu", self.text(page))
        self.assertIn("Đã dừng", self.text(page))
        self.assertEqual(self.client.count("ask"), 1)

    def test_interrupted_answer_can_be_retried_in_same_conversation(self):
        client = FakeChatbotClient()
        good = client.ask_stream

        def broken(cid, question, on_event, should_stop=lambda: False):  # pylint: disable=unused-argument
            client.calls.append(("ask", cid, question))
            on_event("delta", {"text": "Mới được nửa"})
            raise ChatbotInterrupted("Chatbot ngắt kết nối trước khi trả lời xong.")

        client.ask_stream = broken
        page = self.open_page(client)
        self.ask(page, "Câu bị đứt")
        self.wait(lambda: "Thử lại" in self.text(page))
        self.assertIn("Mới được nửa", self.text(page))
        self.assertIn("ngắt kết nối", self.text(page))
        client.ask_stream = good
        self.click(page, "Thử lại")
        self.wait(lambda: "Trả lời đầy đủ" in self.text(page))
        text = self.text(page)
        self.assertEqual(client.count("create"), 1)                       # không tạo cuộc trùng
        self.assertEqual([c[1] for c in client.calls if c[0] == "ask"], ["n1", "n1"])
        self.assertEqual(text.count("Câu bị đứt"), 1)                     # không lặp câu hỏi trên màn hình
        self.assertNotIn("Thử lại", text)

    def test_failed_question_can_be_edited(self):
        client = FakeChatbotClient()
        client.create_conversation = mock.Mock(side_effect=ChatbotUnavailable("Không kết nối được máy chủ"))
        page = self.open_page(client)
        self.ask(page, "Câu cần sửa")
        self.wait(lambda: "Không kết nối được" in self.text(page))
        self.assertEqual(page.connection, "offline")
        self.click(page, "Sửa câu hỏi")
        self.assertEqual(page.composer.text(), "Câu cần sửa")
        self.assertNotIn("Không kết nối được", self.text(page))

    def test_archived_conversation_offers_a_new_one(self):
        client = FakeChatbotClient()
        good = client.ask_stream
        client.ask_stream = mock.Mock(side_effect=ChatbotClosed("Cuộc trò chuyện đã hết hạn.", 410))
        page = self.open_page(client)
        page.open_conversation("c1")
        self.wait(lambda: page.current_id == "c1")
        self.ask(page, "Còn hỏi được không?")
        self.wait(lambda: "đã hết hạn" in self.text(page))
        self.assertEqual(page.send_button.cget("state"), "disabled")
        client.ask_stream = good
        self.click(page, "Hỏi trong cuộc trò chuyện mới")
        self.wait(lambda: "Trả lời đầy đủ" in self.text(page))
        self.assertEqual(page.current_id, "n1")
        self.assertEqual(page.send_button.cget("state"), "normal")

    def test_deleted_conversation_leaves_the_list(self):
        client = FakeChatbotClient()
        client.get_conversation = mock.Mock(side_effect=ChatbotNotFound("Không tìm thấy cuộc trò chuyện.", 404))
        page = self.open_page(client)
        page.open_conversation("c1")
        self.wait(lambda: page.notice.message)
        self.assertEqual(page.list.buttons, {})

    def test_unexpected_error_does_not_lock_the_page(self):
        client = FakeChatbotClient()
        client.ask_stream = mock.Mock(side_effect=KeyError("lạ"))
        page = self.open_page(client)
        with self.assertLogs("gui.chat_window", "ERROR"):
            self.ask(page)
            self.wait(lambda: "Thử lại" in self.text(page))
        self.assertEqual(page.send_button.cget("state"), "normal")


class ChatConnectionTests(ChatTestCase):
    def test_auth_error_offers_logout(self):
        client = FakeChatbotClient()
        client.connect = mock.Mock(side_effect=ChatbotAuthError("Phiên đăng nhập đã hết hạn", 401))
        logout = mock.Mock()
        page = self.open_page(client, ready=False, app=SimpleNamespace(logout=logout))
        self.wait(lambda: page.connection == "auth")
        self.assertIn("hết hạn", page.notice.message)
        self.assertEqual(page.send_button.cget("state"), "disabled")
        page.notice.button.invoke()
        logout.assert_called_once_with()

    def test_missing_token_is_explained_without_network(self):
        page = self.open_page(token=None, ready=False)
        self.assertEqual(page.connection, "auth")
        self.assertEqual(self.client.calls, [])

    def test_reconnects_by_itself_while_visible(self):
        client = FakeChatbotClient()
        good, attempts = client.connect, []

        def flaky():
            attempts.append(1)
            if len(attempts) < 3:
                raise ChatbotUnavailable("Không kết nối được máy chủ Chatbot")
            return good()

        client.connect = flaky
        with mock.patch.object(chat_window, "RETRY_SECONDS", (0.1,)):
            page = self.open_page(client, ready=False)
            self.wait(lambda: page.connection == "ok" and page.list.buttons)
        self.assertEqual(len(attempts), 3)
        self.assertEqual(page.notice.message, "")                         # thông báo mất kết nối tự ẩn

    def test_no_retry_while_hidden(self):
        client = FakeChatbotClient()
        client.connect = mock.Mock(side_effect=ChatbotUnavailable("Không kết nối được"))
        with mock.patch.object(chat_window, "RETRY_SECONDS", (0.2,)):
            page = self.open_page(client, ready=False)
            self.wait(lambda: page.connection == "offline")
            page.on_hide()
            before = client.connect.call_count
            self.settle(0.6)
            self.assertEqual(client.connect.call_count, before)
            page.on_show()                                                # quay lại trang: thử ngay
            self.wait(lambda: client.connect.call_count > before)

    def test_wrong_config_can_be_checked_again(self):
        self.client = FakeChatbotClient()
        with mock.patch.object(self, "make_client", side_effect=ChatbotConfigError("CHATBOT_API_URL không hợp lệ")):
            page = self.open_page(self.client, ready=False)
        self.assertEqual(page.connection, "config")
        self.assertIn("CHATBOT_API_URL", page.notice.message)
        with mock.patch.object(chat_window.ChatbotClient, "from_env", return_value=self.client):
            page.notice.button.invoke()
            self.wait(lambda: page.connection == "ok")

    def test_closing_page_stops_the_answer(self):
        client = FakeChatbotClient()
        started = threading.Event()

        def ask(_cid, _question, on_event, should_stop=lambda: False):  # pylint: disable=unused-argument
            started.set()
            client.cancelled.wait(5)
            return None
        client.ask_stream = ask
        page = self.open_page(client)
        self.ask(page)
        self.wait(started.is_set)
        page.destroy()
        self.assertTrue(client.cancelled.is_set())


class ChatAdminTests(ChatTestCase):
    def test_admin_view_all_is_read_only(self):
        """Server bật CHAT_ADMIN_VIEW + tài khoản Admin -> công tắc hiện; hội thoại người khác chỉ đọc."""
        page = self.open_page(FakeChatbotClient(admin_view=True), permission="Admin")
        self.settle(0.1)
        self.assertTrue(page.admin_allowed)
        self.assertTrue(page.admin_switch.winfo_ismapped())
        page.admin_switch.select()
        page._toggle_admin()
        self.wait(lambda: len(page.list.buttons) == 2)
        # Tên chủ hội thoại lấy từ CSDL của app
        self.assertIn("Người dùng · ", page.list.buttons["c9"].cget("text"))

        page.open_conversation("c9")
        self.wait(lambda: "Bí mật của U002" in self.text(page))
        self.assertIn("user@example.com", page.status_label.cget("text"))   # email đầy đủ ở dòng trạng thái
        self.assertIn(("admin_get", "c9"), self.client.calls)
        self.assertEqual(page.send_button.cget("state"), "disabled")
        self.assertEqual(page.rename_button.cget("state"), "disabled")
        self.assertIn("chỉ đọc", page.status_label.cget("text"))
        self.assertNotIn("**", self.text(page))

        # Tắt công tắc -> quay về danh sách của mình, hết chế độ chỉ đọc
        page.admin_switch.deselect()
        page._toggle_admin()
        self.wait(lambda: len(page.list.buttons) == 1)
        self.assertFalse(page._read_only)
        self.assertEqual(page.send_button.cget("state"), "normal")
        self.assertEqual(page.notice.message, "")

    def test_admin_switch_hidden_for_normal_user(self):
        """Server bật admin_view nhưng tài khoản chỉ là User -> không hiện công tắc."""
        page = self.open_page(FakeChatbotClient(admin_view=True), permission="User")
        self.assertFalse(page.admin_allowed)
        self.assertFalse(page.admin_switch.winfo_ismapped())


class ChatWidgetTests(GuiTestCase):
    def test_notice_bar_settles_at_every_width(self):
        """Lỗi từng gặp: bề rộng chữ đo theo chính nhãn -> thanh nhảy 1 <-> 2 dòng không dừng, treo giao diện."""
        host = chat_window.ctk.CTkFrame(self.root, width=700, height=200)
        host.pack()
        host.grid_propagate(False)
        host.grid_columnconfigure(0, weight=1)
        bar = chat_widgets.NoticeBar(host, row=0, column=0, sticky="ew")
        try:
            bar.show("Không kết nối được máy chủ Chatbot tại http://172.16.34.250:8090. Kiểm tra mạng, máy chủ "
                     "Chatbot đã chạy và địa chỉ trong CHATBOT_API_URL.", "error", "Thử lại", lambda: None)
            changes = []
            original = bar.label.configure
            bar.label.configure = lambda **options: (changes.append(options), original(**options))
            for width in range(420, 1000, 20):
                host.configure(width=width)
                self.settle(0.03)
                changes.clear()
                self.settle(0.03)
                self.assertEqual(changes, [], f"Thanh thông báo chưa đứng yên ở bề rộng {width}")
            self.assert_no_tk_errors()
        finally:
            host.destroy()

    def test_search_ignores_case_and_accents(self):
        opened = []
        chats = chat_widgets.ConversationList(self.root, on_open=opened.append, describe=lambda conv: "09:00")
        chats.pack()
        now = datetime.now()
        try:
            chats.set_items([
                {"id": "a", "title": "Thống kê LỖI tem", "last_activity_at": now.isoformat()},
                {"id": "b", "title": "Đổi ca làm việc", "last_activity_at": (now - timedelta(days=1)).isoformat()},
                {"id": "c", "title": None, "last_activity_at": None}])
            self.assertEqual(list(chats.buttons), ["a", "b", "c"])
            for keyword, expected in (("loi TEM", ["a"]), ("doi ca", ["b"]), ("không có", []), ("", ["a", "b", "c"])):
                chats.search.delete(0, "end")
                chats.search.insert(0, keyword)
                chats._render()
                self.assertEqual(list(chats.buttons), expected, keyword)
            chats.buttons["b"].invoke()
            self.assertEqual(opened, ["b"])
            self.assert_no_tk_errors()
        finally:
            chats.destroy()

    def test_composer_grows_with_text_up_to_a_limit(self):
        composer = chat_widgets.Composer(self.root, on_send=lambda: None, on_stop=lambda: None)
        composer.pack(fill="x")
        try:
            self.settle(0.1)
            heights = []
            for lines in (1, 3, 7, 30, 1):
                composer.set_text("\n".join(["dòng"] * lines))
                self.settle(0.15)
                heights.append(composer.textbox.cget("height"))
            self.assertLess(heights[0], heights[1])
            self.assertLess(heights[1], heights[2])
            self.assertLessEqual(heights[2], heights[3])
            self.assertEqual(heights[3], composer._height(chat_widgets.INPUT_MAX_LINES))
            self.assertEqual(heights[4], heights[0])
            self.assert_no_tk_errors()
        finally:
            composer.destroy()

    def test_time_helpers(self):
        now = datetime.now()
        self.assertEqual(chat_widgets.day_group(now.isoformat()), "Hôm nay")
        self.assertEqual(chat_widgets.day_group((now - timedelta(days=1)).isoformat()), "Hôm qua")
        self.assertEqual(chat_widgets.day_group((now - timedelta(days=60)).isoformat()), "Cũ hơn")
        for bad in (None, "", "không phải ngày", 5):
            self.assertIsNone(chat_widgets.parse_time(bad))
            self.assertEqual(chat_widgets.format_time(bad), "")


if __name__ == "__main__":
    unittest.main()
