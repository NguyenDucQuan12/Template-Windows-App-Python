"""
Khung "Phiên đăng nhập" của trang chủ (dành cho Admin).

Khung trả lời ba câu hỏi:
- Tài khoản nào đang đăng nhập, ở máy nào (tên máy, người dùng Windows, địa chỉ IP)?
- Lịch sử đăng nhập của một tài khoản?
- Đăng xuất một thiết bị cụ thể từ xa, có tác dụng ngay.

    ┌──────────────────────────────────────────────────────────────────────────────────────────┐
    │ Phiên đăng nhập  · mọi tài khoản    [Đang đăng nhập | Lịch sử]  Làm mới  Đăng xuất thiết bị │
    ├──────────────────────────────────────────────────────────────────────────────────────────┤
    │ Tài khoản │ Máy tính │ Người dùng Windows │ Địa chỉ IP │ Đăng nhập bằng │ Lúc │ Trạng thái │
    ├──────────────────────────────────────────────────────────────────────────────────────────┤
    │ 3 phiên đang đăng nhập · 2 đang mở phần mềm · cập nhật lúc 14:03:22                        │
    └──────────────────────────────────────────────────────────────────────────────────────────┘

Cách hoạt động
- Dữ liệu lấy từ MyDatabase.list_login_sessions() (bảng dbo.AuthSessions + dbo.AuthSessionActivity).
- Chọn một tài khoản ở bảng tài khoản phía trên: khung chỉ hiện phiên của tài khoản đó (set_account).
  Không chọn tài khoản nào: hiện phiên của mọi tài khoản.
- "Đang mở phần mềm" = phiên còn hiệu lực VÀ phần mềm ở máy đó vừa ghi nhịp hoạt động trong
  SESSION_ONLINE_SECONDS giây gần đây (services/session_watcher.py ghi nhịp).
- Nút "Đăng xuất thiết bị đã chọn" thu hồi đúng một phiên (revoke_session_by_id). Phần mềm đang mở ở máy đó
  tự phát hiện trong khoảng SESSION_CHECK_SECONDS giây và quay về màn hình đăng nhập.
- Khi trang chủ đang hiện, khung tự nạp lại sau mỗi SESSION_LIST_REFRESH_SECONDS giây.

Khung không phải là một trang: nó mượn run_async / later / hộp thoại của trang chứa nó (BasePage), nên mọi
truy vấn CSDL vẫn chạy ở luồng nền và tự dừng khi trang bị hủy.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from tkinter import TclError
from typing import Any, Callable, Dict, List, Optional

import customtkinter

from gui.theme import scaled
from gui.widgets import create_table
from utils.constants import SESSION_CHECK_SECONDS, SESSION_LIST_REFRESH_SECONDS, SESSION_ONLINE_SECONDS
from utils.device_info import DeviceInfo, parse_device_info

logger = logging.getLogger(__name__)

VIEW_ACTIVE = "Đang đăng nhập"
VIEW_HISTORY = "Lịch sử"
# Số phiên tối đa nạp cho một lần xem
SESSION_LIST_LIMIT = 300

STATE_ACTIVE = "ACTIVE"
# (mã cột, tiêu đề, độ rộng VỪA ĐỦ đọc trọn nội dung ở tỉ lệ 100%, căn lề)
_COLUMNS = (
    ("account", "Tài khoản", 140, "w"),
    ("machine", "Máy tính", 140, "w"),
    ("windows_user", "Người dùng Windows", 150, "w"),
    ("address", "Địa chỉ IP", 110, "center"),
    ("method", "Đăng nhập bằng", 135, "center"),
    ("created", "Đăng nhập lúc", 125, "center"),
    ("status", "Trạng thái", 240, "w"),
)
# Cột phụ: bảng hẹp hơn hẳn tổng độ rộng khai báo thì các cột này được ẩn trước (theo thứ tự khai báo)
_OPTIONAL_COLUMNS = ("method", "address")
# Bảng được phép hẹp hơn tổng độ rộng khai báo tới mức này (các cột co đều) trước khi phải ẩn cột phụ
_SQUEEZE_LIMIT = 0.9
SECONDARY_TEXT = ("#5f5f5f", "#a3a3a3")
ERROR_TEXT = ("#b91c1c", "#f87171")
# Màu chữ của phiên đã kết thúc trong bảng (đọc được trên cả nền sáng và nền tối)
ENDED_FOREGROUND = "#8a8a8a"

# "DucQuan (local, Remember)" -> ("local", "Remember")
_METHOD_PATTERN = re.compile(r"\(([^,()]+),\s*([^,()]+)\)\s*$")
_PROVIDER_NAMES = {"local": "Mật khẩu", "google": "Google"}


@dataclass(frozen=True)
class LoginSession:
    """Một dòng của bảng phiên đăng nhập."""

    session_id: int
    user_id: str
    username: str
    email: str
    device: DeviceInfo
    created_at: Optional[datetime]
    expires_at: Optional[datetime]
    revoked_at: Optional[datetime]
    state: str                          # ACTIVE / REVOKED / EXPIRED / LOCKED / CHANGED
    is_current: bool                    # Chính là phiên đang dùng phần mềm này
    # Số giây từ lần ghi nhịp hoạt động gần nhất (theo đồng hồ máy chủ CSDL). None = chưa ghi nhịp lần nào
    idle_seconds: Optional[float] = None

    @property
    def active(self) -> bool:
        """Phiên còn hiệu lực (còn đăng nhập)."""
        return self.state == STATE_ACTIVE

    @property
    def online(self) -> bool:
        """Phần mềm ở máy đó đang mở (vừa ghi nhịp hoạt động)."""
        return self.active and self.idle_seconds is not None and self.idle_seconds <= SESSION_ONLINE_SECONDS


def build_sessions(result: Dict[str, Any]) -> List[LoginSession]:
    """Đổi kết quả của MyDatabase.list_login_sessions() thành danh sách LoginSession (giữ nguyên thứ tự)."""
    sessions: List[LoginSession] = []
    for record in result.get("records") or ():
        idle: Optional[float] = None
        now, seen = record.get("NowUtc"), record.get("LastSeenAt")
        if isinstance(now, datetime) and isinstance(seen, datetime):
            try:
                idle = max(0.0, (now - seen).total_seconds())
            except TypeError:       # Một giá trị có múi giờ, một giá trị không: coi như chưa biết
                idle = None
        sessions.append(LoginSession(
            session_id=record.get("SessionId"),
            user_id=str(record.get("UserId") or ""),
            username=str(record.get("UserName") or ""),
            email=str(record.get("UserEmail") or ""),
            device=parse_device_info(record.get("DeviceInfo")),
            created_at=record.get("CreatedAt"),
            expires_at=record.get("ExpiresAt"),
            revoked_at=record.get("RevokedAt"),
            state=str(record.get("State") or ""),
            is_current=bool(record.get("IsCurrent")),
            idle_seconds=idle,
        ))
    return sessions


def describe_age(seconds: float) -> str:
    """Khoảng thời gian đã trôi qua, viết cho người đọc: "vừa xong", "5 phút trước", "3 giờ trước"..."""
    minutes = int(seconds // 60)
    if minutes < 1:
        return "vừa xong"
    if minutes < 60:
        return f"{minutes} phút trước"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} giờ trước"
    return f"{hours // 24} ngày trước"


def login_method(app: str) -> str:
    """
    Cách đăng nhập, lấy từ phần "ứng dụng" của DeviceInfo:
    "DucQuan (local, Remember)" -> "Mật khẩu (ghi nhớ)";  "DucQuan (google, Session)" -> "Google".
    "(ghi nhớ)" = người dùng chọn ghi nhớ đăng nhập: phiên còn hiệu lực cả khi đã tắt phần mềm.
    """
    match = _METHOD_PATTERN.search(app or "")
    if match is None:
        return app or ""
    provider, kind = match.group(1).strip(), match.group(2).strip().casefold()
    name = _PROVIDER_NAMES.get(provider.casefold(), provider)
    if kind == "session":
        return name
    return f"{name} (ghi nhớ)" if kind == "remember" else f"{name} ({kind})"


def status_text(session: LoginSession, format_moment: Callable[[Any], str]) -> str:
    """Cột "Trạng thái" của một phiên."""
    if session.state == STATE_ACTIVE:
        if session.online:
            # Có dấu ● đi kèm chữ: không dựa vào màu để phân biệt
            return "● Đang mở phần mềm" + (" (máy này)" if session.is_current else "")
        if session.is_current:
            return "Còn hiệu lực (máy này)"
        if session.idle_seconds is not None:
            # Còn đăng nhập (đã chọn ghi nhớ) nhưng phần mềm ở máy đó không còn ghi nhịp: đã tắt, máy ngủ, mất mạng
            return f"Không mở phần mềm · {describe_age(session.idle_seconds)}"
        # Chưa ghi nhịp lần nào: CSDL chưa có bảng ghi nhịp, hoặc máy đó chạy bản phần mềm cũ
        return "Còn hiệu lực"
    if session.state == "REVOKED":
        return f"Đã đăng xuất lúc {format_moment(session.revoked_at)}".rstrip()
    if session.state == "EXPIRED":
        return f"Hết hạn lúc {format_moment(session.expires_at)}".rstrip()
    if session.state == "LOCKED":
        return "Tài khoản bị khóa"
    if session.state == "CHANGED":
        return "Hết hiệu lực (đổi mật khẩu / quyền)"
    return session.state


class SessionsPanel(customtkinter.CTkFrame):
    """Bảng phiên đăng nhập kèm nút đăng xuất từng thiết bị. Đặt trong một trang kế thừa BasePage."""

    def __init__(self, page, *, format_moment: Callable[[Any], str]):
        """
        - page: trang chứa khung (BasePage): khung dùng page.db, page.context, page.run_async, page.later,
          page.debounce và các hộp thoại của trang.
        - format_moment: hàm đổi thời gian trong CSDL (giờ UTC) thành chữ theo giờ của máy.
        """
        super().__init__(page)
        self._page = page
        self._format = format_moment
        # Các phiên nạp lần gần nhất, và phiên ứng với từng dòng đang hiện trong bảng (khóa là mã dòng)
        self._sessions: List[LoginSession] = []
        self._rows: Dict[str, LoginSession] = {}
        # Tài khoản đang xem (None = mọi tài khoản)
        self._scope_user_id: Optional[str] = None
        self._scope_name = ""
        self._activity_available = True
        self._limit_reached = False
        self._loaded_at: Optional[datetime] = None
        # Số thứ tự của lượt nạp mới nhất: kết quả của lượt cũ hơn (về muộn) bị bỏ qua
        self._request = 0
        self._loading = 0
        # Số lượt nạp thất bại liên tiếp: càng nhiều thì lượt tự nạp kế tiếp càng thưa (mất mạng không làm đầy log)
        self._failures = 0
        self._auto_refresh = False
        self._auto_job: Optional[str] = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_header()
        self._build_table()
        self.status_label = customtkinter.CTkLabel(self, text="Chưa nạp phiên đăng nhập.", anchor="w",
                                                   justify="left", text_color=SECONDARY_TEXT)
        self.status_label.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 6))
        self._update_scope_label()

    # ------------------------------------------------------------------
    # Dựng giao diện
    # ------------------------------------------------------------------
    def _build_header(self) -> None:
        header = customtkinter.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(8, 0))
        # Cột 2 là khoảng trống co giãn: đẩy công tắc và các nút sang sát mép phải
        header.grid_columnconfigure(2, weight=1)

        title = customtkinter.CTkLabel(header, text="Phiên đăng nhập", anchor="w",
                                       font=customtkinter.CTkFont(size=15, weight="bold"))
        title.grid(row=0, column=0, sticky="w")
        self.scope_label = customtkinter.CTkLabel(header, text="", anchor="w", text_color=SECONDARY_TEXT)
        self.scope_label.grid(row=0, column=1, sticky="w", padx=(8, 0))

        self.view_switch = customtkinter.CTkSegmentedButton(
            header, values=[VIEW_ACTIVE, VIEW_HISTORY], command=self._on_view_changed)
        self.view_switch.set(VIEW_ACTIVE)
        self.view_switch.grid(row=0, column=3, padx=(0, 8))
        self.refresh_button = customtkinter.CTkButton(
            header, text="Làm mới", width=80, fg_color="transparent", border_width=1,
            text_color=("gray10", "gray90"), hover_color=("gray80", "gray30"), command=self.reload)
        self.refresh_button.grid(row=0, column=4, padx=(0, 8))
        self.revoke_button = customtkinter.CTkButton(
            header, text="Đăng xuất thiết bị đã chọn", width=190, state="disabled",
            command=self.revoke_selected)
        self.revoke_button.grid(row=0, column=5)

    def _build_table(self) -> None:
        self.table, scrollbar = create_table(self, _COLUMNS, selectmode="browse", height=5)
        self.table.grid(row=1, column=0, sticky="nsew", padx=(8, 0), pady=8)
        scrollbar.grid(row=1, column=1, sticky="ns", padx=(0, 6), pady=10)
        self.table.tag_configure("ended", foreground=ENDED_FOREGROUND)
        self.table.bind("<<TreeviewSelect>>", self._on_select)
        # Bề ngang của bảng đổi (mở trang, kéo giãn cửa sổ): chia lại bề ngang cho các cột
        self.table.bind("<Configure>",
                        lambda _event: self._page.debounce("fit_session_columns", 50, self._fit_columns),
                        add="+")

    def _fit_columns(self) -> None:
        """
        Chia hết bề ngang của bảng cho các cột theo tỉ lệ độ rộng khai báo, để không cột nào bị che.
        Bảng quá hẹp (cửa sổ nhỏ) thì tạm ẩn các cột phụ khai báo ở _OPTIONAL_COLUMNS.
        """
        available = self.table.winfo_width()    # Bề ngang thực của bảng, tính bằng điểm ảnh màn hình
        if available <= 1:                      # Bảng chưa được vẽ lần nào
            return
        widths = {column[0]: column[2] for column in _COLUMNS}
        names = list(widths)
        for optional in _OPTIONAL_COLUMNS:
            # scaled(): đổi độ rộng khai báo ở tỉ lệ 100% sang điểm ảnh theo tỉ lệ màn hình hiện tại
            if available >= _SQUEEZE_LIMIT * sum(scaled(widths[name]) for name in names):
                break
            names.remove(optional)
        if list(self.table.cget("displaycolumns")) != names:
            self.table.configure(displaycolumns=names)
        total = sum(widths[name] for name in names)
        for name in names:
            self.table.column(name, width=max(40, available * widths[name] // total))

    # ------------------------------------------------------------------
    # Trạng thái
    # ------------------------------------------------------------------
    @property
    def supported(self) -> bool:
        """Dịch vụ CSDL có hàm liệt kê phiên không (dịch vụ giả lập trong kiểm thử có thể không có)."""
        return callable(getattr(self._page.db, "list_login_sessions", None))

    @property
    def view(self) -> str:
        """Chế độ xem đang chọn: VIEW_ACTIVE hoặc VIEW_HISTORY."""
        return self.view_switch.get() or VIEW_ACTIVE

    def visible_sessions(self) -> List[LoginSession]:
        """Các phiên đang hiện trong bảng, đúng thứ tự trên màn hình."""
        return [self._rows[item] for item in self.table.get_children() if item in self._rows]

    def selected_session(self) -> Optional[LoginSession]:
        """Phiên của dòng đang chọn trong bảng, hoặc None."""
        selection = self.table.selection()
        return self._rows.get(selection[0]) if selection else None

    def _current_token(self) -> Optional[str]:
        """Token của phiên đang dùng phần mềm này (để đánh dấu "máy này"); None khi trang chạy riêng."""
        context = getattr(self._page, "context", None)
        session = context.session if context is not None else None
        return getattr(session, "token", None)

    def _update_scope_label(self) -> None:
        self.scope_label.configure(
            text=f"· của {self._scope_name}" if self._scope_user_id else "· mọi tài khoản")

    # ------------------------------------------------------------------
    # Vòng đời (trang chứa khung gọi)
    # ------------------------------------------------------------------
    def on_show(self) -> None:
        """Trang vừa được đưa ra hiển thị: nạp lại và bắt đầu tự nạp định kỳ."""
        self._auto_refresh = True
        self.reload()
        self._schedule_auto_refresh()

    def on_hide(self) -> None:
        """Người dùng chuyển sang trang khác: thôi tự nạp."""
        self._auto_refresh = False
        self._page.cancel_later(self._auto_job)
        self._auto_job = None

    def _schedule_auto_refresh(self) -> None:
        self._page.cancel_later(self._auto_job)
        self._auto_job = None
        if self._auto_refresh and self.supported:
            # Bình thường: SESSION_LIST_REFRESH_SECONDS giây. Đang lỗi: gấp đôi sau mỗi lần, tối đa 16 lần chu kỳ
            delay = SESSION_LIST_REFRESH_SECONDS * min(2 ** self._failures, 16)
            self._auto_job = self._page.later(delay * 1000, self._auto_refresh_tick)

    def _auto_refresh_tick(self) -> None:
        self._auto_job = None
        if not self._auto_refresh:
            return
        try:
            on_screen = bool(self.winfo_viewable())     # False khi cửa sổ đang ẩn ở khay hệ thống
        except TclError:
            on_screen = False
        # Không hỏi CSDL khi không ai nhìn, và không xếp thêm lượt mới khi lượt trước chưa xong
        if on_screen and self._loading == 0:
            self.reload()
        self._schedule_auto_refresh()

    # ------------------------------------------------------------------
    # Chọn tài khoản / chế độ xem
    # ------------------------------------------------------------------
    def set_account(self, account: Any) -> None:
        """
        Chỉ hiện phiên của `account` (đối tượng có user_id, username, email); None = mọi tài khoản.
        Gọi mỗi khi dòng đang chọn ở bảng tài khoản thay đổi.
        """
        user_id = (getattr(account, "user_id", None) or None) if account is not None else None
        if user_id == self._scope_user_id:
            return
        self._scope_user_id = user_id
        self._scope_name = str(getattr(account, "username", "") or getattr(account, "email", "") or "") \
            if user_id else ""
        self._update_scope_label()
        # Hiện ngay phần đã có trong bộ nhớ cho đỡ trống, rồi nạp đúng phạm vi mới từ CSDL.
        # debounce: bấm phím mũi tên lướt qua nhiều tài khoản thì chỉ truy vấn cho tài khoản dừng lại.
        self._render()
        self._page.debounce("sessions_scope", 250, self.reload)

    def _on_view_changed(self, _value: Optional[str] = None) -> None:
        self._render()
        self.reload()

    def _on_select(self, _event=None) -> None:
        session = self.selected_session()
        self.revoke_button.configure(state="normal" if session is not None and session.active else "disabled")

    # ------------------------------------------------------------------
    # Nạp dữ liệu
    # ------------------------------------------------------------------
    def reload(self) -> None:
        """Nạp phiên đăng nhập từ CSDL (luồng nền) theo tài khoản và chế độ xem đang chọn."""
        lister = getattr(self._page.db, "list_login_sessions", None)
        if not callable(lister):
            self._set_status("Dịch vụ CSDL của phần mềm không hỗ trợ xem phiên đăng nhập.")
            return
        self._request += 1
        request = self._request
        user_id = self._scope_user_id
        include_ended = self.view == VIEW_HISTORY
        token = self._current_token()
        self._loading += 1
        self.refresh_button.configure(state="disabled")

        def work():
            return lister(user_id, include_ended=include_ended, limit=SESSION_LIST_LIMIT, current_token=token)

        def finished() -> None:
            self._loading = max(0, self._loading - 1)
            if self._loading == 0:
                self.refresh_button.configure(state="normal")

        self._page.run_async(
            work,
            on_success=lambda result: self._on_loaded(request, result),
            on_error=lambda _error: self._on_loaded(request, None),
            on_done=finished,
            name="LoadLoginSessions",
        )

    def _on_loaded(self, request: int, result: Any) -> None:
        """Kết quả của một lượt nạp (chạy trên luồng giao diện)."""
        if request != self._request:        # Đã có lượt nạp mới hơn: bỏ kết quả về muộn này
            return
        if not isinstance(result, dict) or result.get("success") is not True:
            message = result.get("message") if isinstance(result, dict) else None
            self._failures += 1
            self._set_status(f"Không nạp được phiên đăng nhập: {message or 'lỗi kết nối CSDL'}", error=True)
            return
        self._failures = 0
        self._sessions = build_sessions(result)
        self._activity_available = result.get("activity_available", True) is not False
        self._limit_reached = len(self._sessions) >= SESSION_LIST_LIMIT
        self._loaded_at = datetime.now()
        self._render()

    # ------------------------------------------------------------------
    # Hiển thị
    # ------------------------------------------------------------------
    def _shown_sessions(self) -> List[LoginSession]:
        """Lọc các phiên đã nạp theo tài khoản và chế độ xem đang chọn, rồi sắp thứ tự hiển thị."""
        sessions = [session for session in self._sessions
                    if self._scope_user_id is None or session.user_id == self._scope_user_id]
        if self.view == VIEW_HISTORY:
            return sessions                 # CSDL đã trả về theo thứ tự mới nhất trước
        sessions = [session for session in sessions if session.active]
        # Đang mở phần mềm đứng trước; trong mỗi nhóm thì phiên đăng nhập gần đây hơn đứng trước
        # (sắp xếp ổn định: giữ thứ tự "mới nhất trước" của CSDL)
        return sorted(sessions, key=lambda session: not session.online)

    def _row_values(self, session: LoginSession) -> tuple:
        device = session.device
        return (
            session.username or session.email,
            device.machine or "(không rõ)",     # Phiên do bản phần mềm cũ tạo không ghi tên máy
            device.windows_user,
            device.address_text,
            login_method(device.app),
            self._format(session.created_at),
            status_text(session, self._format),
        )

    def _render(self) -> None:
        """Vẽ lại bảng theo dữ liệu đang có; giữ nguyên dòng đang chọn và vị trí cuộn."""
        table = self.table
        selection = table.selection()
        selected = selection[0] if selection else None
        top = table.yview()[0]

        children = table.get_children()
        if children:
            table.delete(*children)
        self._rows = {}
        for session in self._shown_sessions():
            item = str(session.session_id)
            if item in self._rows:          # Không thể có hai phiên trùng mã; phòng dữ liệu lạ
                continue
            self._rows[item] = session
            table.insert("", "end", iid=item, values=self._row_values(session),
                         tags=() if session.active else ("ended",))

        if selected is not None and selected in self._rows:
            table.selection_set(selected)
        table.yview_moveto(top)
        self._on_select()
        self._update_status()

    def _set_status(self, text: str, *, error: bool = False) -> None:
        self.status_label.configure(text=text, text_color=ERROR_TEXT if error else SECONDARY_TEXT)

    def _update_status(self) -> None:
        """Dòng tóm tắt dưới bảng."""
        if self._loaded_at is None:
            return
        shown = list(self._rows.values())
        if self.view == VIEW_HISTORY:
            parts = [f"{len(shown)} lần đăng nhập" if shown else "Chưa có lần đăng nhập nào được ghi lại"]
            if self._limit_reached:
                parts.append(f"chỉ hiện {SESSION_LIST_LIMIT} lần mới nhất")
            parts.append("phiên đã kết thúc quá 30 ngày được dọn tự động")
        else:
            parts = [f"{len(shown)} phiên đang đăng nhập" if shown else "Không có phiên nào đang đăng nhập"]
            if shown and self._activity_available:
                parts.append(f"{sum(1 for session in shown if session.online)} đang mở phần mềm")
            if self._limit_reached:
                parts.append(f"chỉ hiện {SESSION_LIST_LIMIT} phiên mới nhất")
        parts.append(f"cập nhật lúc {self._loaded_at:%H:%M:%S}")
        if not self._activity_available:
            parts.append("CSDL chưa chạy docs/database/07_table_auth_session_activity.sql "
                         "nên chưa biết phiên nào đang mở phần mềm")
        self._set_status(" · ".join(parts))

    # ------------------------------------------------------------------
    # Đăng xuất một thiết bị
    # ------------------------------------------------------------------
    def revoke_selected(self) -> None:
        """Nút "Đăng xuất thiết bị đã chọn": thu hồi đúng phiên của dòng đang chọn."""
        page = self._page
        session = self.selected_session()
        if session is None:
            page.show_warning("Chưa chọn phiên", "Hãy chọn một dòng trong bảng phiên đăng nhập.")
            return
        if not session.active:
            page.show_info("Phiên đã kết thúc", "Phiên này đã kết thúc nên không cần đăng xuất nữa.")
            return
        if session.is_current:
            page.show_warning("Không thực hiện được",
                              "Đây là phiên bạn đang dùng trên máy này.\n"
                              "Muốn đăng xuất, hãy dùng nút Đăng xuất của phần mềm.")
            return
        revoke = getattr(page.db, "revoke_session_by_id", None)
        if not callable(revoke):
            page.show_error("Không thực hiện được", "Dịch vụ CSDL của phần mềm không hỗ trợ đăng xuất từng thiết bị.")
            return
        name = session.username or session.email
        machine = session.device.machine or "thiết bị đã chọn"
        if not page.ask_ok_cancel(
                "Đăng xuất thiết bị",
                f"Đăng xuất tài khoản {name} khỏi {machine}?\n\n"
                f"Nếu phần mềm đang mở ở máy đó, nó sẽ quay về màn hình đăng nhập trong khoảng "
                f"{SESSION_CHECK_SECONDS} giây. Tài khoản vẫn đăng nhập lại được."):
            return

        logger.info("Đăng xuất từ xa phiên %s của người dùng %s", session.session_id, name)
        self.revoke_button.configure(state="disabled")

        def on_success(result) -> None:
            if isinstance(result, dict) and result.get("success"):
                page.show_info("Thành công", f"Đã đăng xuất tài khoản {name} khỏi {machine}.")
            else:
                message = result.get("message") if isinstance(result, dict) else None
                page.show_error("Lỗi kết nối", f"{message or 'Không thể đăng xuất thiết bị'}.\nVui lòng thử lại sau.")
            self.reload()

        def on_error(error) -> None:
            page.show_error("Lỗi kết nối", f"Không thể đăng xuất thiết bị: {error}.\nVui lòng thử lại sau.")
            self._on_select()

        page.run_async(lambda: revoke(session.session_id, session.email),
                       on_success=on_success, on_error=on_error, loading=True, name="RevokeLoginSession")
