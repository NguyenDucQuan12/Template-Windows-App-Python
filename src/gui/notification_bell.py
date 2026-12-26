"""
Chuông thông báo: nút có số chưa đọc và bảng danh sách thông báo nổi ngay trong cửa sổ chính.

    bell = NotificationBell(top_bar, center, panel_host=app)

- `center` là services.notification_service.NotificationCenter (kho thông báo dùng chung). Chuông chỉ ĐỌC
  kho; thông báo đến từ đâu (trang trong phần mềm tự báo, hay máy chủ Notification Server) chuông không
  cần biết.
- Kho gọi lại từ luồng nền, nên mọi thay đổi được chuyển về luồng giao diện qua UiDispatcher rồi mới vẽ.
- Bảng thông báo là một khung đặt đè lên trang (place + lift), không phải cửa sổ riêng: không tranh tiêu
  điểm bàn phím, co giãn theo DPI cùng cửa sổ chính và tự đóng khi bấm ra ngoài hoặc nhấn Esc.
- Danh sách vẽ trong MỘT ô văn bản (tk.Text) bằng các thẻ định dạng: mở tức thì dù có vài trăm thông báo
  (mỗi thông báo một cụm widget riêng thì mở bảng mất cả giây).
"""
import logging
import tkinter
from datetime import datetime, timedelta
from tkinter import TclError
from typing import Callable, Dict, List, Optional, Tuple

import customtkinter as ctk

from core.ui_dispatcher import get_dispatcher
from gui.dpi import get_scaling
from gui.images import load_ctk_image
from services.notification_service import (
    EVENT_ADDED,
    STATUS_CONNECTING,
    STATUS_ERROR,
    STATUS_OFF,
    STATUS_POLLING,
    STATUS_REALTIME,
    Notification,
    NotificationCenter,
)
from utils.constants import IMAGE

logger = logging.getLogger(__name__)

PANEL_WIDTH = 400           # Kích thước bảng ở tỉ lệ 100%
PANEL_HEIGHT = 480
PAGE_SIZE = 50              # Số thông báo vẽ mỗi lượt; bấm "Hiện thêm" để xem các thông báo cũ hơn
MAX_BADGE = 99              # Quá số này thì huy hiệu ghi "99+"

# Màu theo cặp (giao diện sáng, giao diện tối)
PANEL_COLOR = ("#ffffff", "#2b2b2b")
PANEL_BORDER = ("#c9c9c9", "#4a4a4a")
TEXT_COLOR = ("#1f1f1f", "#ececec")
READ_COLOR = ("#5c5c5c", "#a8a8a8")
META_COLOR = ("#7a7a7a", "#909090")
HOVER_COLOR = ("#eef3f9", "#383838")
LINK_COLOR = ("#1a6fd4", "#6cb0ff")
BADGE_COLOR = "#e5484d"
SEVERITY_COLORS: Dict[str, Tuple[str, str]] = {
    "info": ("#2f7fe0", "#66aaff"),
    "success": ("#1f9d55", "#4cd08a"),
    "warning": ("#c77700", "#f5b83d"),
    "error": ("#d43d3d", "#ff7b7b"),
    "critical": ("#b3261e", "#ff6b6b"),
}
STATUS_TEXT = {
    STATUS_OFF: "Thông báo trong phần mềm (chưa nối máy chủ thông báo)",
    STATUS_CONNECTING: "Đang kết nối máy chủ thông báo…",
    STATUS_REALTIME: "Đã nối máy chủ thông báo - nhận tức thời",
    STATUS_POLLING: "Đã nối máy chủ thông báo - tự hỏi định kỳ",
    STATUS_ERROR: "Chưa lấy được thông báo từ máy chủ",
}


def format_when(moment: Optional[datetime], now: Optional[datetime] = None) -> str:
    """Thời điểm dạng dễ đọc: "Vừa xong", "5 phút trước", "Hôm qua 08:30", "03/01/2026 14:05"."""
    if moment is None:
        return ""
    now = now or datetime.now()
    seconds = (now - moment).total_seconds()
    if seconds < 60:
        return "Vừa xong"           # Kể cả khi đồng hồ hai máy lệch nhau làm thời điểm nằm ở tương lai gần
    if seconds < 3600:
        return f"{int(seconds // 60)} phút trước"
    if moment.date() == now.date():
        return f"{int(seconds // 3600)} giờ trước"
    if moment.date() == (now - timedelta(days=1)).date():
        return f"Hôm qua {moment:%H:%M}"
    return f"{moment:%d/%m/%Y %H:%M}"


