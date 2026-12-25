"""
Các khối giao diện của trang "Trò chuyện" (gui/chat_window.py):

- NoticeBar        : thanh thông báo có nút xử lý ("Thử lại"...), thay cho hộp thoại bật lên.
- ConversationList : danh sách cuộc trò chuyện, tìm theo tiêu đề, nhóm theo ngày.
- Composer         : ô nhập câu hỏi tự giãn theo nội dung + nút Gửi/Dừng.

Các khối này không gọi mạng và không biết gì về Chatbot: chỉ hiển thị và báo sự kiện qua hàm được truyền vào.
"""
from __future__ import annotations

import math
import unicodedata
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

import customtkinter as ctk

from gui.dpi import get_scaling
from utils.constants import COLOR

NO_TITLE = "(Chưa có tiêu đề)"
TEXT_COLOR = ("gray10", "gray90")
MUTED_COLOR = ("gray40", "gray65")
HOVER_COLOR = ("gray80", "gray30")
SELECTED_COLOR = ("#cfe4f7", "#27435a")

MAX_QUESTION = 10_000               # ký tự; dài hơn thì nên đưa vào tài liệu thay vì dán vào ô chat
COUNTER_FROM = 8_000                # từ bấy nhiêu ký tự thì hiện bộ đếm
INPUT_MAX_LINES = 7                 # ô nhập cao tối đa bấy nhiêu dòng, dài hơn thì cuộn
TITLE_PIXELS = 208                  # bề rộng chữ tối đa của một dòng trong danh sách (tỉ lệ 100%)


# --------------------------------------------------------------------------- #
# Hàm phụ
# --------------------------------------------------------------------------- #
def parse_time(value: Any) -> Optional[datetime]:
    """Chuỗi ISO 8601 của server -> datetime giờ máy này (None nếu không đọc được)."""
    if not isinstance(value, str) or not value:
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment.astimezone().replace(tzinfo=None) if moment.tzinfo else moment


def format_time(value: Any, now: Optional[datetime] = None) -> str:
    """Hôm nay: '09:30'; trong năm: '17/12 09:30'; năm khác: '17/12/2025'."""
    moment = parse_time(value)
    if moment is None:
        return ""
    now = now or datetime.now()
    if moment.date() == now.date():
        return moment.strftime("%H:%M")
    return moment.strftime("%d/%m %H:%M" if moment.year == now.year else "%d/%m/%Y")


def day_group(value: Any, now: Optional[datetime] = None) -> str:
    """Nhóm hiển thị trong danh sách: Hôm nay / Hôm qua / 7 ngày qua / Cũ hơn."""
    moment = parse_time(value)
    if moment is None:
        return "Cũ hơn"
    today = (now or datetime.now()).date()
    if moment.date() >= today:
        return "Hôm nay"
    if moment.date() == today - timedelta(days=1):
        return "Hôm qua"
    return "7 ngày qua" if moment.date() > today - timedelta(days=7) else "Cũ hơn"


def fold(text: str) -> str:
    """Bỏ dấu + chữ thường để tìm kiếm: gõ "loi tem" vẫn ra "Lỗi tem"."""
    decomposed = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def elide(text: str, font: ctk.CTkFont, pixels: int) -> str:
    """Cắt chữ cho vừa `pixels` (đo bằng phông thật, tỉ lệ 100%), thêm dấu … nếu bị cắt."""
    text = " ".join(text.split())
    if font.measure(text) <= pixels:
        return text
    low, high = 0, len(text)
    while low < high:                                   # tìm nhị phân độ dài lớn nhất còn vừa
        middle = (low + high + 1) // 2
        if font.measure(text[:middle].rstrip() + "…") <= pixels:
            low = middle
        else:
            high = middle - 1
    return text[:low].rstrip() + "…"


