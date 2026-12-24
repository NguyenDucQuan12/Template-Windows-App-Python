"""
Trang "Trò chuyện": hỏi đáp với Chatbot (dự án AI_chatbot) ngay trong app.

- Bên trái : danh sách cuộc trò chuyện CỦA NGƯỜI ĐANG ĐĂNG NHẬP + nút tạo mới / làm mới.
- Bên phải : nội dung cuộc trò chuyện, ô nhập câu hỏi. Câu trả lời hiện dần (stream) và được
  định dạng Markdown ngay khi đang hiện (đậm, danh sách, bảng, code, công thức – gui/markdown_view.py).

Xác thực: không cần đăng nhập lần nữa. Trang lấy token phiên đăng nhập hiện tại
(self.context.session.token) gửi cho Chatbot; Chatbot tra token trong CSDL của app
để biết là ai (xem services/chatbot_client.py). Người khác không thể xem hội thoại
của bạn vì server không tin user_id do client gửi.

Chế độ admin xem toàn bộ (CHỈ ĐỂ KIỂM THỬ): khi server Chatbot đặt CHAT_ADMIN_VIEW=true và tài
khoản có quyền Admin, thanh bên hiện công tắc "Xem tất cả". Hội thoại của người khác chỉ xem, không
hỏi tiếp/đổi tên/lưu trữ được. Quyết định cuối cùng nằm ở server (client không tự bật được).

Cấu hình: CHATBOT_API_URL trong tệp .env của app.
Mọi lệnh gọi mạng chạy nền bằng self.run_async; cập nhật giao diện qua self.ui.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

import customtkinter as ctk

from gui.base_page import BasePage
from gui.dpi import get_scaling
from gui.markdown_view import MarkdownRenderer
from services.chatbot_client import (ChatbotAuthError, ChatbotClient, ChatbotError, chatbot_url)
from utils.constants import COLOR, PERMISSION

logger = logging.getLogger(__name__)

TITLE_MAX = 60                      # tiêu đề tự đặt = 60 ký tự đầu của câu hỏi đầu tiên
NO_TITLE = "(Chưa có tiêu đề)"
STREAM_REDRAW_MS = 120              # vẽ lại Markdown của câu trả lời đang stream tối đa ~8 lần/giây


def _format_time(value: Any) -> str:
    """'2026-12-17T09:30:00' -> '17/12 09:30' (để nguyên nếu không đọc được)."""
    if not isinstance(value, str) or not value:
        return ""
    try:
        return datetime.fromisoformat(value).strftime("%d/%m %H:%M")
    except ValueError:
        return value


def _shorten(text: str, limit: int) -> str:
    """Cắt chữ dài, thêm dấu … (để vừa thanh bên)."""
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def format_sources(sources: List[Dict[str, Any]]) -> str:
    """Danh sách nguồn (chỉ nguồn được trích) -> vài dòng chữ dưới câu trả lời."""
    lines = []
    for src in sources or []:
        if not src.get("cited"):
            continue
        if src.get("type") == "database":
            lines.append(f"[{src.get('n')}] CSDL {src.get('database', '')} ({src.get('rows', 0)} dòng)")
        else:
            where = f" – {src['location']}" if src.get("location") else ""
            lines.append(f"[{src.get('n')}] {src.get('file_name') or src.get('file', '')}{where}")
    return "\n".join(lines)


class ChatPage(BasePage):
    """Trang hỏi đáp với Chatbot."""

    def __init__(self, parent, database_service=None, app_context=None):
        super().__init__(parent, database_service, app_context=app_context)
        self.client: Optional[ChatbotClient] = None
        self.conversations: List[Dict[str, Any]] = []
        self.current_id: Optional[str] = None
        self.me: Optional[Dict[str, Any]] = None          # kết quả /me (ai đang dùng, có quyền admin xem không)
        self.admin_allowed = False
        self.admin_mode = False
        self._read_only = False                             # đang xem hội thoại người khác (admin)
        self._user_labels: Dict[str, str] = {}              # "app:<UserId>" -> "Tên (email)"
        self._buttons: Dict[str, ctk.CTkButton] = {}
        self._busy = False                                  # đang chờ câu trả lời
        self._loaded_once = False
        self._stream_text = ""
        self._answer_mark = "answer_start"                  # vị trí bắt đầu câu trả lời đang stream

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_chat_area()
        self.md = MarkdownRenderer(self.messages._textbox,          # pylint: disable=protected-access
                                   scaling=get_scaling(self), mode=ctk.get_appearance_mode())

        if chatbot_url():
            self.client = ChatbotClient.from_env(self._current_token)
        else:
            self._set_status("Chưa cấu hình CHATBOT_API_URL trong tệp .env của app – trang này chưa dùng được.",
                             error=True)
            self._set_input_state(False)

    # ------------------------------------------------------------ giao diện
    def _build_sidebar(self) -> None:
        side = ctk.CTkFrame(self, width=260)
        side.grid(row=0, column=0, sticky="nsew", padx=(10, 5), pady=10)
        side.grid_rowconfigure(3, weight=1)
        side.grid_columnconfigure(0, weight=1)

        self.new_button = ctk.CTkButton(side, text="+ Cuộc trò chuyện mới", command=self.new_conversation)
        self.new_button.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        self.refresh_button = ctk.CTkButton(side, text="Làm mới danh sách", fg_color="transparent",
                                            border_width=1, text_color=("gray10", "gray90"),
                                            command=self.load_conversations)
        self.refresh_button.grid(row=1, column=0, sticky="ew", padx=8, pady=4)
        # Chỉ hiện khi server cho phép (grid trong _apply_me)
        self.admin_switch = ctk.CTkSwitch(side, text="Xem tất cả (admin – kiểm thử)", command=self._toggle_admin,
                                          progress_color=COLOR["DANGER_BUTTON_COLOR"])
        self.list_frame = ctk.CTkScrollableFrame(side, label_text="Cuộc trò chuyện của bạn")
        self.list_frame.grid(row=3, column=0, sticky="nsew", padx=4, pady=(4, 8))
        self.list_frame.grid_columnconfigure(0, weight=1)

    def _build_chat_area(self) -> None:
        area = ctk.CTkFrame(self)
        area.grid(row=0, column=1, sticky="nsew", padx=(5, 10), pady=10)
        area.grid_columnconfigure(0, weight=1)
        area.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(area, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 0))
        header.grid_columnconfigure(0, weight=1)
        self.title_label = ctk.CTkLabel(header, text="Chọn hoặc tạo một cuộc trò chuyện", anchor="w",
                                        font=ctk.CTkFont(size=16, weight="bold"))
        self.title_label.grid(row=0, column=0, sticky="ew")
        self.rename_button = ctk.CTkButton(header, text="Đổi tên", width=90, command=self.rename_current,
                                           state="disabled")
        self.rename_button.grid(row=0, column=1, padx=4)
        self.archive_button = ctk.CTkButton(header, text="Lưu trữ", width=90, command=self.archive_current,
                                            fg_color=COLOR["DANGER_BUTTON_COLOR"], state="disabled")
        self.archive_button.grid(row=0, column=2, padx=(4, 0))

        self.messages = ctk.CTkTextbox(area, wrap="word", state="disabled")
        self.messages.grid(row=1, column=0, sticky="nsew", padx=8, pady=8)

        self.status_label = ctk.CTkLabel(area, text="", anchor="w", text_color=COLOR["DISABLED_COLOR"])
        self.status_label.grid(row=2, column=0, sticky="ew", padx=10)

        bottom = ctk.CTkFrame(area, fg_color="transparent")
        bottom.grid(row=3, column=0, sticky="ew", padx=8, pady=(0, 8))
        bottom.grid_columnconfigure(0, weight=1)
        self.input_box = ctk.CTkTextbox(bottom, height=70, wrap="word")
        self.input_box.grid(row=0, column=0, sticky="ew")
        self.input_box.bind("<Return>", self._on_enter)
        self.send_button = ctk.CTkButton(bottom, text="Gửi", width=90, command=self.send)
        self.send_button.grid(row=0, column=1, padx=(8, 0), sticky="ns")
        ctk.CTkLabel(bottom, text="Enter: gửi · Shift+Enter: xuống dòng", anchor="w",
                     text_color=COLOR["DISABLED_COLOR"], font=ctk.CTkFont(size=11)).grid(
            row=1, column=0, sticky="w")

    # ------------------------------------------------------------ DPI / sáng tối
    def _set_scaling(self, new_widget_scaling, new_window_scaling):
        """CustomTkinter gọi khi đổi tỉ lệ màn hình: co giãn phông/lề của phần Markdown theo."""
        super()._set_scaling(new_widget_scaling, new_window_scaling)
        if getattr(self, "md", None) is not None:
            self.md.apply_style(scaling=new_widget_scaling)

    def _set_appearance_mode(self, mode_string):
        """CustomTkinter gọi khi đổi Light/Dark: đổi bảng màu của phần Markdown."""
        super()._set_appearance_mode(mode_string)
        if getattr(self, "md", None) is not None:
            self.md.apply_style(mode=mode_string)

    # ------------------------------------------------------------ tiện ích
    def _current_token(self) -> Optional[str]:
        session = getattr(self.context, "session", None) if self.context is not None else None
        return getattr(session, "token", None)

    def _has_token(self) -> bool:
        """Phiên hiện tại có token chưa (không có thì không gọi mạng, chỉ hướng dẫn)."""
        if self._current_token():
            return True
        self._set_status("Phiên đăng nhập này không có token nên chưa dùng được Trò chuyện. "
                         "Hãy đăng xuất rồi đăng nhập lại.", error=True)
        return False

    def _my_owner(self) -> Optional[str]:
        return ((self.me or {}).get("user") or {}).get("owner")

    def _set_status(self, text: str, error: bool = False) -> None:
        self.status_label.configure(text=text,
                                    text_color=COLOR["ERROR_COLOR"] if error else COLOR["DISABLED_COLOR"])

    def _set_input_state(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        self.send_button.configure(state=state)
        self.new_button.configure(state=state)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        ready = not busy and self.client is not None
        self._set_input_state(ready)
        if self._read_only:
            self.send_button.configure(state="disabled")
        can_edit = self.current_id is not None and ready and not self._read_only
        self.rename_button.configure(state="normal" if can_edit else "disabled")
        self.archive_button.configure(state="normal" if can_edit else "disabled")

    def _write(self, func, *args) -> None:
        """Ô hội thoại để chế độ chỉ đọc; mở ra để ghi rồi khóa lại."""
        self.messages.configure(state="normal")
        try:
            func(*args)
        finally:
            self.messages.configure(state="disabled")
            self.messages.see("end")

    def _clear_messages(self) -> None:
        self._write(self.messages.delete, "1.0", "end")

    # ------------------------------------------------------------ vẽ tin nhắn
    def _draw_user(self, text: str) -> None:
        self.md.write("Bạn\n", "md_user", bold=True)
        self.md.write(f"{text}\n")
        self.md.gap()

    def _draw_bot_label(self) -> None:
        self.md.write("Chatbot\n", "md_heading", bold=True)

    def _draw_extras(self, sources=None, warnings=None) -> None:
        cited = format_sources(sources or [])
        if cited:
            self.md.write(f"Nguồn:\n{cited}\n", "md_muted", small=True)
        for warning in warnings or []:
            self.md.write(f"⚠ {warning}\n", "md_warn", small=True)
        self.md.gap()

    def _draw_bot(self, text: str, sources=None, warnings=None) -> None:
        self._draw_bot_label()
        self.md.render(text)
        self._draw_extras(sources, warnings)

    def _handle_error(self, error: BaseException) -> None:
        """Lỗi từ luồng nền -> thông báo phù hợp (đăng nhập lại / mất kết nối / lỗi khác)."""
        if isinstance(error, ChatbotAuthError):
            self._set_status(str(error), error=True)
            self.show_warning("Trò chuyện", str(error))
        elif isinstance(error, ChatbotError):
            self._set_status(str(error), error=True)
            self.show_error("Trò chuyện", str(error))
        else:
            logger.error("Lỗi không mong đợi ở trang Trò chuyện: %s", type(error).__name__)
            self._set_status("Có lỗi không mong đợi. Xem log để biết thêm.", error=True)
            self.show_error("Trò chuyện", "Có lỗi không mong đợi khi gọi Chatbot.")

    # ------------------------------------------------------------ vòng đời
    def on_show(self) -> None:
        if self._loaded_once or self.client is None or not self._has_token():
            return
        self._loaded_once = True
        self._set_status("Đang tải danh sách cuộc trò chuyện...")
        self.run_async(self._init_worker, on_success=self._on_init, on_error=self._handle_error, name="ChatInit")

    def _init_worker(self) -> Dict[str, Any]:
        """LUỒNG NỀN: hỏi server mình là ai (có quyền admin xem không) + danh sách của mình."""
        return {"me": self.client.me(), "items": self.client.list_conversations()}

    def _on_init(self, result: Dict[str, Any]) -> None:
        self.me = result.get("me") or {}
        is_admin = getattr(self.context, "permission", None) == PERMISSION["ADMIN"]
        self.admin_allowed = bool(self.me.get("admin_view")) and is_admin
        if self.admin_allowed:
            self.admin_switch.grid(row=2, column=0, sticky="w", padx=10, pady=(4, 0))
        self._show_conversations(result.get("items") or [])

    # ------------------------------------------------------------ danh sách
    def load_conversations(self) -> None:
        if self.client is None or not self._has_token():
            return
        self._set_status("Đang tải danh sách cuộc trò chuyện...")
        worker = self._admin_list_worker if self.admin_mode else self.client.list_conversations
        self.run_async(worker, on_success=self._show_conversations, on_error=self._handle_error, name="ChatList")

    def _admin_list_worker(self) -> List[Dict[str, Any]]:
        """LUỒNG NỀN: mọi cuộc trò chuyện + (lần đầu) bảng tên người dùng từ CSDL của app."""
        items = self.client.admin_list_conversations()
        if not self._user_labels and self.db is not None:
            self._user_labels = self._load_user_labels()
        return items

    def _load_user_labels(self) -> Dict[str, str]:
        """'app:<UserId>' -> 'Tên (email)' để admin biết hội thoại của ai (lỗi thì bỏ qua)."""
        me_user = (self.me or {}).get("user") or {}
        owner, user_id = me_user.get("owner") or "", me_user.get("user_id") or ""
        prefix = owner[:-len(user_id)] if user_id and owner.endswith(user_id) else "app:"
        try:
            result = self.db.get_information_all_user()
        except Exception:  # pylint: disable=broad-except
            logger.warning("Không lấy được danh sách người dùng để hiển thị tên")
            return {}
        if not isinstance(result, dict) or result.get("success") is not True:
            return {}
        labels = {}
        for row in result.get("data") or []:
            if len(row) >= 3:
                labels[f"{prefix}{row[0]}"] = f"{row[1]} ({row[2]})"
        return labels

    def _owner_label(self, owner: str) -> str:
        if owner == self._my_owner():
            return "Bạn"
        return self._user_labels.get(owner, owner)

    def _toggle_admin(self) -> None:
        self.admin_mode = bool(self.admin_switch.get()) and self.admin_allowed
        self.list_frame.configure(label_text="Tất cả cuộc trò chuyện (admin)" if self.admin_mode
                                  else "Cuộc trò chuyện của bạn")
        if not self.admin_mode and self._read_only:
            self.new_conversation()
        self.load_conversations()

    def _show_conversations(self, items: List[Dict[str, Any]]) -> None:
        self.conversations = items
        for button in self._buttons.values():
            button.destroy()
        self._buttons.clear()
        for row, conv in enumerate(items):
            title = (conv.get("title") or NO_TITLE)[:40]
            when = _format_time(conv.get("last_activity_at"))
            if self.admin_mode:
                # Dòng 2: tên chủ hội thoại (bỏ email cho gọn, email xem ở thanh trạng thái khi mở)
                owner = self._owner_label(conv.get("user_id", "")).split(" (")[0]
                state = "" if conv.get("is_active", True) else " · lưu trữ"
                text = f"{title}\n{_shorten(owner, 18)} · {when}{state}"
            else:
                text = f"{title}\n{when}"
            button = ctk.CTkButton(self.list_frame, text=text, anchor="w", height=44,
                                   fg_color="transparent", text_color=("gray10", "gray90"),
                                   hover_color=("gray80", "gray30"),
                                   command=lambda cid=conv["id"]: self.open_conversation(cid))
            label = getattr(button, "_text_label", None)     # nhãn chữ bên trong nút (CTk không có tùy chọn)
            if label is not None:
                label.configure(justify="left")              # 2 dòng canh trái thay vì canh giữa
            button.grid(row=row, column=0, sticky="ew", padx=2, pady=2)
            self._buttons[conv["id"]] = button
        self._highlight()
        self._set_status(f"{len(items)} cuộc trò chuyện." if items else "Chưa có cuộc trò chuyện nào – hãy đặt câu hỏi.")

    def _highlight(self) -> None:
        for cid, button in self._buttons.items():
            button.configure(fg_color=COLOR["SELECTED_COLOR"] if cid == self.current_id else "transparent")

    # ------------------------------------------------------------ một cuộc trò chuyện
    def new_conversation(self) -> None:
        """Bắt đầu cuộc trò chuyện mới: tạo trên server khi gửi câu hỏi đầu tiên."""
        if self._busy:
            return
        self.current_id = None
        self._read_only = False
        self._clear_messages()
        self.title_label.configure(text="Cuộc trò chuyện mới")
        self._highlight()
        self._set_busy(False)
        self.input_box.focus_set()

    def open_conversation(self, conversation_id: str) -> None:
        if self._busy or self.client is None:
            return
        conv = next((c for c in self.conversations if c.get("id") == conversation_id), {})
        others = self.admin_mode and conv.get("user_id") not in (None, self._my_owner())
        fetch = self.client.admin_get_conversation if others else self.client.get_conversation
        self._set_status("Đang tải cuộc trò chuyện...")
        self.run_async(fetch, conversation_id, on_success=lambda data: self._show_conversation(data, others),
                       on_error=self._handle_error, name="ChatOpen")

    def _show_conversation(self, data: Dict[str, Any], read_only: bool = False) -> None:
        conv = data.get("conversation") or {}
        self.current_id = conv.get("id")
        self._read_only = read_only
        self.title_label.configure(text=conv.get("title") or NO_TITLE)

        def draw():
            self.messages.delete("1.0", "end")
            for message in data.get("messages") or []:
                if message.get("role") == "user":
                    self._draw_user(message.get("content", ""))
                else:
                    self._draw_bot(message.get("content", ""), message.get("sources"), message.get("warnings"))
            if not conv.get("is_active", True):
                self.md.write("Cuộc trò chuyện này đã bị vô hiệu hóa – hãy tạo cuộc trò chuyện mới để hỏi tiếp.\n",
                              "md_warn", small=True)

        self._write(draw)
        self._highlight()
        self._set_busy(False)
        if read_only:
            self._set_status(f"Đang xem hội thoại của {self._owner_label(conv.get('user_id', ''))} "
                             "(chỉ đọc – chế độ admin).", error=True)
        else:
            self._set_status("")

    # ------------------------------------------------------------ gửi câu hỏi
    def _on_enter(self, event) -> Optional[str]:
        if event.state & 0x0001:            # Shift đang giữ -> xuống dòng bình thường
            return None
        self.send()
        return "break"                      # không chèn ký tự xuống dòng

    def send(self) -> None:
        question = self.input_box.get("1.0", "end").strip()
        if not question or self._busy or self._read_only or self.client is None or not self._has_token():
            return
        self.input_box.delete("1.0", "end")
        self._set_busy(True)
        self._stream_text = ""

        def draw():
            self._draw_user(question)
            self._draw_bot_label()
            text = self.messages._textbox                     # pylint: disable=protected-access
            text.mark_set(self._answer_mark, "end-1c")
            text.mark_gravity(self._answer_mark, "left")

        self._write(draw)
        self._set_status("Đang gửi câu hỏi...")
        self.run_async(self._ask_worker, self.current_id, question, on_success=self._on_answer_done,
                       on_error=self._on_answer_error, name="ChatAsk")

    def _ask_worker(self, conversation_id: Optional[str], question: str) -> Dict[str, Any]:
        """LUỒNG NỀN: tạo cuộc trò chuyện nếu cần, rồi hỏi và nhận stream."""
        created = None
        if conversation_id is None:
            created = self.client.create_conversation(question[:TITLE_MAX])
            conversation_id = created["id"]
        final = self.client.ask_stream(
            conversation_id, question,
            on_event=lambda kind, data: self.ui(self._on_stream_event, kind, data),
            should_stop=lambda: not self.is_alive)
        return {"conversation_id": conversation_id, "created": created, "final": final}

    def _on_stream_event(self, kind: str, data: Dict[str, Any]) -> None:
        text = data.get("text", "")
        if kind == "status":
            self._set_status(text)
        elif kind in ("delta", "reset"):
            self._stream_text = self._stream_text + text if kind == "delta" else text
            # Không vẽ lại sau MỖI mẩu chữ (có thể hàng trăm mẩu): gom lại, vẽ tối đa ~8 lần/giây
            self.debounce("chat_stream", STREAM_REDRAW_MS, self._redraw_stream)

    def _replace_answer(self, draw) -> None:
        """Xóa phần câu trả lời đang hiện (từ mốc answer_start) rồi vẽ lại."""
        def run():
            self.messages._textbox.delete(self._answer_mark, "end")    # pylint: disable=protected-access
            draw()
        self._write(run)

    def _redraw_stream(self) -> None:
        if self._busy:
            self._replace_answer(lambda: self.md.render(self._stream_text))

    def _on_answer_done(self, result: Dict[str, Any]) -> None:
        self.cancel_debounce("chat_stream")
        final = result.get("final") or {}
        answer = final.get("answer") or self._stream_text
        self._replace_answer(lambda: (self.md.render(answer),
                                      self._draw_extras(final.get("sources"), final.get("warnings"))))
        self.current_id = result.get("conversation_id")
        if result.get("created"):
            self.title_label.configure(text=result["created"].get("title") or NO_TITLE)
            self.load_conversations()           # có cuộc trò chuyện mới -> nạp lại danh sách
        self._set_busy(False)
        self._set_status("")

    def _on_answer_error(self, error: BaseException) -> None:
        self.cancel_debounce("chat_stream")
        self._replace_answer(lambda: (self.md.render(self._stream_text) if self._stream_text else None,
                                      self.md.write("(Không nhận được câu trả lời)\n", "md_warn", small=True)))
        self._set_busy(False)
        self._handle_error(error)

    # ------------------------------------------------------------ đổi tên / lưu trữ
    def rename_current(self) -> None:
        if self.current_id is None or self._busy or self._read_only:
            return
        dialog = ctk.CTkInputDialog(text="Tiêu đề mới:", title="Đổi tên cuộc trò chuyện")
        title = (dialog.get_input() or "").strip()
        if not title:
            return
        self.run_async(self.client.rename, self.current_id, title[:200],
                       on_success=lambda conv: (self.title_label.configure(text=conv.get("title") or NO_TITLE),
                                                self.load_conversations()),
                       on_error=self._handle_error, name="ChatRename")

    def archive_current(self) -> None:
        if self.current_id is None or self._busy or self._read_only:
            return
        if not self.ask_yes_no("Lưu trữ", "Lưu trữ cuộc trò chuyện này? Bạn sẽ không hỏi tiếp được trong đó."):
            return
        self.run_async(self.client.disable, self.current_id,
                       on_success=lambda _conv: (self.new_conversation(), self.load_conversations()),
                       on_error=self._handle_error, name="ChatArchive")