def badge_text(count: int) -> str:
    """Chữ trên huy hiệu: "" khi không có thông báo chưa đọc, "99+" khi quá nhiều."""
    if count <= 0:
        return ""
    return str(count) if count <= MAX_BADGE else f"{MAX_BADGE}+"


class NotificationPanel(ctk.CTkFrame):
    """Bảng danh sách thông báo (khung nổi). Tạo một lần, ẩn/hiện bằng place()."""

    def __init__(self, master, center: NotificationCenter, *, on_close: Callable[[], None]):
        super().__init__(master, width=PANEL_WIDTH, height=PANEL_HEIGHT, corner_radius=10,
                         fg_color=PANEL_COLOR, border_width=1, border_color=PANEL_BORDER)
        self._center = center
        self._limit = PAGE_SIZE
        self._items: List[Notification] = []
        self._hover_tag: Optional[str] = None
        # Giữ đúng kích thước đã khai báo, không co theo nội dung
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 0))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="Thông báo", anchor="w",
                     font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, sticky="w")
        self.read_all_button = ctk.CTkButton(
            header, text="Đánh dấu đã đọc tất cả", width=150, height=26,
            fg_color="transparent", border_width=1, text_color=("gray10", "gray90"),
            hover_color=("gray85", "gray30"), command=self._center.mark_all_read)
        self.read_all_button.grid(row=0, column=1, padx=(8, 4))
        ctk.CTkButton(header, text="✕", width=28, height=26, fg_color="transparent",
                      text_color=("gray10", "gray90"), hover_color=("gray85", "gray30"),
                      command=on_close).grid(row=0, column=2)

        self.status_label = ctk.CTkLabel(self, text="", anchor="w", font=ctk.CTkFont(size=11),
                                         text_color=META_COLOR, wraplength=PANEL_WIDTH - 30, justify="left")
        self.status_label.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(2, 4))

        # Ô văn bản thuần Tk: cỡ chữ và màu tự đặt theo DPI / chế độ sáng tối (xem _apply_style)
        self.text = tkinter.Text(self, wrap="word", borderwidth=0, highlightthickness=0, cursor="arrow",
                                 takefocus=0, state="disabled", padx=10, pady=4, spacing1=0, spacing3=0)
        self.text.grid(row=2, column=0, sticky="nsew", padx=(6, 0), pady=(0, 8))
        self.scrollbar = ctk.CTkScrollbar(self, command=self.text.yview)
        self.scrollbar.grid(row=2, column=1, sticky="ns", padx=(0, 4), pady=(0, 8))
        self.text.configure(yscrollcommand=self.scrollbar.set)
        self.text.bind("<Leave>", lambda _event: self._set_hover(None))
        self._apply_style()

    # ------------------------------------------------------------ định dạng
    def _color(self, pair: Tuple[str, str]) -> str:
        """Chọn màu theo chế độ sáng/tối đang hiển thị."""
        return pair[1] if str(ctk.get_appearance_mode()).lower() == "dark" else pair[0]

    def _font(self, pixels: float, weight: str = "normal") -> tuple:
        """Phông chữ theo ĐIỂM ẢNH (cỡ âm) để khớp tỉ lệ DPI của màn hình đang chứa cửa sổ."""
        family = ctk.ThemeManager.theme.get("CTkFont", {}).get("family", "Segoe UI")
        size = -max(9, round(pixels * get_scaling(self)))
        return (family, size) if weight == "normal" else (family, size, weight)

    def _apply_style(self) -> None:
        """Đặt lại phông chữ và màu của ô văn bản theo DPI và chế độ sáng/tối hiện tại."""
        scaling = get_scaling(self)
        indent = round(20 * scaling)
        self.text.configure(background=self._color(PANEL_COLOR), foreground=self._color(TEXT_COLOR),
                            font=self._font(13), selectbackground=self._color(HOVER_COLOR),
                            selectforeground=self._color(TEXT_COLOR), inactiveselectbackground=self._color(HOVER_COLOR))
        self.text.tag_configure("title_unread", font=self._font(13.5, "bold"), foreground=self._color(TEXT_COLOR),
                                lmargin2=indent)
        self.text.tag_configure("title_read", font=self._font(13.5), foreground=self._color(READ_COLOR),
                                lmargin2=indent)
        self.text.tag_configure("body", font=self._font(12.5), foreground=self._color(READ_COLOR),
                                lmargin1=indent, lmargin2=indent, spacing1=round(2 * scaling))
        self.text.tag_configure("meta", font=self._font(11), foreground=self._color(META_COLOR),
                                lmargin1=indent, lmargin2=indent, spacing1=round(2 * scaling))
        self.text.tag_configure("gap", font=self._font(5))
        self.text.tag_configure("dot_read", foreground=self._color(META_COLOR))
        self.text.tag_configure("empty", font=self._font(13), foreground=self._color(META_COLOR),
                                justify="center", spacing1=round(60 * scaling))
        self.text.tag_configure("more", font=self._font(12.5), foreground=self._color(LINK_COLOR),
                                justify="center", spacing1=round(4 * scaling), spacing3=round(8 * scaling))
        self.text.tag_configure("hover", background=self._color(HOVER_COLOR))
        for severity, pair in SEVERITY_COLORS.items():
            self.text.tag_configure(f"dot_{severity}", foreground=self._color(pair))
        self.text.tag_raise("hover")

    def _set_scaling(self, *args, **kwargs):
        """CustomTkinter gọi khi cửa sổ đổi tỉ lệ DPI: đặt lại cỡ chữ của ô văn bản."""
        super()._set_scaling(*args, **kwargs)
        if hasattr(self, "text"):
            self._apply_style()

    def _set_appearance_mode(self, mode_string):
        """CustomTkinter gọi khi đổi chế độ sáng/tối: đặt lại màu của ô văn bản."""
        super()._set_appearance_mode(mode_string)
        if hasattr(self, "text"):
            self._apply_style()

    # ------------------------------------------------------------ vẽ danh sách
    def reset_view(self) -> None:
        """Về đầu danh sách và chỉ hiện lượt đầu tiên (gọi mỗi lần mở bảng)."""
        self._limit = PAGE_SIZE
        self.render()
        self.text.yview_moveto(0.0)

    def render(self) -> None:
        """Vẽ lại danh sách từ kho thông báo."""
        items = self._center.items()
        self._items = items[:self._limit]
        state, detail = self._center.status
        status = STATUS_TEXT.get(state, "")
        if state == STATUS_ERROR and detail:
            status = f"{status}: {detail}"
        self.status_label.configure(text=status)
        self.read_all_button.configure(state="normal" if self._center.unread_count else "disabled")

        # Nhớ chỗ đang xem theo DÒNG ở mép trên khung nhìn, không theo tỉ lệ: bấm "Hiện thêm" làm danh sách
        # dài ra, cùng một tỉ lệ sẽ rơi vào chỗ khác hẳn và người dùng bị nhảy cóc qua hàng chục thông báo.
        at_top = self.text.yview()[0] <= 0.0
        top_index = self.text.index("@0,0")
        self._hover_tag = None
        text = self.text
        text.configure(state="normal")
        text.delete("1.0", "end")
        for tag in text.tag_names():
            if tag.startswith("item_"):
                text.tag_delete(tag)
        if not items:
            text.insert("end", "Chưa có thông báo nào.", ("empty",))
        now = datetime.now()
        for index, item in enumerate(self._items):
            tag = f"item_{index}"
            dot_tag = "dot_read" if item.read else f"dot_{item.severity}"
            title_tag = "title_read" if item.read else "title_unread"
            text.insert("end", "●  " if not item.read else "○  ", (tag, dot_tag, title_tag))
            text.insert("end", item.title + "\n", (tag, title_tag))
            if item.body:
                text.insert("end", item.body.strip() + "\n", (tag, "body"))
            text.insert("end", format_when(item.created_at, now) + "\n", (tag, "meta"))
            text.insert("end", "\n", ("gap",))
            text.tag_bind(tag, "<Button-1>", lambda _event, target=item: self._on_item_click(target))
            text.tag_bind(tag, "<Enter>", lambda _event, name=tag: self._set_hover(name))
        hidden = len(items) - len(self._items)
        if hidden > 0:
            text.insert("end", f"Hiện thêm {min(hidden, PAGE_SIZE)} thông báo cũ hơn…\n", ("more",))
            text.tag_bind("more", "<Button-1>", lambda _event: self._show_more())
        text.configure(state="disabled")
        if at_top:
            text.yview_moveto(0.0)      # Đang ở đầu danh sách thì ở lại đầu (thông báo mới hiện ngay)
        else:
            text.yview(top_index)       # Đưa đúng dòng cũ về mép trên khung nhìn

    def _show_more(self) -> None:
        self._limit += PAGE_SIZE
        self.render()

    def _set_hover(self, tag: Optional[str]) -> None:
        """Tô nền thông báo đang nằm dưới con trỏ chuột."""
        if tag == self._hover_tag:
            return
        self.text.tag_remove("hover", "1.0", "end")
        self._hover_tag = tag
        if tag is not None:
            ranges = self.text.tag_ranges(tag)
            if ranges:
                self.text.tag_add("hover", ranges[0], ranges[-1])

    def _on_item_click(self, item: Notification) -> None:
        """Bấm vào một thông báo: đánh dấu đã đọc (kho sẽ báo lại và bảng tự vẽ lại)."""
        if not item.read:
            self._center.mark_read(item.notification_id, item.source)