def format_sources(sources: Optional[List[Dict[str, Any]]]) -> str:
    """Danh sách nguồn (chỉ nguồn được trích) -> vài dòng chữ dưới câu trả lời."""
    lines = []
    for src in sources or []:
        if not isinstance(src, dict) or not src.get("cited"):
            continue
        if src.get("type") == "database":
            lines.append(f"[{src.get('n')}] CSDL {src.get('database', '')} ({src.get('rows', 0)} dòng)")
        else:
            where = f" – {src['location']}" if src.get("location") else ""
            lines.append(f"[{src.get('n')}] {src.get('file_name') or src.get('file', '')}{where}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Thanh thông báo
# --------------------------------------------------------------------------- #
class NoticeBar(ctk.CTkFrame):
    """Thông báo nằm ngay trong trang, không chặn thao tác. Ẩn cho tới khi gọi show()."""

    COLORS = {
        "error": (("#fdecea", "#4a2323"), ("#8c1d18", "#f8c9c4")),
        "warning": (("#fff4d6", "#463a18"), ("#6b4e00", "#f5dd9d")),
        "info": (("#e3effb", "#20364a"), ("#1b4f7a", "#bcdcf5")),
    }

    def __init__(self, parent, **grid_options):
        super().__init__(parent, corner_radius=8)
        self._grid_options = grid_options
        self._command: Optional[Callable[[], None]] = None
        self._font = ctk.CTkFont(size=13)
        self.message = ""                               # nội dung đang hiện ("" = đang ẩn)
        self.grid_columnconfigure(0, weight=1)
        self.label = ctk.CTkLabel(self, text="", anchor="w", justify="left")
        self.label.grid(row=0, column=0, sticky="ew", padx=(12, 8), pady=8)
        self.button = ctk.CTkButton(self, text="", width=60, height=28, font=self._font, command=self._run)
        self.close_button = ctk.CTkButton(self, text="✕", width=28, height=28, fg_color="transparent",
                                          hover_color=HOVER_COLOR, text_color=TEXT_COLOR, command=self.hide)
        self.close_button.grid(row=0, column=2, padx=(0, 6), pady=6)
        self.bind("<Configure>", lambda _event: self._wrap())

    def _wrap(self) -> None:
        """
        Xuống dòng theo bề rộng của CẢ THANH trừ các nút. Không đo bề rộng của nhãn: bề rộng nhãn thay đổi
        theo chính wraplength vừa đặt, nên thanh sẽ nhảy 1 dòng <-> 2 dòng không dừng và làm treo giao diện.
        """
        buttons = [self.close_button] + ([self.button] if self.button.winfo_manager() else [])
        used = sum(int(button.cget("width")) for button in buttons) + 48    # 48: tổng các khoảng lề
        width = int(self.winfo_width() / get_scaling(self)) - used
        if width > 50 and width != self.label.cget("wraplength"):
            self.label.configure(wraplength=width)

    def show(self, message: str, kind: str = "error", action: str = "",
             command: Optional[Callable[[], None]] = None) -> None:
        background, foreground = self.COLORS.get(kind, self.COLORS["info"])
        self.message, self._command = message, command
        self.configure(fg_color=background)
        self.label.configure(text=message, text_color=foreground)
        if action and command is not None:
            self.button.configure(text=action, width=self._font.measure(action) + 24)
            self.button.grid(row=0, column=1, padx=(0, 4), pady=6)
        else:
            self.button.grid_forget()
        self.grid(**self._grid_options)
        self._wrap()

    def hide(self) -> None:
        self.message, self._command = "", None
        self.grid_forget()

    def _run(self) -> None:
        command = self._command
        self.hide()
        if command is not None:
            command()


# --------------------------------------------------------------------------- #
# Danh sách cuộc trò chuyện
# --------------------------------------------------------------------------- #
class ConversationList(ctk.CTkFrame):
    """
    Ô tìm kiếm + danh sách nhóm theo ngày.

    Widget được DÙNG LẠI giữa các lần vẽ (chỉ đổi chữ/màu khi khác trước): tạo mới hàng trăm CTkButton mỗi
    lần làm mới khiến giao diện khựng và nháy.
    """

    def __init__(self, parent, on_open: Callable[[str], None], describe: Callable[[Dict[str, Any]], str]):
        super().__init__(parent, fg_color="transparent")
        self._on_open = on_open
        self._describe = describe                       # conv -> chữ ở dòng thứ hai
        self._items: List[Dict[str, Any]] = []
        self._selected: Optional[str] = None
        self.buttons: Dict[str, ctk.CTkButton] = {}     # mã cuộc trò chuyện -> nút đang hiện
        self._button_pool: List[ctk.CTkButton] = []
        self._header_pool: List[ctk.CTkLabel] = []
        self._shown: Dict[Any, Tuple] = {}              # widget -> trạng thái đã vẽ
        self._font = ctk.CTkFont(size=13)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.search = ctk.CTkEntry(self, placeholder_text="Tìm theo tiêu đề...")
        self.search.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 4))
        self.search.bind("<KeyRelease>", lambda _event: self._render())
        self.search.bind("<Escape>", lambda _event: self._clear_search())
        self.frame = ctk.CTkScrollableFrame(self, label_text="Cuộc trò chuyện của bạn")
        self.frame.grid(row=1, column=0, sticky="nsew", padx=4, pady=(4, 0))
        self.frame.grid_columnconfigure(0, weight=1)
        self.empty_label = ctk.CTkLabel(self.frame, text="", text_color=MUTED_COLOR, wraplength=210, justify="left")

    def set_title(self, text: str) -> None:
        self.frame.configure(label_text=text)

    def set_items(self, items: List[Dict[str, Any]]) -> None:
        self._items = items
        self._render()

    def select(self, conversation_id: Optional[str]) -> None:
        self._selected = conversation_id
        for cid, button in self.buttons.items():
            self._paint(button, cid)

    def _clear_search(self) -> None:
        self.search.delete(0, "end")
        self._render()

    def _paint(self, button: ctk.CTkButton, cid: str) -> None:
        color = SELECTED_COLOR if cid == self._selected else "transparent"
        if button.cget("fg_color") != color:
            button.configure(fg_color=color)

    def _render(self) -> None:
        keyword = fold(self.search.get().strip())
        items = [c for c in self._items if keyword in fold(c.get("title") or NO_TITLE)] if keyword else self._items
        self.buttons.clear()
        row = headers = 0
        group = None
        for index, conv in enumerate(items):
            name = day_group(conv.get("last_activity_at"))
            if name != group:
                group = name
                self._place_header(headers, row, name)
                headers, row = headers + 1, row + 1
            self._place_button(index, row, conv)
            row += 1
        for widget in self._button_pool[len(items):] + self._header_pool[headers:]:
            if self._shown.pop(widget, None) is not None:
                widget.grid_forget()
        if items:
            self.empty_label.grid_forget()
        else:
            self.empty_label.configure(text="Không có tiêu đề nào khớp." if keyword else
                                       "Chưa có cuộc trò chuyện nào.")
            self.empty_label.grid(row=0, column=0, sticky="w", padx=8, pady=8)

    def _place_header(self, index: int, row: int, text: str) -> None:
        if index == len(self._header_pool):
            self._header_pool.append(ctk.CTkLabel(self.frame, text="", anchor="w", height=22,
                                                  font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED_COLOR))
        label = self._header_pool[index]
        if self._shown.get(label) != (row, text):
            label.configure(text=text)
            label.grid(row=row, column=0, sticky="ew", padx=8, pady=(6, 0))
            self._shown[label] = (row, text)

    def _place_button(self, index: int, row: int, conv: Dict[str, Any]) -> None:
        if index == len(self._button_pool):
            self._button_pool.append(ctk.CTkButton(self.frame, text="", anchor="w", height=44, font=self._font,
                                                   fg_color="transparent", text_color=TEXT_COLOR,
                                                   hover_color=HOVER_COLOR))
        button = self._button_pool[index]
        cid = conv["id"]
        text = f"{elide(conv.get('title') or NO_TITLE, self._font, TITLE_PIXELS)}\n{self._describe(conv)}"
        if self._shown.get(button) != (row, cid, text):
            button.configure(text=text, command=lambda: self._on_open(cid))
            label = getattr(button, "_text_label", None)    # nhãn bên trong nút, chỉ có sau khi đặt chữ
            if label is not None:
                label.configure(justify="left")             # 2 dòng canh trái (CTkButton không có tùy chọn này)
            button.grid(row=row, column=0, sticky="ew", padx=2, pady=1)
            self._shown[button] = (row, cid, text)
        self.buttons[cid] = button
        self._paint(button, cid)


