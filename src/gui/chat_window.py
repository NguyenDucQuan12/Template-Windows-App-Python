"""
Trang "Trò chuyện": hỏi đáp với Chatbot (dự án AI_chatbot) ngay trong app.

- Bên trái : danh sách cuộc trò chuyện CỦA NGƯỜI ĐANG ĐĂNG NHẬP (tìm kiếm, nhóm theo ngày), trạng thái kết nối.
- Bên phải : nội dung cuộc trò chuyện, ô nhập câu hỏi. Câu trả lời hiện dần (stream) và được
  định dạng Markdown ngay khi đang hiện (đậm, danh sách, bảng, code, công thức – gui/markdown_view.py).
  Các khối giao diện con nằm ở gui/chat_widgets.py.

Xác thực: không cần đăng nhập lần nữa. Trang lấy token phiên đăng nhập hiện tại
(self.context.session.token) gửi cho Chatbot; Chatbot tra token trong CSDL của app
để biết là ai (xem services/chatbot_client.py). Người khác không thể xem hội thoại
của bạn vì server không tin user_id do client gửi.

Xử lý lỗi:
- Lỗi hiện ở thanh thông báo trong trang (có nút xử lý), không bật hộp thoại chặn thao tác.
- Mất kết nối: tự thử kết nối lại khi trang đang mở (RETRY_SECONDS), có nút "Thử lại".
- Hỏi mà lỗi: câu hỏi KHÔNG mất, phần đã trả lời được giữ lại kèm nút "Thử lại".
- Mỗi câu hỏi là một _Ask; mỗi lần mở/tải danh sách có số thứ tự: kết quả về muộn của thao tác cũ bị bỏ qua.

Chế độ admin xem toàn bộ (CHỈ ĐỂ KIỂM THỬ): khi server Chatbot đặt CHAT_ADMIN_VIEW=true và tài
khoản có quyền Admin, thanh bên hiện công tắc "Xem tất cả". Hội thoại của người khác chỉ xem, không
hỏi tiếp/đổi tên/lưu trữ được. Quyết định cuối cùng nằm ở server (client không tự bật được).

Cấu hình: CHATBOT_API_URL trong tệp .env của app (đổi máy chủ: docs/HUONG_DAN_CHATBOT.md).
Mọi lệnh gọi mạng chạy nền bằng self._call; cập nhật giao diện qua self.ui.
"""
from __future__ import annotations

import logging
import threading
import time
import tkinter as tk
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

import customtkinter as ctk

from gui.base_page import BasePage
from gui.chat_widgets import (HOVER_COLOR, MAX_QUESTION, MUTED_COLOR, NO_TITLE, TEXT_COLOR, Composer,
                              ConversationList, NoticeBar, format_sources, format_time)
from gui.dpi import get_scaling
from gui.markdown_view import MarkdownRenderer
from services.chatbot_client import (ChatbotAuthError, ChatbotClient, ChatbotClosed, ChatbotConfigError,
                                     ChatbotError, ChatbotNotFound, ChatbotUnavailable)
from utils.constants import COLOR, PERMISSION

logger = logging.getLogger(__name__)

TITLE_MAX = 60                      # tiêu đề tự đặt = 60 ký tự đầu của câu hỏi đầu tiên
HISTORY_TURNS = 30                  # mở một cuộc trò chuyện: chỉ tải bấy nhiêu lượt gần nhất trước
STREAM_REDRAW_MS = 90               # vẽ lại câu trả lời đang stream: nhanh nhất ~11 lần/giây
SLOW_SECONDS = 60                   # chờ lâu hơn thì nhắc người dùng có thể bấm Dừng
RETRY_SECONDS = (10, 20, 40, 60)    # khoảng cách giữa các lần tự kết nối lại

# Câu gợi ý ở màn hình trống (bấm vào thì điền sẵn vào ô nhập, chưa gửi)
SUGGESTIONS = (
    "Bạn có thể giúp tôi những việc gì?",
    "Bạn có thể tra cứu những tài liệu và dữ liệu nào?",
    "Tóm tắt giúp tôi nội dung chính của tài liệu ",
)

# Trạng thái kết nối -> (màu chấm, chữ)
CONNECTION = {
    "idle": (COLOR["DISABLED_COLOR"], "Chưa kết nối"),
    "connecting": (COLOR["WARNING_COLOR"], "Đang kết nối..."),
    "ok": (COLOR["SUCCESS_COLOR"], "Đã kết nối"),
    "offline": (COLOR["ERROR_COLOR"], "Mất kết nối"),
    "auth": (COLOR["ERROR_COLOR"], "Cần đăng nhập lại"),
    "config": (COLOR["ERROR_COLOR"], "Chưa cấu hình đúng"),
}

QUESTION_MARK = "question_start"    # mốc đầu câu hỏi cuối cùng (để vẽ lại khi hỏi lại)
ANSWER_MARK = "answer_start"        # mốc đầu câu trả lời đang stream