class NotificationBell(ctk.CTkFrame):
    """
    Nút chuông kèm huy hiệu số thông báo chưa đọc. Bấm để mở/đóng bảng thông báo.

    - master      : nơi đặt nút (thanh trên cùng).
    - center      : kho thông báo dùng chung.
    - panel_host  : widget mà bảng nổi lên trên (thường là cửa sổ chính). Mặc định: cửa sổ chứa nút.
    - panel_offset: khoảng cách (ở tỉ lệ 100%) từ mép trên của panel_host tới bảng.
    - on_new      : hàm nhận Notification mỗi khi có thông báo MỚI (ví dụ để hiện bong bóng ở khay hệ thống).
    """

    def __init__(self, master, center: NotificationCenter, *, panel_host=None, panel_offset: int = 50,
                 on_new: Optional[Callable[[Notification], None]] = None):
        super().__init__(master, fg_color="transparent", width=44, height=38)
        self._center = center
        self._panel_host = panel_host if panel_host is not None else self.winfo_toplevel()
        self._panel_offset = panel_offset
        self._on_new = on_new
        self._panel: Optional[NotificationPanel] = None
        self._panel_open = False
        self._render_pending = False
        self._alive = True
        self._dispatcher = get_dispatcher(self)

        try:
            image = load_ctk_image(IMAGE["NOTIFICATION_LIGHT_IMG"], IMAGE["NOTIFICATION_DARK_IMG"], (22, 22))
        except (OSError, ValueError) as exc:
            logger.error("Không nạp được ảnh chuông thông báo: %s", exc)
            image = None
        self.button = ctk.CTkButton(
            self, text="" if image is not None else "🔔", image=image, width=38, height=36, corner_radius=8,
            fg_color="transparent", hover_color=("gray80", "gray28"), text_color=("gray10", "gray90"),
            command=self.toggle_panel)
        self.button.place(relx=0.5, rely=0.5, anchor="center")
        self.badge = ctk.CTkLabel(self, text="", width=18, height=16, corner_radius=8, fg_color=BADGE_COLOR,
                                  text_color="white", font=ctk.CTkFont(size=10, weight="bold"))

        # Kho gọi lại từ luồng bất kỳ -> chỉ xếp việc vào hàng đợi của luồng giao diện
        self._unsubscribe = center.subscribe(self._on_center_event)
        # Bấm ra ngoài bảng hoặc nhấn Esc thì đóng bảng. Gắn MỘT lần và không gỡ: với Python <= 3.12,
        # unbind() gỡ luôn cả hàm của nơi khác gắn cùng sự kiện, nên hàm xử lý tự kiểm tra còn sống hay không.
        root = self.winfo_toplevel()
        root.bind("<Button-1>", self._on_root_click, add="+")
        root.bind("<Escape>", self._on_escape, add="+")
        self._refresh_badge()

    # ------------------------------------------------------------ trạng thái
    @property
    def panel_open(self) -> bool:
        """Bảng thông báo đang mở hay không."""
        return self._panel_open

    @property
    def panel(self) -> Optional[NotificationPanel]:
        """Bảng thông báo (None nếu chưa mở lần nào)."""
        return self._panel

    def _exists(self) -> bool:
        if not self._alive:
            return False
        try:
            return bool(self.winfo_exists())
        except TclError:
            return False

    # ------------------------------------------------------------ nhận sự kiện từ kho
    def _on_center_event(self, event: str, notification: Optional[Notification]) -> None:
        """Chạy trên luồng vừa thay đổi kho (có thể là luồng nền): KHÔNG chạm vào widget ở đây."""
        self._dispatcher.post(self._handle_event, event, notification)

    def _handle_event(self, event: str, notification: Optional[Notification]) -> None:
        """Chạy trên luồng giao diện."""
        if not self._exists():
            return
        self._refresh_badge()
        if self._panel_open:
            self._request_render()
        if event == EVENT_ADDED and notification is not None and self._on_new is not None:
            try:
                self._on_new(notification)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi khi báo có thông báo mới")

    def _request_render(self) -> None:
        """Gom nhiều thay đổi liên tiếp thành một lần vẽ lại bảng."""
        if self._render_pending:
            return
        self._render_pending = True
        self.after(60, self._render_now)

    def _render_now(self) -> None:
        self._render_pending = False
        if self._exists() and self._panel_open and self._panel is not None:
            self._panel.render()

    def _refresh_badge(self) -> None:
        text = badge_text(self._center.unread_count)
        if text:
            self.badge.configure(text=text, width=18 if len(text) < 2 else 16 + 6 * len(text))
            self.badge.place(relx=1.0, rely=0.0, anchor="ne", x=0, y=0)
            self.badge.lift()
        else:
            self.badge.place_forget()

    # ------------------------------------------------------------ mở / đóng bảng
    def toggle_panel(self) -> None:
        """Mở bảng nếu đang đóng, đóng nếu đang mở."""
        if self._panel_open:
            self.close_panel()
        else:
            self.open_panel()

    def open_panel(self) -> None:
        """Hiện bảng thông báo ở góc trên bên phải của cửa sổ, ngay dưới thanh trên cùng."""
        if not self._exists() or self._panel_open:
            return
        if self._panel is None:
            self._panel = NotificationPanel(self._panel_host, self._center, on_close=self.close_panel)
        self._panel_open = True
        self._panel.place(relx=1.0, rely=0.0, anchor="ne", x=-10, y=self._panel_offset)
        self._panel.lift()
        self._panel.reset_view()

    def close_panel(self) -> None:
        """Ẩn bảng thông báo."""
        if not self._panel_open:
            return
        self._panel_open = False
        if self._panel is not None:
            try:
                self._panel.place_forget()
            except TclError:
                pass

    def _on_root_click(self, event) -> None:
        """Bấm chuột ở nơi khác (không phải bảng, không phải nút chuông) thì đóng bảng."""
        if not self._panel_open or not self._exists():
            return
        target = str(getattr(event, "widget", ""))
        for owner in (self._panel, self):
            path = str(owner)
            if target == path or target.startswith(path + "."):
                return
        self.close_panel()

    def _on_escape(self, _event=None) -> None:
        if self._panel_open and self._exists():
            self.close_panel()

    # ------------------------------------------------------------ dọn dẹp
    def destroy(self):
        """Ngừng nghe kho thông báo rồi hủy nút và bảng."""
        self._alive = False
        self._panel_open = False
        unsubscribe, self._unsubscribe = self._unsubscribe, None
        if unsubscribe is not None:
            unsubscribe()
        panel, self._panel = self._panel, None
        if panel is not None:
            try:
                panel.destroy()
            except TclError:
                pass
        super().destroy()