# --------------------------------------------------------------------------- #
# Ô nhập câu hỏi
# --------------------------------------------------------------------------- #
class Composer(ctk.CTkFrame):
    """
    Ô nhập + nút Gửi. Khi Chatbot đang trả lời, nút đổi thành "Dừng" nhưng vẫn gõ sẵn được câu kế tiếp.
    Enter: gửi · Shift+Enter: xuống dòng · Esc: dừng.
    """

    HINT = "Enter: gửi  ·  Shift+Enter: xuống dòng  ·  Ctrl+N: cuộc trò chuyện mới"

    def __init__(self, parent, on_send: Callable[[], None], on_stop: Callable[[], None]):
        super().__init__(parent, fg_color="transparent")
        self._on_send, self._on_stop = on_send, on_stop
        self.mode = "ready"
        self.grid_columnconfigure(0, weight=1)
        box = ctk.CTkFrame(self, corner_radius=12, border_width=1)
        box.grid(row=0, column=0, sticky="ew")
        box.grid_columnconfigure(0, weight=1)
        self._font = ctk.CTkFont(size=14)
        self._line = max(14, self._font.metrics("linespace"))
        self.textbox = ctk.CTkTextbox(box, height=self._height(1), wrap="word", font=self._font, border_width=0,
                                      fg_color="transparent", undo=True, maxundo=200)
        self.textbox.grid(row=0, column=0, sticky="ew", padx=(8, 4), pady=6)
        self.placeholder = ctk.CTkLabel(box, text="Nhập câu hỏi cho Chatbot...", font=self._font, height=20,
                                        text_color=MUTED_COLOR)
        self.placeholder.bind("<Button-1>", lambda _event: self.focus_input())
        self.button = ctk.CTkButton(box, text="Gửi", width=84, height=34, command=self._press)
        self.button.grid(row=0, column=1, sticky="se", padx=(4, 8), pady=8)
        self._send_colors = (self.button.cget("fg_color"), self.button.cget("hover_color"))

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=1, column=0, sticky="ew", padx=6)
        footer.grid_columnconfigure(0, weight=1)
        small = ctk.CTkFont(size=11)
        ctk.CTkLabel(footer, text=self.HINT, anchor="w", height=18, text_color=MUTED_COLOR, font=small).grid(
            row=0, column=0, sticky="w")
        self.counter = ctk.CTkLabel(footer, text="", anchor="e", height=18, text_color=MUTED_COLOR, font=small)
        self.counter.grid(row=0, column=1, sticky="e")

        self._inner = self.textbox._textbox             # pylint: disable=protected-access
        self.textbox.bind("<Return>", self._on_enter)
        self.textbox.bind("<KP_Enter>", self._on_enter)
        self.textbox.bind("<Escape>", lambda _event: self._on_stop())
        self.textbox.bind("<<Modified>>", self._on_modified)
        self.textbox.bind("<Configure>", lambda _event: self._resize())
        self._refresh()

    # ----- nội dung
    def text(self) -> str:
        return self.textbox.get("1.0", "end-1c").strip()

    def set_text(self, text: str) -> None:
        """Điền sẵn chữ (câu gợi ý, câu hỏi gửi lỗi) và đặt con trỏ ở cuối."""
        self.textbox.delete("1.0", "end")
        self.textbox.insert("1.0", text)
        self.textbox.see("end")
        self.focus_input()

    def clear(self) -> None:
        self.textbox.delete("1.0", "end")

    def focus_input(self) -> None:
        self.textbox.focus_set()

    # ----- trạng thái
    def set_mode(self, mode: str) -> None:
        """ready: gửi được · answering: nút thành "Dừng" · disabled: chưa dùng được / chỉ xem."""
        self.mode = mode
        if mode == "answering":
            self.button.configure(text="■ Dừng", state="normal", fg_color=COLOR["DANGER_BUTTON_COLOR"],
                                  hover_color="#c0392b")
        else:
            self.button.configure(text="Gửi", state="normal" if mode == "ready" else "disabled",
                                  fg_color=self._send_colors[0], hover_color=self._send_colors[1])

    def _press(self) -> None:
        (self._on_stop if self.mode == "answering" else self._on_send)()

    def _on_enter(self, event) -> Optional[str]:
        if event.state & 0x0001:                        # Shift đang giữ -> xuống dòng bình thường
            return None
        self._on_send()
        return "break"                                  # không chèn ký tự xuống dòng

    # ----- tự giãn, chữ mờ, bộ đếm
    def _height(self, lines: int) -> int:
        return lines * self._line + 16

    def _on_modified(self, _event=None) -> None:
        if self._inner.edit_modified():
            self._inner.edit_modified(False)            # Tk chỉ báo lại sau khi cờ được hạ
            self._refresh()

    def _refresh(self) -> None:
        content = self.textbox.get("1.0", "end-1c")
        if content:
            self.placeholder.place_forget()
        else:
            self.placeholder.place(x=16, y=12)
        size = len(content)
        self.counter.configure(text=f"{size:,}/{MAX_QUESTION:,} ký tự".replace(",", ".") if size >= COUNTER_FROM else "",
                               text_color=COLOR["ERROR_COLOR"] if size > MAX_QUESTION else MUTED_COLOR)
        self._resize()

    def _resize(self) -> None:
        """Cao theo nội dung. Đo bằng pixel thật vì dòng có dấu tiếng Việt có thể cao hơn dòng thường."""
        pixels = self._inner.count("1.0", "end", "ypixels")
        pixels = (pixels[0] if isinstance(pixels, tuple) else pixels) or 0
        height = min(max(math.ceil(pixels / get_scaling(self)) + 16, self._height(1)), self._height(INPUT_MAX_LINES))
        if height != self.textbox.cget("height"):
            self.textbox.configure(height=height)