@dataclass(eq=False)
class _Ask:
    """Một câu hỏi đang được trả lời (hoặc vừa lỗi)."""

    question: str
    conversation_id: Optional[str]
    client: ChatbotClient                               # client đã dùng để hỏi (cấu hình có thể được nạp lại)
    text: str = ""                                      # phần câu trả lời đã nhận
    status: str = "Đang gửi câu hỏi..."
    started: float = field(default_factory=time.monotonic)
    asked_at: datetime = field(default_factory=datetime.now)
    stop: threading.Event = field(default_factory=threading.Event)
    failure: str = ""                                   # lý do không có câu trả lời trọn vẹn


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
        self.connection = "idle"
        self._visible = False
        self._read_only = False                             # đang xem hội thoại người khác (admin)
        self._closed = False                                # cuộc trò chuyện đang mở đã lưu trữ/hết hạn
        self._user_labels: Dict[str, str] = {}              # "app:<UserId>" -> "Tên (email)"
        self._ask: Optional[_Ask] = None                    # câu đang chờ trả lời
        self._failed: Optional[_Ask] = None                 # câu vừa lỗi, nằm cuối khung (còn nút Thử lại)
        self._view = 0                                      # số thứ tự nội dung đang xem
        self._list_request = 0
        self._retry_id: Optional[str] = None
        self._retry_count = 0
        self._redraw_id: Optional[str] = None
        self._redraw_cost = 0.0                             # giây của lần vẽ gần nhất
        self._notice_about_connection = False
        self._flash_until = 0.0                             # tới lúc này thì dòng trạng thái còn giữ thông báo ngắn

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_chat_area()
        self._text = self.messages._textbox                 # pylint: disable=protected-access
        self.md = MarkdownRenderer(self._text, scaling=get_scaling(self), mode=ctk.get_appearance_mode())
        self._watch_scroll()
        self._show_welcome()
        self._refresh_controls()

    # ------------------------------------------------------------ giao diện
    def _build_sidebar(self) -> None:
        side = ctk.CTkFrame(self, width=280)
        side.grid(row=0, column=0, sticky="nsew", padx=(10, 5), pady=10)
        side.grid_propagate(False)                          # giữ nguyên bề rộng, không co theo nội dung
        side.grid_rowconfigure(2, weight=1)
        side.grid_columnconfigure(0, weight=1)

        self.new_button = ctk.CTkButton(side, text="+  Cuộc trò chuyện mới", height=36, command=self.new_conversation)
        self.new_button.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        # Chỉ hiện khi server cho phép (grid trong _on_connected)
        self.admin_switch = ctk.CTkSwitch(side, text="Xem tất cả (admin – kiểm thử)", command=self._toggle_admin,
                                          progress_color=COLOR["DANGER_BUTTON_COLOR"])
        self.list = ConversationList(side, on_open=self.open_conversation, describe=self._describe)
        self.list.grid(row=2, column=0, sticky="nsew")

        footer = ctk.CTkFrame(side, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", padx=8, pady=(4, 6))
        footer.grid_columnconfigure(1, weight=1)
        self.connection_dot = ctk.CTkLabel(footer, text="●", width=16)
        self.connection_dot.grid(row=0, column=0)
        self.connection_label = ctk.CTkLabel(footer, text="", anchor="w", text_color=MUTED_COLOR,
                                             font=ctk.CTkFont(size=12))
        self.connection_label.grid(row=0, column=1, sticky="w", padx=(4, 0))
        self.refresh_button = ctk.CTkButton(footer, text="⟳  Làm mới", width=84, height=28, fg_color="transparent",
                                            border_width=1, text_color=TEXT_COLOR, hover_color=HOVER_COLOR,
                                            command=self.refresh)
        self.refresh_button.grid(row=0, column=2)

    def _build_chat_area(self) -> None:
        area = ctk.CTkFrame(self)
        area.grid(row=0, column=1, sticky="nsew", padx=(5, 10), pady=10)
        area.grid_columnconfigure(0, weight=1)
        area.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(area, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 4))
        header.grid_columnconfigure(0, weight=1)
        self.title_label = ctk.CTkLabel(header, text="Cuộc trò chuyện mới", anchor="w",
                                        font=ctk.CTkFont(size=16, weight="bold"))
        self.title_label.grid(row=0, column=0, sticky="ew")
        outline = {"height": 28, "fg_color": "transparent", "border_width": 1, "text_color": TEXT_COLOR,
                   "hover_color": HOVER_COLOR, "state": "disabled"}
        self.rename_button = ctk.CTkButton(header, text="Đổi tên", width=80, command=self.rename_current, **outline)
        self.rename_button.grid(row=0, column=1, padx=4)
        self.archive_button = ctk.CTkButton(header, text="Lưu trữ", width=80, command=self.archive_current, **outline)
        self.archive_button.grid(row=0, column=2, padx=(4, 0))

        self.notice = NoticeBar(area, row=1, column=0, sticky="ew", padx=8, pady=(0, 4))

        self.messages = ctk.CTkTextbox(area, wrap="word", state="disabled", padx=12, pady=8, spacing1=1, spacing3=2)
        self.messages.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 4))
        self.messages.bind("<Button-3>", self._show_menu)
        self.messages.bind("<Escape>", lambda _event: self.stop())
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="Sao chép phần đã chọn", command=self._copy_selection)
        self.menu.add_command(label="Sao chép toàn bộ cuộc trò chuyện",
                              command=lambda: self._copy(self._text.get("1.0", "end-1c").strip()))
        self.jump_button = ctk.CTkButton(self.messages, text="↓ Mới nhất", width=96, height=28, corner_radius=14,
                                         command=self._jump_to_end)

        self.status_label = ctk.CTkLabel(area, text="", anchor="w", height=20, text_color=MUTED_COLOR,
                                         font=ctk.CTkFont(size=12))
        self.status_label.grid(row=3, column=0, sticky="ew", padx=14)

        self.composer = Composer(area, on_send=self.send, on_stop=self.stop)
        self.composer.grid(row=4, column=0, sticky="ew", padx=8, pady=(0, 6))
        self.composer.textbox.bind("<Control-n>", self._on_new_shortcut)
        self.input_box, self.send_button = self.composer.textbox, self.composer.button

    def _on_new_shortcut(self, _event) -> str:
        self.new_conversation()
        return "break"                                      # Ctrl+N của Text là "xuống một dòng"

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

    # ------------------------------------------------------------ vòng đời
    def on_show(self) -> None:
        self._visible = True
        if self.connection in ("idle", "offline", "auth", "config"):
            self.connect()

    def on_hide(self) -> None:
        self._visible = False                               # câu đang hỏi vẫn chạy tiếp; chỉ ngừng tự kết nối lại
        self._cancel_retry()

    def cleanup(self) -> None:
        if self._ask is not None:
            self._ask.stop.set()
            self._ask.client.cancel()
        super().cleanup()

    # ------------------------------------------------------------ kết nối
    def connect(self) -> None:
        """Kiểm tra cấu hình, máy chủ và token rồi tải danh sách. Gọi lại được bất kỳ lúc nào."""
        self._cancel_retry()
        if self.connection == "connecting":
            return
        if self.client is None:
            try:
                self.client = ChatbotClient.from_env(self._current_token)
            except ChatbotError as error:
                self._on_connect_error(error)
                return
        if not self._current_token():
            self._on_connect_error(ChatbotAuthError(
                "Phiên đăng nhập này không có token nên chưa dùng được Trò chuyện. "
                "Hãy đăng xuất rồi đăng nhập lại.", 401))
            return
        self._set_connection("connecting")
        self._call(self.client.connect, on_success=self._on_connected, on_error=self._on_connect_error,
                   name="ChatConnect")

    def refresh(self) -> None:
        """Nút "Làm mới": đang kết nối tốt thì tải lại danh sách, không thì kết nối lại."""
        self._retry_count = 0
        if self.connection == "ok":
            self.load_conversations()
        else:
            self.connect()

    def _on_connected(self, info: Dict[str, Any]) -> None:
        first = self.me is None
        self.me = info or {}
        self._retry_count = 0
        self._set_connection("ok")
        if self._notice_about_connection:
            self.notice.hide()
        is_admin = getattr(self.context, "permission", None) == PERMISSION["ADMIN"]
        self.admin_allowed = bool(self.me.get("admin_view")) and is_admin
        if self.admin_allowed:
            self.admin_switch.grid(row=1, column=0, sticky="w", padx=10, pady=(4, 0))
        if first and self._is_blank():
            self._show_welcome()                            # vẽ lại để chào bằng tên
        self.load_conversations()

    def _on_connect_error(self, error: BaseException) -> None:
        self._handle_error(error, retry=self.connect)

    def _set_connection(self, state: str) -> None:
        self.connection = state
        color, text = CONNECTION[state]
        self.connection_dot.configure(text_color=color)
        self.connection_label.configure(text=text)
        self._refresh_controls()

    def _schedule_retry(self) -> None:
        """Tự kết nối lại sau một lúc (giãn dần). Chỉ khi trang đang mở, để không gọi mạng vô ích."""
        self._cancel_retry()
        if self._visible and self.connection == "offline":
            delay = RETRY_SECONDS[min(self._retry_count, len(RETRY_SECONDS) - 1)]
            self._retry_count += 1
            self._retry_id = self.later(int(delay * 1000), self.connect)

    def _cancel_retry(self) -> None:
        self.cancel_later(self._retry_id)
        self._retry_id = None

    # ------------------------------------------------------------ lỗi & thông báo
    def _call(self, func: Callable[..., Any], *args: Any, **options: Any) -> None:
        """Gọi mạng trong luồng nền. Lỗi được ghi gọn một dòng ở _handle_error thay vì cả traceback mỗi lần."""
        self.run_async(func, *args, log_errors=False, **options)

    def _notify(self, message: str, kind: str = "error", action: str = "",
                command: Optional[Callable[[], None]] = None, connection: bool = False) -> None:
        self._notice_about_connection = connection
        self.notice.show(message, kind, action, command)

    def _handle_error(self, error: BaseException, retry: Optional[Callable[[], None]] = None,
                      quiet: bool = False) -> None:
        """
        Lỗi từ luồng nền -> trạng thái kết nối + thông báo + nút xử lý phù hợp.
        quiet=True: chỗ gọi đã tự hiện thông báo (câu hỏi lỗi hiện ngay trong khung chat).
        """
        if isinstance(error, ChatbotError):                 # không ghi nội dung hội thoại vào nhật ký
            logger.warning("Trò chuyện: %s (HTTP %s)", type(error).__name__, error.status or "-")
        if isinstance(error, ChatbotAuthError):
            self._set_connection("auth")
            app = getattr(self.context, "app", None)
            logout = getattr(app, "logout", None)
            self._notify(str(error), "warning", "Đăng xuất" if callable(logout) else "", logout, connection=True)
        elif isinstance(error, ChatbotConfigError):
            self._set_connection("config")
            self._notify(str(error), "error", "Kiểm tra lại", self._reload_config, connection=True)
        elif isinstance(error, ChatbotUnavailable):
            self._set_connection("offline")
            self._schedule_retry()
            if not quiet:
                self._notify(str(error), "error", "Thử lại", retry or self.connect, connection=True)
        elif isinstance(error, ChatbotError):
            if self.connection == "connecting":             # máy chủ có trả lời nhưng báo lỗi khi kiểm tra
                self._set_connection("offline")
                self._schedule_retry()
            if not quiet:
                self._notify(str(error), "error", "Thử lại" if retry else "", retry)
        else:
            logger.error("Lỗi không mong đợi ở trang Trò chuyện", exc_info=error)
            if self.connection == "connecting":
                self._set_connection("offline")
            if not quiet:
                self._notify("Có lỗi không mong đợi khi gọi Chatbot. Xem tệp nhật ký để biết thêm.")

    def _reload_config(self) -> None:
        """Đọc lại cấu hình rồi kết nối (ví dụ máy chủ vừa được sửa .env và khởi động lại)."""
        self.client = None
        self.connect()

    def _set_status(self, text: str, error: bool = False) -> None:
        self.status_label.configure(text=text, text_color=COLOR["ERROR_COLOR"] if error else MUTED_COLOR)

    def _flash(self, text: str) -> None:
        """Thông báo ngắn ở dòng trạng thái, tự mất sau 3 giây."""
        self._set_status(text)
        self._flash_until = time.monotonic() + 3

        def clear() -> None:
            if self._ask is None:                           # đang trả lời thì _tick tự ghi lại dòng này
                self._set_status(self._idle_status(), error=self._read_only)

        self.debounce("chat_flash", 3000, clear)

    # ------------------------------------------------------------ tiện ích
    def _current_token(self) -> Optional[str]:
        session = getattr(self.context, "session", None) if self.context is not None else None
        return getattr(session, "token", None)

    def _my_owner(self) -> Optional[str]:
        return ((self.me or {}).get("user") or {}).get("owner")

    def _is_blank(self) -> bool:
        """Đang ở màn hình trống (chưa mở cuộc nào, chưa hỏi gì)."""
        return self.current_id is None and self._ask is None and self._failed is None

    def _idle_status(self) -> str:
        if self._read_only:
            conv = self._find(self.current_id) or {}
            return f"Đang xem hội thoại của {self._owner_label(conv.get('user_id', ''))} (chỉ đọc – chế độ admin)."
        return ""

    def _refresh_controls(self) -> None:
        """Bật/tắt nút theo trạng thái hiện tại (một nơi duy nhất, tránh nút bị kẹt)."""
        usable = self.connection not in ("auth", "config")
        if self._ask is not None:
            mode = "answering"
        else:
            mode = "ready" if usable and not self._read_only and not self._closed else "disabled"
        if self.composer.mode != mode:
            self.composer.set_mode(mode)
        self.new_button.configure(state="disabled" if self._ask is not None else "normal")
        editable = self.current_id is not None and self._ask is None and usable and not self._read_only
        self.rename_button.configure(state="normal" if editable else "disabled")
        self.archive_button.configure(state="normal" if editable and not self._closed else "disabled")

    # ------------------------------------------------------------ khung hội thoại
    def _watch_scroll(self) -> None:
        """
        Theo dõi vị trí cuộn: hiện/ẩn nút "↓ Mới nhất", và đang ở cuối thì vẫn ở cuối khi khung đổi kích thước
        (ô nhập giãn ra, thanh thông báo hiện lên, đổi cỡ cửa sổ).
        """
        scrollbar = self.messages._y_scrollbar              # pylint: disable=protected-access
        text = self._text
        state = {"size": (0, 0), "pinned": True}

        def size():
            return text.winfo_width(), text.winfo_height()

        def on_scroll(first, last):
            scrollbar.set(first, last)
            if size() == state["size"]:                     # do cuộn/thêm chữ, không phải do đổi kích thước
                state["pinned"] = float(last) >= 0.999
            self.debounce("chat_scroll", 60, self._update_jump_button)

        def on_resize(_event):
            if size() != state["size"]:
                state["size"] = size()
                if state["pinned"] and not self._is_blank():
                    text.see("end")

        text.configure(yscrollcommand=on_scroll)
        text.bind("<Configure>", on_resize, add="+")

    def _at_bottom(self) -> bool:
        return self._text.dlineinfo("end-1c") is not None   # dòng cuối đang nhìn thấy

    def _update_jump_button(self) -> None:
        if self._at_bottom():
            self.jump_button.place_forget()
        elif not self.jump_button.winfo_ismapped():
            self.jump_button.place(relx=0.5, rely=1.0, y=-14, anchor="s")

    def _jump_to_end(self) -> None:
        self._text.see("end")
        self._update_jump_button()

    def _write(self, draw: Callable[[], None], scroll: str = "auto") -> None:
        """
        Khung hội thoại ở chế độ chỉ đọc; mở ra để vẽ rồi khóa lại.
        scroll: "end" = luôn cuộn xuống cuối · "top" = về đầu · "auto" = chỉ cuộn theo nếu người dùng đang ở
        cuối; đã cuộn lên đọc phần trước thì giữ nguyên chỗ đang đọc.
        """
        follow = scroll == "end" or (scroll == "auto" and self._at_bottom())
        top = self._text.index("@0,0")
        self._text.configure(state="normal")
        try:
            draw()
        finally:
            self._text.configure(state="disabled")
            if scroll == "top":
                self._text.yview("1.0")
            elif follow:
                self._text.see("end")
            else:
                self._text.yview(top)

    def _show_welcome(self) -> None:
        name = (((self.me or {}).get("user") or {}).get("name") or "").strip()

        def draw():
            self.md.clear()
            self.md.render(f"## Xin chào{f' {name}' if name else ''}!\n\n"
                           "Hãy đặt câu hỏi về tài liệu nội bộ hoặc dữ liệu trong cơ sở dữ liệu. "
                           "Chatbot nhớ nội dung của từng cuộc trò chuyện, nên mỗi chủ đề hãy mở một cuộc riêng.")
            self.md.write("Gợi ý (bấm để điền vào ô nhập):\n", "md_muted", small=True)
            for text in SUGGESTIONS:
                self.md.write("•  ", "md_muted")
                self.md.action(f"{text.strip()}{'...' if text.endswith(' ') else ''}",
                               lambda value=text: self.composer.set_text(value))
                self.md.write("\n")

        self._write(draw, scroll="top")

    def _draw_user(self, text: str, when: str = "") -> None:
        self.md.write(f"Bạn{f'  ·  {when}' if when else ''}\n", "md_user", bold=True)
        self.md.bubble(text)
        self.md.gap()

    def _draw_bot_label(self, when: str = "") -> None:
        self.md.write("Chatbot", "md_bot", bold=True)
        self.md.write(f"{f'  ·  {when}' if when else ''}\n", "md_muted", small=True)

    def _draw_answer(self, text: str, sources=None, warnings=None) -> None:
        """Nội dung câu trả lời + nguồn + cảnh báo + nút sao chép."""
        start = self.md.begin_block()
        if text.strip():
            self.md.render(text)
        else:
            self.md.write("(Chatbot không có nội dung trả lời)\n", "md_muted")
        cited = format_sources(sources)
        if cited:
            self.md.write(f"Nguồn:\n{cited}\n", "md_muted", small=True)
        block = self.md.end_block(start)
        for warning in warnings or []:
            self.md.write(f"⚠ {warning}\n", "md_warn", small=True)
        if text.strip():
            self.md.action("Sao chép", lambda: self._copy(self.md.block_text(block), "Đã sao chép câu trả lời."))
            self.md.write("\n", small=True)
        self.md.gap()

    # ----- sao chép
    def _copy(self, text: str, message: str = "Đã sao chép.") -> None:
        if not text:
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self._flash(message)

    def _selection(self) -> str:
        try:
            return self._text.get("sel.first", "sel.last")
        except tk.TclError:                                 # không bôi đen gì
            return ""

    def _copy_selection(self) -> None:
        self._copy(self._selection())

    def _show_menu(self, event) -> None:
        self.menu.entryconfigure(0, state="normal" if self._selection() else "disabled")
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    # ------------------------------------------------------------ danh sách
    def load_conversations(self) -> None:
        if self.client is None or self.connection != "ok":
            self.connect()
            return
        self._list_request += 1
        request = self._list_request
        worker = self._admin_list_worker if self.admin_mode else self.client.list_conversations

        def loaded(items: List[Dict[str, Any]]) -> None:
            if request == self._list_request:               # bỏ kết quả của lần tải cũ
                self._show_conversations(items)

        def failed(error: BaseException) -> None:
            if request == self._list_request:
                self._handle_error(error, retry=self.load_conversations)

        self.refresh_button.configure(state="disabled")
        self._call(worker, on_success=loaded, on_error=failed,
                   on_done=lambda: self.refresh_button.configure(state="normal"), name="ChatList")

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
        return {f"{prefix}{row[0]}": f"{row[1]} ({row[2]})" for row in result.get("data") or [] if len(row) >= 3}

    def _owner_label(self, owner: str) -> str:
        if owner == self._my_owner():
            return "Bạn"
        return self._user_labels.get(owner, owner)

    def _describe(self, conv: Dict[str, Any]) -> str:
        """Dòng thứ hai của một mục trong danh sách."""
        when = format_time(conv.get("last_activity_at"))
        state = "" if conv.get("is_active", True) else " · lưu trữ"
        if self.admin_mode:                                 # tên chủ hội thoại (email xem ở dòng trạng thái khi mở)
            owner = self._owner_label(conv.get("user_id") or "").split(" (")[0]
            return f"{owner if len(owner) <= 18 else owner[:17] + '…'} · {when}{state}"
        return f"{when}{state}"

    def _toggle_admin(self) -> None:
        self.admin_mode = bool(self.admin_switch.get()) and self.admin_allowed
        self.list.set_title("Tất cả cuộc trò chuyện (admin)" if self.admin_mode else "Cuộc trò chuyện của bạn")
        if not self.admin_mode and self._read_only:
            self.new_conversation()
        self.load_conversations()

    def _find(self, conversation_id: Optional[str]) -> Optional[Dict[str, Any]]:
        return next((c for c in self.conversations if c.get("id") == conversation_id), None)

    def _show_conversations(self, items: List[Dict[str, Any]]) -> None:
        self.conversations = list(items)
        self._redraw_list()

    def _redraw_list(self) -> None:
        self.list.set_items(self.conversations)
        self.list.select(self.current_id)

    def _touch(self, conversation_id: Optional[str]) -> None:
        """Vừa hỏi trong cuộc này: đưa lên đầu danh sách (không cần tải lại từ server)."""
        conv = self._find(conversation_id)
        if conv is not None:
            conv["last_activity_at"] = datetime.now().isoformat(timespec="seconds")
            self.conversations.remove(conv)
            self.conversations.insert(0, conv)
            self._redraw_list()

    # ------------------------------------------------------------ một cuộc trò chuyện
    def _blocked_by_answer(self) -> bool:
        if self._ask is None:
            return False
        self._flash("Chatbot đang trả lời. Hãy đợi, hoặc bấm Dừng rồi chuyển sang cuộc trò chuyện khác.")
        return True

    def new_conversation(self) -> None:
        """Bắt đầu cuộc trò chuyện mới: tạo trên server khi gửi câu hỏi đầu tiên."""
        if self._blocked_by_answer():
            return
        self._view += 1                                     # bỏ qua kết quả tải của lần mở trước
        self._failed = None
        self.current_id = None
        self._read_only = self._closed = False
        self.title_label.configure(text="Cuộc trò chuyện mới")
        self._show_welcome()
        self.list.select(None)
        self._set_status("")
        self._refresh_controls()
        self.composer.focus_input()

    def open_conversation(self, conversation_id: str, everything: bool = False) -> None:
        """Mở một cuộc trò chuyện: tải HISTORY_TURNS lượt gần nhất (everything=True: tải hết)."""
        if self.client is None or self._blocked_by_answer():
            return
        self._view += 1
        view = self._view
        conv = self._find(conversation_id) or {}
        others = self.admin_mode and conv.get("user_id") not in (None, self._my_owner())
        fetch = self.client.admin_get_conversation if others else self.client.get_conversation
        self.list.select(conversation_id)                   # phản hồi ngay khi bấm
        self._set_status("Đang tải cuộc trò chuyện...")

        def loaded(data: Dict[str, Any]) -> None:
            if view == self._view:                          # người dùng chưa bấm sang cuộc khác
                self._show_conversation(data, others, scroll="top" if everything else "end")

        def failed(error: BaseException) -> None:
            if view != self._view:
                return
            self._set_status(self._idle_status())
            self.list.select(self.current_id)
            if isinstance(error, ChatbotNotFound):
                self._forget(conversation_id)
            self._handle_error(error, retry=None if isinstance(error, ChatbotNotFound) else
                               lambda: self.open_conversation(conversation_id, everything))

        self._call(fetch, conversation_id, None if everything else HISTORY_TURNS,
                   on_success=loaded, on_error=failed, name="ChatOpen")

    def _forget(self, conversation_id: Optional[str]) -> None:
        """Cuộc trò chuyện không còn trên server: bỏ khỏi danh sách."""
        self.conversations = [c for c in self.conversations if c.get("id") != conversation_id]
        self._redraw_list()

    def _show_conversation(self, data: Dict[str, Any], read_only: bool = False, scroll: str = "end") -> None:
        conv = data.get("conversation") or {}
        messages = [m for m in data.get("messages") or [] if isinstance(m, dict)]
        self._failed = None
        self.current_id = conv.get("id")
        self._read_only = read_only
        self._closed = not conv.get("is_active", True)
        self.title_label.configure(text=conv.get("title") or NO_TITLE)

        def draw():
            self.md.clear()
            if messages and (messages[0].get("turn") or 1) > 1:
                self.md.action("↑ Tải các tin nhắn cũ hơn",
                               lambda: self.open_conversation(self.current_id, everything=True))
                self.md.write("\n")
                self.md.gap()
            for message in messages:
                when, content = format_time(message.get("created_at")), message.get("content") or ""
                if message.get("role") == "user":
                    self._draw_user(content, when)
                else:
                    self._draw_bot_label(when)
                    self._draw_answer(content, message.get("sources"), message.get("warnings"))
            if self._closed:
                self.md.write("Cuộc trò chuyện này đã được lưu trữ, không hỏi tiếp được. "
                              "Hãy tạo cuộc trò chuyện mới.\n", "md_warn", small=True)

        self._write(draw, scroll)
        self.list.select(self.current_id)
        self._set_status(self._idle_status(), error=read_only)
        self._refresh_controls()

    # ------------------------------------------------------------ gửi câu hỏi
    def send(self) -> None:
        question = self.composer.text()
        if not question:
            return
        if self._ask is not None:
            self._flash("Chatbot đang trả lời câu trước. Câu này vẫn giữ trong ô nhập, gửi được khi trả lời xong.")
            return
        if self.composer.mode != "ready":
            return
        if len(question) > MAX_QUESTION:
            self._notify(f"Câu hỏi dài {len(question):,} ký tự, vượt giới hạn {MAX_QUESTION:,}. "
                         "Hãy rút gọn hoặc tách thành nhiều câu.".replace(",", "."), "warning")
            return
        if self.client is None or not self._current_token():
            self.connect()                                  # hiện lý do; câu hỏi vẫn nằm trong ô nhập
            return
        self.composer.clear()
        self._start(question)

    def _start(self, question: str) -> None:
        """Vẽ câu hỏi và bắt đầu nhận câu trả lời."""
        if self._failed is not None:                        # câu lỗi phía trên: bỏ nút Thử lại đã cũ
            self._draw_failed(self._failed, actions=False)
            self._failed = None
        elif self.current_id is None:
            self._write(self.md.clear, scroll="top")        # xóa màn hình chào
        self._view += 1                                     # kết quả tải cuộc khác (nếu đang chờ) không được đè lên
        self.list.select(self.current_id)
        ask = self._ask = _Ask(question, self.current_id, self.client)
        if not self._notice_about_connection:
            self.notice.hide()

        def draw():
            self._set_mark(QUESTION_MARK)
            self._draw_question(ask)

        self._write(draw, scroll="end")
        self._refresh_controls()
        self._tick(ask)
        self._call(self._ask_worker, ask, on_success=lambda final: self._on_answer_done(ask, final),
                   on_error=lambda error: self._on_answer_error(ask, error), name="ChatAsk")

    def _set_mark(self, name: str) -> None:
        self._text.mark_set(name, "end-1c")
        self._text.mark_gravity(name, "left")               # chữ chèn sau không đẩy mốc đi

    def _draw_question(self, ask: _Ask) -> None:
        when = ask.asked_at.strftime("%H:%M")
        self._draw_user(ask.question, when)
        self._draw_bot_label(when)
        self._set_mark(ANSWER_MARK)
        self._draw_progress(ask)

    def _draw_progress(self, ask: _Ask) -> None:
        """Phần câu trả lời đã nhận; chưa có chữ nào thì hiện Chatbot đang làm gì."""
        if ask.text:
            self.md.render(ask.text)
        else:
            self.md.write(f"{ask.status}\n", "md_muted")

    def _ask_worker(self, ask: _Ask) -> Optional[Dict[str, Any]]:
        """LUỒNG NỀN: tạo cuộc trò chuyện nếu cần, rồi hỏi và nhận stream."""
        def stopped() -> bool:
            return ask.stop.is_set() or not self.is_alive

        if ask.conversation_id is None:
            conv = ask.client.create_conversation(" ".join(ask.question.split())[:TITLE_MAX])
            ask.conversation_id = conv["id"]                # hỏi lỗi rồi "Thử lại" thì dùng tiếp cuộc này
            self.ui(self._on_created, ask, conv)
        if stopped():
            return None
        return ask.client.ask_stream(ask.conversation_id, ask.question,
                                     on_event=lambda kind, data: self.ui(self._on_stream_event, ask, kind, data),
                                     should_stop=stopped)

    def _on_created(self, ask: _Ask, conv: Dict[str, Any]) -> None:
        conv.setdefault("last_activity_at", datetime.now().isoformat(timespec="seconds"))
        if self._find(conv["id"]) is None:
            self.conversations.insert(0, conv)
        if ask is self._ask or ask is self._failed:         # vẫn đang xem câu hỏi này
            self.current_id = conv["id"]
            self.title_label.configure(text=conv.get("title") or NO_TITLE)
        self._redraw_list()
        self._refresh_controls()

    def _on_stream_event(self, ask: _Ask, kind: str, data: Dict[str, Any]) -> None:
        if ask is not self._ask:                            # đã bấm Dừng
            return
        text = data.get("text")
        if not isinstance(text, str):
            return
        if kind == "status":
            ask.status = text
        elif kind == "delta":
            ask.text += text
        elif kind == "reset":
            ask.text = text
        else:
            return
        if self._redraw_id is None:
            # Gom nhiều mẩu chữ vào một lần vẽ. Câu trả lời dài vẽ lâu hơn thì giãn ra, để giao diện luôn
            # rảnh ít nhất 2/3 thời gian (không dùng debounce: chữ về liên tục thì sẽ không bao giờ vẽ).
            delay = max(STREAM_REDRAW_MS, int(self._redraw_cost * 3000))
            self._redraw_id = self.later(delay, self._redraw_stream)

    def _redraw_stream(self) -> None:
        self._redraw_id = None
        ask = self._ask
        if ask is None:
            return
        began = time.perf_counter()
        self._replace_answer(lambda: self._draw_progress(ask))
        self._redraw_cost = time.perf_counter() - began

    def _replace_answer(self, draw: Callable[[], None], mark: str = ANSWER_MARK) -> None:
        """Xóa từ mốc tới cuối rồi vẽ lại."""
        self._write(lambda: (self.md.truncate(mark), draw()))

    def _tick(self, ask: _Ask) -> None:
        """Mỗi giây cập nhật thời gian chờ ở dòng trạng thái."""
        if ask is not self._ask:
            return
        seconds = int(time.monotonic() - ask.started)
        text = f"Chatbot đang trả lời... {seconds} giây  ·  Esc để dừng"
        if seconds >= SLOW_SECONDS and not ask.text:
            text = f"Câu này mất nhiều thời gian hơn bình thường ({seconds} giây). Bạn có thể đợi hoặc bấm Dừng."
        if time.monotonic() >= self._flash_until:
            self._set_status(text)
        self.later(1000, self._tick, ask)

    def _finish(self) -> None:
        """Câu đang hỏi đã kết thúc (xong, lỗi hoặc dừng)."""
        self.cancel_later(self._redraw_id)
        self._redraw_id = None
        self._redraw_cost = 0.0
        self._ask = None
        self._set_status("")
        self._refresh_controls()

    def _on_answer_done(self, ask: _Ask, final: Optional[Dict[str, Any]]) -> None:
        if ask is not self._ask or final is None:
            return
        self._finish()
        answer = final.get("answer")
        self._replace_answer(lambda: self._draw_answer(answer if isinstance(answer, str) and answer else ask.text,
                                                       final.get("sources"), final.get("warnings")))
        self.current_id = ask.conversation_id
        if self.connection != "ok":                         # vừa hỏi được nghĩa là máy chủ đã trở lại
            self.connect()
        self._touch(ask.conversation_id)
        self._refresh_controls()

    def stop(self) -> None:
        """Dừng câu đang trả lời. Giao diện dùng lại được ngay, luồng nền tự kết thúc sau."""
        ask = self._ask
        if ask is None:
            return
        ask.stop.set()
        ask.client.cancel()
        self._fail(ask, "Đã dừng. Phần trả lời dở có thể không được lưu trong cuộc trò chuyện.")

    def _on_answer_error(self, ask: _Ask, error: BaseException) -> None:
        if ask is not self._ask:
            return
        if isinstance(error, ChatbotError):
            reason = str(error)
        else:
            reason = "Có lỗi không mong đợi khi gọi Chatbot. Xem tệp nhật ký để biết thêm."
        if isinstance(error, ChatbotClosed):
            self._closed = True
        self._fail(ask, reason)
        if isinstance(error, ChatbotNotFound):              # cuộc trò chuyện đã bị xóa: lần sau tạo cuộc mới
            self._forget(ask.conversation_id)
            self.current_id = ask.conversation_id = None
        self._handle_error(error, quiet=True)
        self._refresh_controls()

    def _fail(self, ask: _Ask, reason: str) -> None:
        ask.failure = reason
        self._finish()
        self._failed = ask
        self._draw_failed(ask)

    def _draw_failed(self, ask: _Ask, actions: bool = True) -> None:
        """Giữ phần đã nhận, ghi rõ lý do, kèm nút để không phải gõ lại câu hỏi."""
        def draw():
            if ask.text:
                self.md.render(ask.text)
            self.md.write(f"⚠ {ask.failure}\n", "md_warn", small=True)
            if actions:
                self.md.action("Hỏi trong cuộc trò chuyện mới" if self._closed else "Thử lại",
                               lambda: self._retry(ask))
                self.md.write("    ", small=True)
                self.md.action("Sửa câu hỏi", lambda: self._edit(ask))
                self.md.write("\n", small=True)
            self.md.gap()

        self._replace_answer(draw)

    def _drop_failed(self, ask: _Ask) -> bool:
        """Gỡ câu lỗi khỏi khung chat (để hỏi lại). False nếu nó không còn là mục cuối cùng."""
        if ask is not self._failed or self._ask is not None:
            return False
        self._failed = None
        if self._closed:
            self.new_conversation()
        else:
            self._write(lambda: self.md.truncate(QUESTION_MARK), scroll="end")
        return True

    def _retry(self, ask: _Ask) -> None:
        if self.composer.mode == "disabled" and not self._closed:
            self._flash("Chưa gửi lại được: hãy xử lý thông báo ở phía trên trước.")
            return
        if self._drop_failed(ask):
            self._start(ask.question)

    def _edit(self, ask: _Ask) -> None:
        if self._drop_failed(ask):
            self.composer.set_text(ask.question)
            if self._is_blank():
                self._show_welcome()

    # ------------------------------------------------------------ đổi tên / lưu trữ
    def _editable(self) -> bool:
        return self.current_id is not None and self._ask is None and not self._read_only and self.client is not None

    def rename_current(self) -> None:
        if not self._editable():
            return
        conversation_id, old = self.current_id, self.title_label.cget("text")
        title = self._ask_title("" if old == NO_TITLE else old)
        if not title or title == old:
            return

        def renamed(conv: Dict[str, Any]) -> None:
            name = conv.get("title") or title
            item = self._find(conversation_id)
            if item is not None:
                item["title"] = name
                self._redraw_list()
            if self.current_id == conversation_id:          # có thể đã chuyển sang cuộc khác
                self.title_label.configure(text=name)

        self._call(self.client.rename, conversation_id, title[:200], on_success=renamed,
                   on_error=self._handle_error, name="ChatRename")

    def _ask_title(self, current: str) -> str:
        """Hộp nhập tiêu đề, điền sẵn tiêu đề hiện tại."""
        dialog = ctk.CTkInputDialog(text="Tiêu đề mới:", title="Đổi tên cuộc trò chuyện")

        def prefill() -> None:                              # ô nhập của hộp thoại được tạo trễ vài mili giây
            entry = getattr(dialog, "_entry", None)
            if entry is not None and entry.winfo_exists() and not entry.get():
                entry.insert(0, current)
                entry.select_range(0, "end")

        self.later(120, prefill)
        return " ".join((dialog.get_input() or "").split())

    def archive_current(self) -> None:
        if not self._editable():
            return
        if not self.ask_yes_no("Lưu trữ", "Lưu trữ cuộc trò chuyện này? Bạn sẽ không hỏi tiếp được trong đó."):
            return
        conversation_id = self.current_id

        def archived(_conv: Dict[str, Any]) -> None:
            if self.current_id == conversation_id and self._ask is None:
                self.new_conversation()
            if self.admin_mode:
                self.load_conversations()                   # admin vẫn thấy cuộc đã lưu trữ
            else:
                self._forget(conversation_id)
            self._flash("Đã lưu trữ cuộc trò chuyện.")

        self._call(self.client.disable, conversation_id, on_success=archived, on_error=self._handle_error,
                   name="ChatArchive")
