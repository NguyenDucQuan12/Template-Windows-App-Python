"""
Trang chủ: quản lý tài khoản đăng nhập phần mềm (dành cho Admin).

Bố cục của trang (từ trên xuống):

    ┌───────────────┬───────────────┬───────────────┬───────────────┬───────────────┐
    │ Tổng tài khoản│ Đang hoạt động│ Chờ kích hoạt │ Đã khóa       │ Quản trị viên │   5 ô số liệu
    ├───────────────┴───────────────┴───────────────┴───────────────┴───────────────┤   (bấm để lọc bảng)
    │ [Tìm theo tên/email…] [Trạng thái ▾] [Quyền ▾]   Làm mới  Xuất CSV  + Tạo tài khoản │
    ├──────────────────────────────────────────────────┬────────────────────────────┤
    │ Bảng tài khoản (bấm tiêu đề cột để sắp xếp)      │ Tài khoản đang chọn        │
    │                                                  │ chi tiết + các nút thao tác│
    ├──────────────────────────────────────────────────┤                            │
    │ Phiên đăng nhập: ai đang đăng nhập ở máy nào,    │                            │
    │ lịch sử đăng nhập, đăng xuất từng thiết bị       │                            │
    └──────────────────────────────────────────────────┴────────────────────────────┘

Các chức năng:
- Tự nạp danh sách khi mở trang lần đầu; nút "Làm mới" nạp lại.
- Tìm kiếm không phân biệt hoa/thường và dấu tiếng Việt; lọc theo trạng thái, theo quyền.
- Tạo tài khoản, kích hoạt / khóa, đổi quyền, đổi mật khẩu, đăng xuất mọi thiết bị, liên kết Google, xóa.
- Xuất danh sách đang hiển thị ra tệp CSV (mở được bằng Excel).
- Khung "Phiên đăng nhập" (gui/home_sessions.py): tài khoản nào đang đăng nhập ở máy nào, lịch sử đăng nhập,
  đăng xuất từng thiết bị; phần mềm đang mở ở máy bị đăng xuất tự quay về màn hình đăng nhập sau vài giây.
- Chặn thao tác tự khóa / tự xóa / tự hạ quyền chính tài khoản đang đăng nhập (tránh mất quyền quản trị).

Mọi truy vấn CSDL chạy ở luồng nền qua self.run_async (xem gui/base_page.py); giao diện không bị đơ.
Thời gian trong CSDL là giờ UTC, trang đổi sang giờ của máy trước khi hiển thị.
"""
import csv
import logging
import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from tkinter import TclError, filedialog
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import customtkinter

# Mở comment 3 dòng bên dưới mỗi khi test (Chạy trực tiếp hàm if __main__)
# import os,sys
# PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# sys.path.append(PROJECT_DIR)

from auth.google_auth import GoogleAuthService
from gui.app_toplevel import AppToplevel
from gui.base_page import BasePage
from gui.home_sessions import SessionsPanel
from gui.theme import MISSING_VALUE_FOREGROUND, scaled
from gui.widgets import create_table
from services import app_notices
from services.database_service import MyDatabase
from utils.constants import (
    ACCOUNT_DISPLAY_TABLE_COLUMN_LIST,
    ACCOUNT_TABLE_COLUMN_LIST,
    COLOR,
    GOOGLE_CLIENT_SECRET_FILE,
    GOOGLE_OAUTH_SCOPES,
    LIST_PERMISSION,
    PERMISSION,
    SESSION_CHECK_SECONDS,
)
from utils.resource import resource_path

logger = logging.getLogger(__name__)

# Thông báo tương ứng với mã kết quả của procedure liên kết tài khoản (usp_User_LinkExternal)
_LINK_RESULT_MESSAGES = {
    "EXTERNAL_ACCOUNT_IN_USE": "Tài khoản Google này đã liên kết với một tài khoản nội bộ khác.",
    "PROVIDER_ALREADY_LINKED": "Tài khoản nội bộ của bạn đã liên kết với một tài khoản Google khác.",
    "USER_NOT_FOUND": "Tài khoản nội bộ không còn tồn tại. Hãy đăng nhập lại.",
    "USER_INACTIVE": "Tài khoản nội bộ chưa được kích hoạt hoặc đã bị khóa.",
}

# Chữ ở cột "Trạng thái"
STATUS_ACTIVE = "Đã kích hoạt"
STATUS_PENDING = "Chờ kích hoạt"        # Vừa đăng ký, chờ quản trị viên kích hoạt
STATUS_LOCKED = "Đã khóa"               # Từng được kích hoạt, sau đó bị khóa
# Lựa chọn "không lọc" của hai ô lọc
ALL_STATUSES = "Tất cả trạng thái"
ALL_ROLES = "Tất cả quyền"

# Độ rộng VỪA ĐỦ để đọc trọn nội dung và tiêu đề kèm mũi tên sắp xếp (ở tỉ lệ 100%), cùng căn lề
# từng cột của bảng; cột không có ở đây dùng (100, "center")
_COLUMN_LAYOUT: Dict[str, Tuple[int, str]] = {
    "ID": (70, "center"),
    "Người dùng": (140, "w"),
    "Tài khoản": (195, "w"),
    "Trạng thái": (105, "center"),
    "Ngày kích hoạt": (120, "center"),
    "Quyền hạn": (90, "center"),
    "Phiên bản xác thực": (80, "center"),
    "Đăng nhập gần nhất": (150, "center"),
}
# Cột phụ: cửa sổ hẹp, không đủ chỗ cho mọi cột thì các cột này được ẩn trước (theo thứ tự khai báo).
# Thông tin của cột ẩn vẫn xem được ở khung "Tài khoản đang chọn".
_OPTIONAL_COLUMNS = ("Ngày kích hoạt",)

# Màu trạng thái (kèm chữ, không dùng màu một mình): tốt / cần chú ý / nghiêm trọng
TILE_GOOD_COLOR = "#0aac23"
TILE_WARNING_COLOR = "#fbb315"
TILE_CRITICAL_COLOR = "#dc3c3d"
SECONDARY_TEXT = ("#5f5f5f", "#a3a3a3")
EMAIL_PATTERN = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


def _column_layout(name: str) -> Tuple[int, str]:
    """(độ rộng ở tỉ lệ 100%, căn lề) của cột `name`."""
    return _COLUMN_LAYOUT.get(name, (100, "center"))


@dataclass(frozen=True)
class SelectedAccount:
    """
    Một tài khoản trong bảng (cũng là tài khoản đang được chọn).
    Được "chụp" lại tại thời điểm bấm nút nên luồng nền không phải đọc trạng thái giao diện.
    """
    user_id: str
    username: str
    email: str
    is_active: Any
    activated_at: Any
    role: str
    auth_version: Any
    # Thông tin thêm lấy từ `records` của usp_User_List; None nếu nguồn dữ liệu không trả về
    full_name: Optional[str] = None
    phone_number: Optional[str] = None
    created_at: Any = None
    last_login_at: Any = None
    has_local_password: Optional[bool] = None
    has_details: bool = False           # True: các trường "thông tin thêm" ở trên là dữ liệu thật

    @property
    def active(self) -> bool:
        """Tài khoản đang được phép đăng nhập."""
        return self.is_active in (True, 1)

    @property
    def status_text(self) -> str:
        """Chữ hiển thị ở cột "Trạng thái"."""
        if self.active:
            return STATUS_ACTIVE
        return STATUS_LOCKED if self.activated_at is not None else STATUS_PENDING


def to_local(value: Any) -> Any:
    """Thời gian trong CSDL là giờ UTC (không kèm múi giờ) -> đổi sang giờ của máy này."""
    if isinstance(value, datetime):
        moment = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
        try:
            return moment.astimezone().replace(tzinfo=None)
        except (OSError, OverflowError, ValueError):
            # Windows không đổi được múi giờ cho ngày trước 1970 hoặc quá xa (OSError 22). Giữ nguyên giờ UTC
            # thay vì để một dòng dữ liệu lạ làm việc vẽ cả bảng dừng giữa chừng.
            return moment.replace(tzinfo=None)
    return value


def format_moment(value: Any) -> str:
    """Ngày giờ dạng 05/01/2026 15:30 (đã đổi sang giờ của máy); None -> chuỗi rỗng."""
    if value is None:
        return ""
    value = to_local(value)
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    return str(value)


def fold_text(value: Any) -> str:
    """Chữ thường, bỏ dấu tiếng Việt: "Nguyễn Đức" -> "nguyen duc". Dùng để tìm kiếm và sắp xếp."""
    text = unicodedata.normalize("NFD", str(value or "").casefold())
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return text.replace("đ", "d")


def build_accounts(result: Dict[str, Any]) -> List[SelectedAccount]:
    """
    Đổi kết quả của MyDatabase.get_information_all_user() thành danh sách tài khoản.
    - data   : các dòng (UserId, UserName, Email, IsActivate, ActivatedAt, Privilege, AuthVersion)
    - records: các dòng đầy đủ dạng dict (có thêm LastLoginAt, CreatedAt, FullName...), có thể rỗng.
    """
    details = {}
    for record in result.get("records") or []:
        if isinstance(record, dict) and record.get("UserId") is not None:
            details[str(record["UserId"])] = record

    accounts: List[SelectedAccount] = []
    for row in result.get("data") or []:
        values = tuple(row)
        if len(values) < 7:
            logger.warning("Bỏ qua dòng tài khoản thiếu cột: nhận %d cột", len(values))
            continue
        extra = details.get(str(values[0]))
        accounts.append(SelectedAccount(
            user_id=values[0], username=values[1], email=values[2], is_active=values[3],
            activated_at=values[4], role=values[5], auth_version=values[6],
            full_name=extra.get("FullName") if extra else None,
            phone_number=extra.get("PhoneNumber") if extra else None,
            created_at=extra.get("CreatedAt") if extra else None,
            last_login_at=extra.get("LastLoginAt") if extra else None,
            has_local_password=(bool(extra["HasLocalPassword"])
                                if extra and extra.get("HasLocalPassword") is not None else None),
            has_details=extra is not None,
        ))
    return accounts


def summarize(accounts: Sequence[SelectedAccount]) -> Dict[str, int]:
    """Số liệu cho các ô ở đầu trang."""
    return {
        "total": len(accounts),
        "active": sum(1 for account in accounts if account.active),
        "pending": sum(1 for account in accounts if account.status_text == STATUS_PENDING),
        "locked": sum(1 for account in accounts if account.status_text == STATUS_LOCKED),
        "admins": sum(1 for account in accounts if account.role == PERMISSION["ADMIN"]),
    }


def csv_safe(value: Any) -> str:
    """
    Giá trị ghi vào CSV. Ô bắt đầu bằng = + - @ bị Excel hiểu là CÔNG THỨC (tên người dùng do chính họ
    đặt lúc đăng ký), nên thêm dấu nháy đơn phía trước để Excel coi là chữ.
    """
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


class StatTile(customtkinter.CTkFrame):
    """Một ô số liệu: nhãn nhỏ ở trên, con số lớn ở dưới. Bấm vào ô để lọc bảng theo số liệu đó."""

    def __init__(self, master, label: str, *, dot_color: Optional[str] = None,
                 command: Optional[Callable[[], None]] = None):
        # Nền của ô lấy theo màu "khung nằm trên khung" của bộ giao diện, giống khung bảng bên dưới
        super().__init__(master, corner_radius=10,
                         fg_color=customtkinter.ThemeManager.theme["CTkFrame"]["top_fg_color"])
        self._command = command
        self.grid_columnconfigure(1, weight=1)
        column = 0
        widgets: List[Any] = [self]
        if dot_color:
            # Chấm màu đi kèm NHÃN CHỮ: trạng thái không bao giờ chỉ thể hiện bằng màu
            dot = customtkinter.CTkLabel(self, text="●", text_color=dot_color, width=12,
                                         font=customtkinter.CTkFont(size=11))
            dot.grid(row=0, column=0, padx=(14, 0), pady=(10, 0), sticky="w")
            widgets.append(dot)
            column = 1
        self.label = customtkinter.CTkLabel(self, text=label, anchor="w", text_color=SECONDARY_TEXT,
                                            font=customtkinter.CTkFont(size=12))
        self.label.grid(row=0, column=column, columnspan=2 - column, sticky="w",
                        padx=(6 if dot_color else 14, 10), pady=(10, 0))
        self.value_label = customtkinter.CTkLabel(self, text="–", anchor="w",
                                                  font=customtkinter.CTkFont(size=26, weight="bold"))
        self.value_label.grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 10))
        widgets += [self.label, self.value_label]
        if command is not None:
            for widget in widgets:
                widget.bind("<Button-1>", self._on_click)
                widget.configure(cursor="hand2")

    def _on_click(self, _event=None) -> None:
        if self._command is not None:
            self._command()

    def set_value(self, value: Optional[int]) -> None:
        """Đổi con số (None = chưa có dữ liệu)."""
        self.value_label.configure(text="–" if value is None else f"{value:,}".replace(",", "."))


class CreateAccountDialog(AppToplevel):
    """Hộp thoại "Tạo tài khoản": quản trị viên tạo tài khoản cho người khác, chọn quyền và kích hoạt luôn."""

    def __init__(self, master, *, on_submit: Callable[[Dict[str, Any]], None]):
        """on_submit nhận dict {email, username, password, role, activate} khi biểu mẫu hợp lệ."""
        super().__init__(master)
        self._on_submit = on_submit
        self._closed = False
        self.title("Tạo tài khoản")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _event: self.close())
        self.bind("<Return>", lambda _event: self.submit())

        body = customtkinter.CTkFrame(self, corner_radius=0)
        body.pack(fill="both", expand=True)
        customtkinter.CTkLabel(body, text="Tạo tài khoản mới",
                               font=customtkinter.CTkFont(size=18, weight="bold")) \
            .grid(row=0, column=0, columnspan=2, padx=20, pady=(18, 10), sticky="w")

        def add_entry(row: int, label: str, placeholder: str, show: str = ""):
            customtkinter.CTkLabel(body, text=label).grid(row=row, column=0, padx=(20, 10), pady=6, sticky="w")
            entry = customtkinter.CTkEntry(body, width=300, placeholder_text=placeholder, show=show)
            entry.grid(row=row, column=1, padx=(0, 20), pady=6, sticky="w")
            return entry

        self.ent_email = add_entry(1, "Email đăng nhập:", "ten@congty.com")
        self.ent_username = add_entry(2, "Tên hiển thị:", "Nguyễn Văn A")
        self.ent_password = add_entry(3, "Mật khẩu:", "Mật khẩu tạm, người dùng nên đổi sau", show="*")
        self.ent_confirm = add_entry(4, "Nhập lại mật khẩu:", "Nhập lại mật khẩu", show="*")

        customtkinter.CTkLabel(body, text="Quyền:").grid(row=5, column=0, padx=(20, 10), pady=6, sticky="w")
        self.role = customtkinter.StringVar(value=PERMISSION["USER"])
        customtkinter.CTkOptionMenu(body, values=LIST_PERMISSION, variable=self.role, width=140) \
            .grid(row=5, column=1, padx=(0, 20), pady=6, sticky="w")

        self.activate = customtkinter.BooleanVar(value=True)
        customtkinter.CTkCheckBox(body, text="Kích hoạt ngay (người dùng đăng nhập được liền)",
                                  variable=self.activate) \
            .grid(row=6, column=0, columnspan=2, padx=20, pady=(8, 4), sticky="w")

        self.lbl_status = customtkinter.CTkLabel(body, text="", wraplength=440, justify="left", anchor="w",
                                                 text_color=("#b91c1c", "#f87171"))
        self.lbl_status.grid(row=7, column=0, columnspan=2, padx=20, pady=(4, 4), sticky="ew")

        buttons = customtkinter.CTkFrame(body, fg_color="transparent")
        buttons.grid(row=8, column=0, columnspan=2, padx=20, pady=(4, 16), sticky="e")
        self.btn_cancel = customtkinter.CTkButton(buttons, text="Hủy", width=90, fg_color="gray40",
                                                  hover_color="gray30", command=self.close)
        self.btn_cancel.grid(row=0, column=0, padx=(0, 10))
        self.btn_create = customtkinter.CTkButton(buttons, text="Tạo tài khoản", width=140, command=self.submit)
        self.btn_create.grid(row=0, column=1)

        # Nội dung đã dựng xong: hiện hộp thoại phía trên cửa sổ chính, giữ quyền nhập liệu (xem AppToplevel)
        self.present(center_on=master, modal=True, focus=self.ent_email)

    def collect(self) -> Dict[str, Any]:
        """Đọc và kiểm tra biểu mẫu. Ném ValueError (thông báo tiếng Việt) nếu thiếu/sai."""
        email = self.ent_email.get().strip()
        username = self.ent_username.get().strip()
        password = self.ent_password.get()
        if len(email) > 254 or not EMAIL_PATTERN.fullmatch(email):
            raise ValueError("Email không hợp lệ.")
        if not username:
            raise ValueError("Hãy nhập tên hiển thị.")
        if len(username) > 200:
            raise ValueError("Tên hiển thị dài quá 200 ký tự.")
        if not password:
            raise ValueError("Hãy nhập mật khẩu.")
        if len(password.encode("utf-16-le", "surrogatepass")) // 2 > 1024:    # đếm đơn vị UTF-16 như tầng CSDL
            raise ValueError("Mật khẩu vượt giới hạn độ dài của ứng dụng.")
        if password != self.ent_confirm.get():
            raise ValueError("Hai lần nhập mật khẩu không khớp.")
        role = self.role.get()
        if role not in LIST_PERMISSION:
            raise ValueError("Quyền không hợp lệ.")
        return {"email": email, "username": username, "password": password, "role": role,
                "activate": bool(self.activate.get())}

    def submit(self) -> None:
        """Nút "Tạo tài khoản": kiểm tra rồi giao cho trang thực hiện (trang sẽ đóng hộp thoại khi xong)."""
        if self._closed or str(self.btn_create.cget("state")) == "disabled":
            return
        try:
            values = self.collect()
        except ValueError as exc:
            self.set_status(str(exc))
            return
        self.set_status("")
        self._on_submit(values)

    @property
    def is_open(self) -> bool:
        """Hộp thoại còn mở (chưa bị đóng bằng nút Hủy, dấu X hay phím Esc)."""
        return not self._closed

    def set_status(self, text: str) -> None:
        """Hiện thông báo lỗi ngay trong hộp thoại."""
        if not self._closed:
            self.lbl_status.configure(text=text)

    def set_busy(self, busy: bool) -> None:
        """Khóa/mở nút trong lúc đang tạo tài khoản."""
        if self._closed:
            return
        self.btn_create.configure(state="disabled" if busy else "normal",
                                  text="Đang tạo…" if busy else "Tạo tài khoản")

    def close(self) -> None:
        """Đóng hộp thoại (gọi nhiều lần vẫn an toàn)."""
        if self._closed:
            return
        self._closed = True
        try:
            self.grab_release()
        except TclError:
            pass
        self.destroy()


class HomePage(BasePage):
    """
    Tạo giao diện cho trang chủ của phần mềm
    """
    def __init__(self, parent, database_service: MyDatabase, app_context=None):

        # Truyền vào đối tượng của phần mềm chính
        super().__init__(parent, database_service, app_context=app_context)

        # Lưới của trang: cột 0 (bảng) co giãn, cột 1 (khung thao tác) rộng cố định; hàng 2 (bảng tài khoản)
        # và hàng 3 (phiên đăng nhập) chia nhau chiều cao còn lại theo tỉ lệ 3 : 2
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=3)
        self.grid_rowconfigure(3, weight=2)

        # Tài khoản đang chọn và dữ liệu gốc của từng dòng trong bảng (khóa là mã dòng của Treeview)
        self._selected: Optional[SelectedAccount] = None
        self._accounts: Dict[str, SelectedAccount] = {}
        # Toàn bộ tài khoản đã nạp (chưa lọc) và thời điểm nạp
        self._all_accounts: List[SelectedAccount] = []
        self._loaded_at: Optional[datetime] = None
        self._loaded_once = False
        self._loading = False
        # True: có yêu cầu nạp lại tới trong lúc đang nạp dở -> nạp thêm một lượt ngay khi lượt hiện tại xong
        self._reload_pending = False
        # Cột đang sắp xếp (None = giữ thứ tự của CSDL: tài khoản mới tạo đứng trước)
        self._sort_column: Optional[str] = None
        self._sort_descending = False
        self._create_dialog: Optional[CreateAccountDialog] = None

        # Dịch vụ đăng nhập Google chỉ được tạo khi người dùng bấm "Liên kết Google"
        self._google_service: Optional[GoogleAuthService] = None
        # Mã của thao tác liên kết Google đang chạy (None = không có). Kết quả của thao tác cũ bị bỏ qua.
        self._link_operation: Optional[str] = None

        self.create_summary_tiles(row=0)
        self.create_toolbar(row=1)
        self.treeview_account = self.create_treeview_account_login_frame(
            row=2, column=0, title="Danh sách tài khoản")
        self.create_setting_account_login_frame(row=2, column=1, rowspan=2, title="Tài khoản đang chọn")
        # Khung phiên đăng nhập nằm dưới bảng tài khoản; chọn một tài khoản thì khung chỉ hiện phiên của tài khoản đó
        self.sessions_panel = SessionsPanel(self, format_moment=format_moment)
        self.sessions_panel.grid(row=3, column=0, padx=5, pady=(0, 6), sticky="nsew")
        self._refresh_action_buttons()
        self._show_account_details(None)

    # ------------------------------------------------------------------
    # Vòng đời của trang
    # ------------------------------------------------------------------
    def on_show(self) -> None:
        """Mở trang lần đầu thì tự nạp danh sách (không bật màn hình chờ, không bật hộp thoại)."""
        if not self._loaded_once and not self._loading:
            self.get_info_all_user(silent=True)
        # Nạp phiên đăng nhập và tự nạp lại định kỳ trong lúc trang đang hiện
        self.sessions_panel.on_show()

    def on_hide(self) -> None:
        """Chuyển sang trang khác: khung phiên đăng nhập thôi tự nạp lại."""
        self.sessions_panel.on_hide()

    # ------------------------------------------------------------------
    # Dựng giao diện
    # ------------------------------------------------------------------
    def create_summary_tiles(self, row: int) -> None:
        """Hàng ô số liệu ở đầu trang. Bấm một ô để lọc bảng theo đúng nhóm tài khoản đó."""
        frame = customtkinter.CTkFrame(self, fg_color="transparent")
        frame.grid(row=row, column=0, columnspan=2, sticky="ew", padx=5, pady=(6, 0))
        # Mỗi ô: (mã số liệu, nhãn, màu chấm trạng thái, lọc theo trạng thái, lọc theo quyền khi bấm vào ô)
        definitions = (
            ("total", "Tổng tài khoản", None, ALL_STATUSES, ALL_ROLES),
            ("active", "Đang hoạt động", TILE_GOOD_COLOR, STATUS_ACTIVE, ALL_ROLES),
            ("pending", STATUS_PENDING, TILE_WARNING_COLOR, STATUS_PENDING, ALL_ROLES),
            ("locked", STATUS_LOCKED, TILE_CRITICAL_COLOR, STATUS_LOCKED, ALL_ROLES),
            ("admins", "Quản trị viên", None, ALL_STATUSES, PERMISSION["ADMIN"]),
        )
        self.tiles: Dict[str, StatTile] = {}
        for index, (key, label, color, status, role) in enumerate(definitions):
            # uniform="tiles": năm ô luôn rộng bằng nhau dù nhãn dài ngắn khác nhau
            frame.grid_columnconfigure(index, weight=1, uniform="tiles")
            # status=status, role=role: "chụp" giá trị của vòng lặp hiện tại cho hàm lambda
            tile = StatTile(frame, label, dot_color=color,
                            command=lambda status=status, role=role: self.set_filters(status, role))
            tile.grid(row=0, column=index, sticky="ew", padx=(0 if index == 0 else 6, 0))
            self.tiles[key] = tile

    def create_toolbar(self, row: int) -> None:
        """Thanh công cụ: tìm kiếm, hai ô lọc và các nút Làm mới / Xuất CSV / Tạo tài khoản."""
        frame = customtkinter.CTkFrame(self, fg_color="transparent")
        frame.grid(row=row, column=0, columnspan=2, sticky="ew", padx=5, pady=(8, 2))
        # Cột 3 là khoảng trống co giãn: đẩy ba nút bấm sang sát mép phải
        frame.grid_columnconfigure(3, weight=1)

        self.search_entry = customtkinter.CTkEntry(frame, width=250,
                                                   placeholder_text="Tìm theo tên hoặc email…")
        self.search_entry.grid(row=0, column=0, padx=(0, 6))
        # Gõ tới đâu lọc tới đó, nhưng chờ người dùng ngừng gõ 200 ms để không lọc lại ở từng phím
        self.search_entry.bind("<KeyRelease>", lambda _event: self.debounce("filter", 200, self._apply_filters))
        self.search_entry.bind("<Return>", lambda _event: self._apply_filters())
        self.search_entry.bind("<Escape>", lambda _event: self._clear_search())

        self.status_filter = customtkinter.CTkOptionMenu(
            frame, width=150, values=[ALL_STATUSES, STATUS_ACTIVE, STATUS_PENDING, STATUS_LOCKED],
            command=lambda _value: self._apply_filters())
        self.status_filter.grid(row=0, column=1, padx=(0, 6))
        self.role_filter = customtkinter.CTkOptionMenu(
            frame, width=125, values=[ALL_ROLES] + list(LIST_PERMISSION),
            command=lambda _value: self._apply_filters())
        self.role_filter.grid(row=0, column=2, padx=(0, 6))

        self.refresh_button = customtkinter.CTkButton(
            frame, text="Làm mới", width=90, anchor="center", command=self.get_info_all_user)
        self.refresh_button.grid(row=0, column=4, padx=(0, 6))
        self.export_button = customtkinter.CTkButton(
            frame, text="Xuất CSV", width=90, fg_color="transparent", border_width=1,
            text_color=("gray10", "gray90"), hover_color=("gray80", "gray30"), command=self.export_accounts)
        self.export_button.grid(row=0, column=5, padx=(0, 6))
        self.create_account_button = customtkinter.CTkButton(
            frame, text="+ Tạo tài khoản", width=130, command=self.open_create_account_dialog)
        self.create_account_button.grid(row=0, column=6)

    def create_treeview_account_login_frame(self, row, column, rowspan=1, columnspan=1,
                                            title="Tiêu đề của bảng"):
        """"
        Tạo frame bao gồm hàng đầu tiên là tiêu đề và hàng thứ hai là Treeview để hiển thị danh sách
        """
        # Tạo frame để chứa Treeview và tiêu đề
        frame_configure = customtkinter.CTkFrame(self)
        frame_configure.grid(row=row, rowspan=rowspan, column=column, columnspan=columnspan,
                             padx=5, pady=6, sticky="nsew")

        # Hàng đầu tiên là tiêu đề không cần kéo dãn, hàng thứ hai là Treeview sẽ kéo dãn theo kích thước của frame
        frame_configure.grid_rowconfigure(1, weight=1)
        frame_configure.grid_columnconfigure(0, weight=1)

        # Tạo tiêu đề cho bảng
        label_treeview = customtkinter.CTkLabel(
            frame_configure, bg_color="transparent", anchor="w", text=title,
            font=customtkinter.CTkFont(size=15, weight="bold"))
        label_treeview.grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 0))

        # Dòng trạng thái nằm cùng hàng với tiêu đề, sát mép phải: số tài khoản đang hiển thị, giờ nạp, lỗi nạp
        self.summary_label = customtkinter.CTkLabel(
            frame_configure, text="Chưa nạp danh sách tài khoản.", anchor="e", text_color=SECONDARY_TEXT)
        self.summary_label.grid(row=0, column=0, columnspan=2, sticky="e", padx=12, pady=(8, 0))

        # Tạo treeview table đưa vào frame
        treeview = self.create_treeview_table(parent=frame_configure, number_value=10)

        # Gọi hàm xử lý khi lựa chọn thay đổi, kể cả bằng bàn phím.
        treeview.bind("<<TreeviewSelect>>", self.on_treeview_select)

        return treeview

    def create_treeview_table(self, parent, number_value):
        """
        Tạo treeview để hiển thị danh sách dữ liệu theo bảng.
        Màu sắc/phông chữ của bảng được cấu hình một lần cho toàn ứng dụng trong gui/theme.py.
        """
        columns = [(name, name, *_column_layout(name)) for name in ACCOUNT_TABLE_COLUMN_LIST]
        # Chỉ cho chọn một tài khoản mỗi lần; số hàng muốn hiển thị = number_value
        treeview, scrollbar = create_table(parent, columns, selectmode="browse", height=number_value)
        # Cột ID và "Phiên bản xác thực" là cột ẩn: vẫn có trong dữ liệu nhưng không hiển thị
        treeview.configure(displaycolumns=ACCOUNT_DISPLAY_TABLE_COLUMN_LIST)
        # Bấm tiêu đề cột để sắp xếp theo cột đó; bấm lần nữa để đảo chiều
        for name in ACCOUNT_TABLE_COLUMN_LIST:
            treeview.heading(name, command=lambda column=name: self.sort_by(column))
        # Mỗi khi bề ngang của bảng đổi (mở trang, kéo giãn cửa sổ) thì chia lại bề ngang cho các cột
        treeview.bind("<Configure>", lambda _event: self.debounce("fit_columns", 50, self._fit_columns),
                      add="+")

        # Đặt Treeview xuống hàng (row=1) để không đè tiêu đề
        treeview.grid(row=1, column=0, sticky="nsew", padx=(8, 0), pady=8)
        scrollbar.grid(row=1, column=1, sticky="ns", padx=(0, 6), pady=10)

        # Màu đỏ cho tài khoản chưa đăng nhập được (chờ kích hoạt / đã khóa) để admin chú ý
        treeview.tag_configure('missing', foreground=MISSING_VALUE_FOREGROUND)
        return treeview

    def _fit_columns(self) -> None:
        """
        Chia bề ngang của bảng cho các cột để bảng luôn vừa khít, không cột nào bị che mất:
        1. Không đủ chỗ cho mọi cột (cửa sổ hẹp) -> tạm ẩn các cột phụ khai báo ở _OPTIONAL_COLUMNS.
        2. Chia hết bề ngang cho các cột còn lại theo đúng tỉ lệ độ rộng khai báo ở _COLUMN_LAYOUT.
        Cần tự làm vì Treeview không tự co cột ở lần hiển thị đầu tiên khi chỗ trống hẹp hơn tổng độ rộng cột.
        """
        treeview = self.treeview_account
        available = treeview.winfo_width()      # Bề ngang thực của bảng, tính bằng điểm ảnh màn hình
        if available <= 1:                      # Bảng chưa được vẽ lần nào
            return
        names = list(ACCOUNT_DISPLAY_TABLE_COLUMN_LIST)
        # scaled(): đổi độ rộng khai báo ở tỉ lệ 100% sang điểm ảnh theo tỉ lệ màn hình hiện tại (125%, 150%...)
        needed = sum(scaled(_column_layout(name)[0]) for name in names)
        for optional in _OPTIONAL_COLUMNS:
            if needed <= available:
                break
            if optional in names:
                names.remove(optional)
                needed -= scaled(_column_layout(optional)[0])
        if list(treeview.cget("displaycolumns")) != names:
            treeview.configure(displaycolumns=names)
        total = sum(_column_layout(name)[0] for name in names)
        for name in names:
            treeview.column(name, width=max(40, available * _column_layout(name)[0] // total))

    def create_setting_account_login_frame(self, row, column, rowspan, title):
        """
        Khung bên phải: chi tiết tài khoản đang chọn và các nút thao tác với tài khoản đó
        """
        frame_configure = customtkinter.CTkFrame(self)
        frame_configure.grid(row=row, column=column, rowspan=rowspan, padx=(0, 5), pady=6, sticky="nsew")
        frame_configure.grid_columnconfigure((0, 1), weight=1, uniform="actions")

        title_label = customtkinter.CTkLabel(master=frame_configure, text=title, anchor="w",
                                             bg_color="transparent",
                                             font=customtkinter.CTkFont(size=15, weight="bold"))
        title_label.grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 2))

        # Chi tiết tài khoản đang chọn
        self.detail_name = customtkinter.CTkLabel(frame_configure, text="", anchor="w", justify="left",
                                                  wraplength=300,
                                                  font=customtkinter.CTkFont(size=14, weight="bold"))
        self.detail_name.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12)
        # height=118: giữ sẵn chỗ cho 6 dòng chữ để các nút bên dưới không nhảy lên xuống khi đổi tài khoản
        self.detail_info = customtkinter.CTkLabel(frame_configure, text="", anchor="nw", justify="left",
                                                  wraplength=300, height=118, text_color=SECONDARY_TEXT)
        self.detail_info.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 6))

        self.activate_account_button = customtkinter.CTkButton(
            frame_configure, text="Kích hoạt tài khoản", anchor="center", state="disabled",
            command=self.activate_account_user)
        self.activate_account_button.grid(row=3, column=0, padx=(12, 4), pady=6, sticky="ew")

        self.disable_account_button = customtkinter.CTkButton(
            frame_configure, text="Khóa tài khoản", anchor="center", state="disabled",
            command=lambda: self.activate_account_user(activate=False))
        self.disable_account_button.grid(row=3, column=1, padx=(4, 12), pady=6, sticky="ew")

        self.change_role_account_button = customtkinter.CTkButton(
            frame_configure, text="Thay đổi quyền", anchor="center", state="disabled",
            fg_color="#b9770e", text_color="black", command=self.change_role_user)
        self.change_role_account_button.grid(row=4, column=0, padx=(12, 4), pady=6, sticky="ew")

        # OptionMenu hiển thị danh sách quyền hạn người dùng
        self.optionmenu_privilege_user = customtkinter.StringVar(value=LIST_PERMISSION[-1])
        optionmenu = customtkinter.CTkOptionMenu(
            frame_configure, values=LIST_PERMISSION, anchor="center",
            variable=self.optionmenu_privilege_user)
        optionmenu.grid(row=4, column=1, padx=(4, 12), pady=6, sticky="ew")

        self.revoke_sessions_button = customtkinter.CTkButton(
            frame_configure, text="Đăng xuất mọi thiết bị", anchor="center", state="disabled",
            command=self.revoke_sessions_user)
        self.revoke_sessions_button.grid(row=5, column=0, padx=(12, 4), pady=6, sticky="ew")

        self.link_google_button = customtkinter.CTkButton(
            frame_configure, text="Liên kết Google", anchor="center", state="disabled",
            command=self.start_link_account)
        self.link_google_button.grid(row=5, column=1, padx=(4, 12), pady=6, sticky="ew")

        # input để nhập đổi mật khẩu
        self.input_change_password = customtkinter.CTkEntry(
            frame_configure, placeholder_text="Nhập mật khẩu mới", show="*", width=150)
        self.input_change_password.grid(row=6, column=0, padx=(12, 4), pady=(12, 6), sticky="ew")
        # input để nhập lại mật khẩu
        self.input_change_password_again = customtkinter.CTkEntry(
            frame_configure, placeholder_text="Nhập lại mật khẩu mới", show="*", width=150)
        self.input_change_password_again.grid(row=6, column=1, padx=(4, 12), pady=(12, 6), sticky="ew")

        self.change_password_account_button = customtkinter.CTkButton(
            frame_configure, text="Đổi mật khẩu", anchor="center", state="disabled",
            fg_color=COLOR["WARNING_BUTTON_COLOR"], text_color="black",
            command=self.change_password_user)
        self.change_password_account_button.grid(row=7, column=0, columnspan=2, padx=12, pady=6, sticky="ew")

        self.delete_account_button = customtkinter.CTkButton(
            frame_configure, text="Xóa tài khoản", anchor="center", state="disabled",
            fg_color=COLOR["DANGER_BUTTON_COLOR"], command=self.delete_account_user)
        self.delete_account_button.grid(row=8, column=0, columnspan=2, padx=12, pady=(18, 10), sticky="ew")

    # ------------------------------------------------------------------
    # Lựa chọn trong bảng và trạng thái nút bấm
    # ------------------------------------------------------------------
    def _action_buttons(self) -> Sequence[customtkinter.CTkButton]:
        """Các nút chỉ dùng được khi đang chọn một tài khoản."""
        return (
            self.activate_account_button,
            self.disable_account_button,
            self.delete_account_button,
            self.change_role_account_button,
            self.change_password_account_button,
            self.revoke_sessions_button,
            self.link_google_button,
        )

    def _set_action_buttons(self, state: str) -> None:
        for button in self._action_buttons():
            button.configure(state=state)

    def _refresh_action_buttons(self) -> None:
        """Mở các nút thao tác khi có tài khoản được chọn, khóa khi không có."""
        self._set_action_buttons("normal" if self._selected is not None else "disabled")
        # Đang liên kết Google dở thì giữ nút liên kết ở trạng thái khóa
        if self._link_operation is not None:
            self.link_google_button.configure(state="disabled")

    def on_treeview_select(self, _event=None):
        """
        Xử lý sự kiện chọn dòng trong Treeview (bằng chuột hoặc bàn phím)
        """
        selected_items = self.treeview_account.selection()
        account = self._accounts.get(selected_items[0]) if selected_items else None
        # Không cho thao tác nếu không có dòng nào được chọn hoặc dòng không có UserId.
        self._selected = account if account is not None and account.user_id else None
        self._refresh_action_buttons()
        self._show_account_details(self._selected)
        self.sessions_panel.set_account(self._selected)

    def clear_selected_account(self):
        """
        Xóa thông tin tài khoản đang chọn và khóa các nút thao tác.
        """
        self._selected = None
        self._refresh_action_buttons()
        self._show_account_details(None)
        self.sessions_panel.set_account(None)

    def _require_selection(self) -> Optional[SelectedAccount]:
        """Trả về tài khoản đang chọn; nếu chưa chọn thì nhắc người dùng."""
        if self._selected is None:
            self.show_warning("Chưa chọn tài khoản", "Vui lòng chọn một tài khoản trước khi thao tác.")
        return self._selected

    def _current_user_email(self) -> str:
        """Email (chữ thường) của tài khoản đang đăng nhập; "" khi trang chạy riêng, không có phiên."""
        # self.context là None khi trang được mở riêng để chạy thử (xem cuối tệp)
        email = self.context.user_email if self.context is not None else None
        return str(email or "").strip().casefold()

    def _is_current_user(self, account: SelectedAccount) -> bool:
        """`account` có phải chính tài khoản đang đăng nhập phần mềm không."""
        current = self._current_user_email()
        return bool(current) and str(account.email or "").strip().casefold() == current

    def _show_account_details(self, account: Optional[SelectedAccount]) -> None:
        """Điền khung chi tiết bên phải theo tài khoản đang chọn."""
        if account is None:
            self.detail_name.configure(text="Chưa chọn tài khoản")
            self.detail_info.configure(text="Bấm một dòng trong bảng để xem chi tiết và thao tác.")
            return
        name = account.full_name or account.username or ""
        if self._is_current_user(account):
            name += "  (bạn)"
        lines = [str(account.email or ""), f"Quyền: {account.role}   •   {account.status_text}"]
        if account.activated_at is not None:
            lines.append(f"Kích hoạt lúc: {format_moment(account.activated_at)}")
        if account.has_details:
            lines.append("Đăng nhập gần nhất: "
                         + (format_moment(account.last_login_at) or "chưa đăng nhập lần nào"))
            if account.created_at is not None:
                lines.append(f"Tạo lúc: {format_moment(account.created_at)}")
            if account.phone_number:
                lines.append(f"Điện thoại: {account.phone_number}")
            if account.has_local_password is False:
                lines.append("Chưa có mật khẩu nội bộ (đăng nhập bằng Google)")
        self.detail_name.configure(text=name)
        self.detail_info.configure(text="\n".join(lines))

    # ------------------------------------------------------------------
    # Tải danh sách tài khoản
    # ------------------------------------------------------------------
    def get_info_all_user(self, silent: bool = False):
        """
        Nạp danh sách tài khoản từ CSDL và hiển thị lên bảng.
        silent=True (tự nạp khi mở trang): không bật màn hình chờ, lỗi chỉ ghi ở dòng trạng thái.
        """
        if not silent:
            # Bấm "Làm mới" hoặc vừa thao tác xong với một tài khoản (khóa, đổi quyền, đăng xuất mọi thiết bị...):
            # phiên đăng nhập cũng có thể vừa đổi theo
            self.sessions_panel.reload()
        if self._loading:
            # Đang nạp dở (ví dụ lượt tự nạp lúc mở trang) mà dữ liệu vừa thay đổi: ghi nhớ để nạp thêm
            # một lượt nữa, vì lượt đang chạy có thể đã đọc CSDL TRƯỚC thay đổi đó.
            self._reload_pending = True
            return
        self._loading = True
        self._reload_pending = False
        self.refresh_button.configure(state="disabled")
        self.summary_label.configure(text="Đang nạp danh sách tài khoản…", text_color=SECONDARY_TEXT)

        def finished() -> None:
            self._loading = False
            self.refresh_button.configure(state="normal")
            if self._reload_pending:
                self.get_info_all_user(silent=True)

        # Truy vấn trong luồng nền, kết quả trả về luồng giao diện
        self.run_async(
            self.db.get_information_all_user,
            on_success=lambda result: self.process_data_all_user(result, silent=silent),
            on_error=lambda error: self._on_load_error(error, silent=silent),
            on_done=finished,
            loading=not silent,
            name="LoadAccounts",
        )

    def _on_load_error(self, error: BaseException, silent: bool = False) -> None:
        self._show_load_failure(f"Xảy ra lỗi: {error}. \nVui lòng thử lại sau.", silent)

    def _show_load_failure(self, message: str, silent: bool) -> None:
        """Không nạp được danh sách: báo ở dòng trạng thái, và bằng hộp thoại nếu người dùng tự bấm nạp."""
        self.summary_label.configure(text="Không nạp được danh sách tài khoản. Bấm \"Làm mới\" để thử lại.",
                                     text_color=("#b91c1c", "#f87171"))
        # Lượt nạp lại sau một thao tác (kích hoạt, đổi quyền...) mà thất bại: các nút thao tác vẫn đang bị
        # khóa từ lúc bấm. Mở lại theo dòng đang chọn, nếu không chúng kẹt tới khi người dùng chọn dòng khác.
        self._refresh_action_buttons()
        if not silent:
            self.show_error("Lỗi truy vấn", message)

    def process_data_all_user(self, result, silent: bool = False):
        """
        Hiển thị dữ liệu người dùng lên treeview (chạy trên luồng giao diện)
        """
        if not isinstance(result, dict) or result.get("success") is not True:
            message = result.get("message") if isinstance(result, dict) else None
            self._show_load_failure(message or "Không thể truy vấn dữ liệu người dùng từ CSDL.", silent)
            return

        self._all_accounts = build_accounts(result)
        self._loaded_at = datetime.now()
        self._loaded_once = True
        for key, value in summarize(self._all_accounts).items():
            self.tiles[key].set_value(value)
        self._apply_filters()

    # ------------------------------------------------------------------
    # Tìm kiếm, lọc, sắp xếp
    # ------------------------------------------------------------------
    def set_filters(self, status: str, role: str) -> None:
        """Đặt hai ô lọc (dùng khi bấm một ô số liệu) rồi lọc lại bảng."""
        self.status_filter.set(status)
        self.role_filter.set(role)
        self._apply_filters()

    def _clear_search(self) -> None:
        self.search_entry.delete(0, "end")
        self._apply_filters()

    def _matches(self, account: SelectedAccount, keyword: str, status: str, role: str) -> bool:
        """Tài khoản có khớp từ khóa và hai ô lọc hiện tại không."""
        if status not in (ALL_STATUSES, account.status_text):
            return False
        if role not in (ALL_ROLES, account.role):
            return False
        if not keyword:
            return True
        # Mọi từ trong ô tìm kiếm đều phải xuất hiện trong tên hoặc email (không cần đúng thứ tự)
        haystack = fold_text(f"{account.username} {account.email} {account.full_name or ''}")
        return all(part in haystack for part in keyword.split())

    def _sort_value(self, account: SelectedAccount):
        """Giá trị đem ra so sánh ở cột đang sắp xếp; None nếu ô đó trống."""
        column = self._sort_column
        if column in ("Ngày kích hoạt", "Đăng nhập gần nhất"):
            moment = account.activated_at if column == "Ngày kích hoạt" else account.last_login_at
            return to_local(moment) if isinstance(moment, datetime) else None
        text = {
            "Người dùng": account.username, "Tài khoản": account.email,
            "Trạng thái": account.status_text, "Quyền hạn": account.role,
        }.get(column)
        return fold_text(text) if text not in (None, "") else None

    def sort_by(self, column: str) -> None:
        """Bấm tiêu đề cột: sắp xếp tăng dần; bấm lần nữa: giảm dần; lần thứ ba: về thứ tự ban đầu."""
        if self._sort_column != column:
            self._sort_column, self._sort_descending = column, False
        elif not self._sort_descending:
            self._sort_descending = True
        else:
            self._sort_column, self._sort_descending = None, False
        for name in ACCOUNT_TABLE_COLUMN_LIST:
            arrow = ""
            if name == self._sort_column:
                arrow = " ▼" if self._sort_descending else " ▲"
            self.treeview_account.heading(name, text=name + arrow)
        self._apply_filters()

    def visible_accounts(self) -> List[SelectedAccount]:
        """Các tài khoản khớp ô tìm kiếm + bộ lọc, theo thứ tự sắp xếp đang chọn."""
        keyword = fold_text(self.search_entry.get().strip())
        status, role = self.status_filter.get(), self.role_filter.get()
        accounts = [account for account in self._all_accounts if self._matches(account, keyword, status, role)]
        if self._sort_column is not None:
            filled = [account for account in accounts if self._sort_value(account) is not None]
            empty = [account for account in accounts if self._sort_value(account) is None]
            filled.sort(key=self._sort_value, reverse=self._sort_descending)
            accounts = filled + empty       # Dòng thiếu giá trị luôn nằm cuối, dù tăng hay giảm dần
        return accounts

    def _apply_filters(self) -> None:
        """Vẽ lại bảng theo ô tìm kiếm, bộ lọc và cột sắp xếp; giữ nguyên dòng đang chọn nếu còn hiển thị."""
        self.cancel_debounce("filter")
        accounts = self.visible_accounts()
        # Mã của tài khoản đang chọn: vẽ lại bảng xong thì chọn lại đúng dòng đó
        keep_user_id = self._selected.user_id if self._selected is not None else None

        treeview = self.treeview_account
        self._accounts.clear()
        children = treeview.get_children()
        if children:
            treeview.delete(*children)

        reselect_item = None
        for account in accounts:
            last_login = format_moment(account.last_login_at)
            if not last_login and account.has_details:
                last_login = "Chưa đăng nhập"
            # Thứ tự giá trị trùng với ACCOUNT_TABLE_COLUMN_LIST trong utils/constants.py
            values = (account.user_id, account.username, account.email, account.status_text,
                      format_moment(account.activated_at), account.role, account.auth_version, last_login)
            # Tài khoản chưa đăng nhập được (chờ kích hoạt / đã khóa) tô đỏ để admin chú ý
            item_id = treeview.insert("", "end", values=["" if value is None else value for value in values],
                                      tags=('' if account.active else 'missing',))
            self._accounts[item_id] = account
            if keep_user_id is not None and account.user_id == keep_user_id:
                reselect_item = item_id

        if reselect_item is not None:
            treeview.selection_set(reselect_item)
            treeview.see(reselect_item)
        # Cập nhật ngay trạng thái nút/khung chi tiết (sự kiện <<TreeviewSelect>> tới chậm hơn một nhịp)
        self.on_treeview_select()
        self._update_summary(len(accounts))

    def _update_summary(self, shown: int) -> None:
        """Dòng trạng thái phía trên bảng: đang hiển thị bao nhiêu tài khoản, nạp lúc nào."""
        total = len(self._all_accounts)
        if not self._loaded_once:
            text = "Chưa nạp danh sách tài khoản."
        elif total == 0:
            text = "Chưa có tài khoản nào."
        elif shown == 0:
            text = f"Không có tài khoản nào khớp bộ lọc (tổng {total})."
        else:
            text = f"Hiển thị {shown}/{total} tài khoản"
        if self._loaded_once and self._loaded_at is not None:
            text += f"  •  cập nhật lúc {self._loaded_at:%H:%M:%S}"
        self.summary_label.configure(text=text, text_color=SECONDARY_TEXT)

    # ------------------------------------------------------------------
    # Xuất danh sách ra tệp CSV
    # ------------------------------------------------------------------
    def export_accounts(self, path: Optional[str] = None) -> Optional[str]:
        """
        Ghi các tài khoản ĐANG HIỂN THỊ (sau khi lọc) ra tệp CSV. Không truyền `path` thì hỏi nơi lưu.
        Trả về đường dẫn đã ghi, hoặc None nếu người dùng hủy / không có gì để xuất / ghi lỗi.
        """
        accounts = self.visible_accounts()
        if not accounts:
            self.show_warning("Xuất CSV", "Không có tài khoản nào để xuất. Hãy nạp danh sách hoặc bỏ bớt bộ lọc.")
            return None
        if path is None:
            path = filedialog.asksaveasfilename(
                parent=self._dialog_parent(), title="Lưu danh sách tài khoản", defaultextension=".csv",
                initialfile=f"tai_khoan_{datetime.now():%Y%m%d_%H%M}.csv",
                filetypes=[("Tệp CSV (mở bằng Excel)", "*.csv"), ("Mọi tệp", "*.*")])
            if not path:
                return None
        header = ["Mã tài khoản", "Người dùng", "Tài khoản", "Trạng thái", "Quyền hạn",
                  "Ngày kích hoạt", "Đăng nhập gần nhất", "Ngày tạo"]
        try:
            # utf-8-sig: có dấu BOM để Excel nhận đúng tiếng Việt khi mở thẳng tệp
            with open(path, "w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream)
                writer.writerow(header)
                for account in accounts:
                    writer.writerow([csv_safe(value) for value in (
                        account.user_id, account.username, account.email, account.status_text, account.role,
                        format_moment(account.activated_at), format_moment(account.last_login_at),
                        format_moment(account.created_at))])
        except OSError as exc:
            logger.error("Không ghi được tệp CSV %s: %s", path, exc)
            self.show_error("Xuất CSV", f"Không ghi được tệp:\n{path}\n\n{exc}")
            return None
        logger.info("Đã xuất %d tài khoản ra tệp CSV", len(accounts))
        self.show_info("Xuất CSV", f"Đã xuất {len(accounts)} tài khoản ra:\n{path}")
        return path

    # ------------------------------------------------------------------
    # Tạo tài khoản
    # ------------------------------------------------------------------
    def open_create_account_dialog(self) -> None:
        """Mở hộp thoại "Tạo tài khoản" (mỗi lúc chỉ một hộp thoại)."""
        dialog = self._create_dialog
        if dialog is not None:
            try:
                if dialog.winfo_exists():
                    dialog.lift()
                    dialog.focus_force()
                    return
            except TclError:
                pass
        self._create_dialog = CreateAccountDialog(self, on_submit=self.create_account)

    def _create_account_work(self, values: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Chạy trong LUỒNG NỀN: tạo tài khoản (luôn là quyền User), rồi kích hoạt và cấp quyền nếu được yêu cầu.
        Trả (thành công?, ghi chú). Tài khoản đã tạo mà bước sau lỗi vẫn là thành công, kèm ghi chú việc còn dở.
        """
        email = values["email"]
        created = self.db.create_new_user(username=values["username"], email=email,
                                          password=values["password"])
        if not created.get("success"):
            return False, str(created.get("message") or "Không tạo được tài khoản.")
        notes = []
        if values["activate"]:
            activated = self.db.activate_user(email=email, activate=True)
            if not activated.get("success"):
                notes.append(f"chưa kích hoạt được ({activated.get('message') or 'lỗi không rõ'})")
        if values["role"] != PERMISSION["USER"]:
            changed = self.db.change_role_user(privilege=values["role"], email=email)
            if not changed.get("success"):
                notes.append(f"chưa cấp được quyền {values['role']} ({changed.get('message') or 'lỗi không rõ'})")
        return True, "; ".join(notes)

    def create_account(self, values: Dict[str, Any]) -> None:
        """Hộp thoại gửi biểu mẫu hợp lệ: tạo tài khoản ở luồng nền rồi nạp lại danh sách."""
        dialog = self._create_dialog
        if dialog is not None:
            dialog.set_busy(True)

        def report_failure(message: str) -> None:
            # Hộp thoại còn mở: báo ngay trong hộp thoại để người dùng sửa và bấm lại.
            # Người dùng đã đóng hộp thoại trong lúc chờ: báo bằng hộp thoại lỗi thông thường.
            if dialog is not None and dialog.is_open:
                dialog.set_busy(False)
                dialog.set_status(message)
            else:
                self.show_error("Tạo tài khoản", message)

        def on_success(outcome: Tuple[bool, str]) -> None:
            created, note = outcome
            if not created:
                report_failure(note)
                return
            logger.info("Quản trị viên đã tạo tài khoản mới với quyền %s", values["role"])
            # Đóng đúng hộp thoại ĐÃ GỬI yêu cầu này. Người dùng có thể đã đóng nó rồi mở một hộp thoại mới
            # trong lúc chờ: không được đóng nhầm hộp thoại mới đang nhập dở.
            self._close_create_dialog(dialog)
            message = f"Đã tạo tài khoản {values['email']}."
            if note:
                self.show_warning("Tạo tài khoản", f"{message}\nLưu ý: {note}.")
            else:
                self.show_info("Tạo tài khoản", message)
            self.get_info_all_user()

        def on_error(error: BaseException) -> None:
            # ValueError từ tầng CSDL là lỗi nhập liệu (email sai dạng, tên quá dài...)
            report_failure(str(error) or "Không tạo được tài khoản.")

        self.run_async(self._create_account_work, values, on_success=on_success, on_error=on_error,
                       name="CreateAccount")

    def _close_create_dialog(self, dialog: Optional[CreateAccountDialog] = None) -> None:
        """Đóng hộp thoại tạo tài khoản: `dialog` nếu được chỉ rõ, không thì hộp thoại đang mở."""
        if dialog is None or dialog is self._create_dialog:
            dialog, self._create_dialog = self._create_dialog, None
        if dialog is not None:
            try:
                dialog.close()
            except TclError:
                pass

    # ------------------------------------------------------------------
    # Thao tác với tài khoản đang chọn
    # ------------------------------------------------------------------
    def _run_account_action(self, work: Callable[[], Any], *, success_message: str,
                            error_prefix: str, on_completed: Optional[Callable[[], None]] = None):
        """
        Chạy một thao tác CSDL với tài khoản trong luồng nền rồi báo kết quả.
        `work` trả về dict kết quả chuẩn của MyDatabase ({"success": ..., "message": ...}).
        Thành công thì nạp lại danh sách; dòng đang chọn được giữ nguyên (xem _apply_filters).
        """
        self._set_action_buttons("disabled")

        def on_success(result):
            if isinstance(result, dict) and result.get("success"):
                if on_completed is not None:
                    on_completed()
                self.show_info("Thành công", success_message)
                # Cập nhật lại dữ liệu trên Treeview
                self.get_info_all_user()
                return
            message = result.get("message") if isinstance(result, dict) else None
            self.show_error("Lỗi kết nối", f"{message or 'Không thể xử lý yêu cầu'}.\nVui lòng thử lại sau.")
            self._refresh_action_buttons()

        def on_error(error):
            self.show_error("Lỗi kết nối", f"{error_prefix}: {error}.\nVui lòng thử lại sau.")
            self._refresh_action_buttons()

        self.run_async(work, on_success=on_success, on_error=on_error, loading=True)

    def _block_self_action(self, account: SelectedAccount, action: str) -> bool:
        """
        Không cho quản trị viên tự khóa / xóa / hạ quyền / thu hồi phiên của CHÍNH tài khoản đang đăng nhập:
        làm vậy có thể khiến hệ thống không còn ai quản trị được. Trả True nếu đã chặn (và đã báo người dùng).
        """
        if not self._is_current_user(account):
            return False
        self.show_warning("Không thực hiện được",
                          f"Bạn đang đăng nhập bằng chính tài khoản này nên không thể tự {action}.\n"
                          "Hãy nhờ một quản trị viên khác thực hiện.")
        return True

    def _relogin_note(self, account: SelectedAccount) -> str:
        """
        Câu thêm vào hộp xác nhận khi thao tác (đổi mật khẩu, đặt lại quyền) nhắm vào CHÍNH tài khoản đang đăng
        nhập: thao tác làm phiên hiện tại hết hiệu lực, phần mềm sẽ đưa người dùng về màn hình đăng nhập.
        """
        if not self._is_current_user(account):
            return ""
        return ("\n\nĐây là tài khoản bạn đang dùng: làm xong, phần mềm sẽ quay về màn hình đăng nhập "
                "và bạn phải đăng nhập lại.")

    def activate_account_user(self, activate=True):
        """
        Nút bấm kích hoạt (activate=True) hoặc khóa (activate=False) tài khoản người dùng
        """
        account = self._require_selection()
        if account is None:
            return
        if not activate and self._block_self_action(account, "khóa tài khoản"):
            return
        action = "kích hoạt" if activate else "khóa"
        # Hiển popup xác nhận lại yêu cầu với người dùng
        if not self.ask_ok_cancel("Kích hoạt/ khóa tài khoản",
                                  f"Bạn có chắc chắn muốn {action} tài khoản người dùng: {account.username}"):
            return

        logger.info("Sử dụng chức năng %s tài khoản với người dùng: %s", action, account.username)

        def work():
            result = self.db.activate_user(email=account.email, activate=activate, user_id=account.user_id)
            if activate and isinstance(result, dict) and result.get("success"):
                # Tài khoản đã được kích hoạt: thông báo "chờ kích hoạt" của các quản trị viên khác coi như xong
                app_notices.resolve_new_account(self.db, account.user_id)
            return result

        self._run_account_action(
            work,
            success_message=f"Tài khoản {account.username} đã được {action} thành công",
            error_prefix=f"Không thể {action} tài khoản người dùng",
        )

    def delete_account_user(self):
        """
        Nút bấm xóa tài khoản người dùng
        """
        account = self._require_selection()
        if account is None:
            return
        if self._block_self_action(account, "xóa tài khoản"):
            return
        if not self.ask_ok_cancel("Xóa tài khoản người dùng",
                                  f"Bạn có chắc chắn muốn xóa tài khoản người dùng: {account.username}\n"
                                  "Thao tác này không hoàn tác được."):
            return

        logger.info("Sử dụng chức năng xóa tài khoản với người dùng: %s", account.username)
        self._run_account_action(
            lambda: self.db.delete_account(email=account.email, user_id=account.user_id),
            success_message=f"Tài khoản {account.username} đã được xóa khỏi CSDL.",
            error_prefix="Không thể xóa tài khoản người dùng",
        )

    def change_role_user(self):
        """
        Nút bấm thay đổi quyền hạn người dùng
        """
        account = self._require_selection()
        if account is None:
            return
        privilege = self.optionmenu_privilege_user.get()
        if privilege not in LIST_PERMISSION:
            self.show_error("Thay đổi quyền hạn", f"Quyền \"{privilege}\" không hợp lệ.")
            return
        if privilege != PERMISSION["ADMIN"] and self._block_self_action(account, "hạ quyền của mình"):
            return
        if not self.ask_ok_cancel(
                "Thay đổi quyền hạn",
                f"Bạn có chắc chắn muốn thay đổi quyền hạn người dùng: {account.username} thành {privilege}"
                + self._relogin_note(account)):
            return

        logger.info("Sử dụng chức năng thay đổi quyền hạn người dùng: %s", account.username)
        self._run_account_action(
            lambda: self.db.change_role_user(privilege=privilege, email=account.email, user_id=account.user_id),
            success_message=f"Đã thay đổi quyền hạn {account.username}.",
            error_prefix="Không thể thay đổi quyền hạn người dùng",
        )

    def revoke_sessions_user(self):
        """
        Nút "Đăng xuất mọi thiết bị": thu hồi mọi phiên đăng nhập của tài khoản đang chọn
        (dùng khi người dùng mất máy, nghỉ việc, hoặc nghi lộ tài khoản). Tài khoản vẫn đăng nhập lại được.
        """
        account = self._require_selection()
        if account is None:
            return
        if not account.email:
            self.show_error("Lỗi dữ liệu", "Không thể xác định email của người dùng. Vui lòng thử lại sau.")
            return
        if self._block_self_action(account, "thu hồi phiên của mình (hãy dùng nút Đăng xuất)"):
            return
        if not self.ask_ok_cancel(
                "Đăng xuất mọi thiết bị",
                f"Thu hồi mọi phiên đăng nhập của {account.username}?\n\n"
                f"Phần mềm đang mở bằng tài khoản này ở mọi máy sẽ quay về màn hình đăng nhập trong khoảng "
                f"{SESSION_CHECK_SECONDS} giây; máy đang ghi nhớ đăng nhập sẽ phải đăng nhập lại."):
            return

        logger.info("Sử dụng chức năng thu hồi mọi phiên đăng nhập của người dùng: %s", account.username)
        self._run_account_action(
            lambda: self.db.revoke_all_sessions_by_email(account.email),
            success_message=f"Đã thu hồi mọi phiên đăng nhập của {account.username}.",
            error_prefix="Không thể thu hồi phiên đăng nhập",
        )

    def change_password_user(self):
        """
        Nút bấm thay đổi mật khẩu người dùng
        """
        account = self._require_selection()
        if account is None:
            return
        if not self.ask_ok_cancel("Thay đổi mật khẩu",
                                  f"Bạn có chắc chắn muốn thay đổi mật khẩu người dùng: {account.username}"
                                  + self._relogin_note(account)):
            return

        new_password = self.input_change_password.get()
        new_password_again = self.input_change_password_again.get()

        # Kiểm tra xem người dùng đã nhập mật khẩu mới hay chưa
        if not new_password or not new_password_again:
            self.show_error("Lỗi nhập liệu", "Vui lòng nhập mật khẩu mới và xác nhận mật khẩu.")
            return
        # Kiểm tra xem mật khẩu mới và xác nhận mật khẩu có khớp nhau không
        if new_password != new_password_again:
            self.show_error("Lỗi nhập liệu", "Mật khẩu không khớp. Vui lòng nhập lại.")
            return
        if not account.email:
            self.show_error("Lỗi dữ liệu", "Không thể xác định email của người dùng. Vui lòng thử lại sau.")
            return
        try:
            auth_version = int(account.auth_version)
        except (TypeError, ValueError):
            self.show_error("Lỗi dữ liệu", "Không thể xác định phiên bản xác thực của người dùng. Vui lòng thử lại sau.")
            return

        def clear_password_inputs():
            self.input_change_password.delete(0, "end")
            self.input_change_password_again.delete(0, "end")

        logger.info("Sử dụng chức năng thay đổi mật khẩu người dùng: %s", account.username)
        self._run_account_action(
            lambda: self.db.update_password_user(email=account.email, password=new_password,
                                                 user_id=account.user_id,
                                                 expected_auth_version=auth_version),
            success_message=f"Đã thay đổi mật khẩu cho tài khoản {account.username}.",
            error_prefix="Không thể thay đổi mật khẩu tài khoản người dùng",
            on_completed=clear_password_inputs,
        )

    # ------------------------------------------------------------------
    # Liên kết tài khoản Google
    # ------------------------------------------------------------------
    def _get_google_service(self) -> GoogleAuthService:
        if self._google_service is None:
            self._google_service = GoogleAuthService(
                client_secret_file=resource_path(GOOGLE_CLIENT_SECRET_FILE),
                scopes=GOOGLE_OAUTH_SCOPES)
        return self._google_service

    def start_link_account(self):
        """
        Bắt đầu quá trình liên kết tài khoản Google với tài khoản nội bộ đang chọn.
        """
        if self._link_operation is not None:
            return
        account = self._selected
        if account is None or not account.email:
            self.show_warning("Liên kết Google", "Hãy chọn tài khoản nội bộ trước.")
            return

        # Tạo một ID duy nhất cho thao tác hiện tại; khóa nút liên kết trong lúc chờ Google.
        operation = uuid.uuid4().hex
        self._link_operation = operation
        self.link_google_button.configure(state="disabled")

        # Hai callback dưới chạy trong luồng OAuth -> chỉ chuyển kết quả về luồng giao diện.
        def on_success(info):
            self.ui(self._on_google_identity, operation, account, info)

        def on_error(error):
            logger.error("Xảy ra lỗi trong lúc liên kết Google: %s", error)
            self.ui(self._on_google_error, operation, str(error))

        try:
            started = self._get_google_service().start_login(
                on_success=on_success, on_error=on_error, timeout_seconds=120, port=0)
        except Exception as error:  # pylint: disable=broad-except
            logger.error("Xảy ra lỗi trong lúc bắt đầu liên kết Google: %s", error)
            self._finish_link(operation)
            self.show_error("Liên kết Google", "Không khởi động được xác thực Google.")
            return

        if started is False:
            self._finish_link(operation)
            self.show_warning("Liên kết Google",
                              "Lần xác thực Google trước chưa kết thúc. Vui lòng thử lại sau ít phút.")

    def _finish_link(self, operation: str) -> None:
        """Kết thúc thao tác liên kết (nếu vẫn là thao tác hiện tại) và mở lại nút bấm."""
        if self._link_operation == operation:
            self._link_operation = None
            self._refresh_action_buttons()

    def _on_google_error(self, operation: str, message: str) -> None:
        if self._link_operation != operation:
            return
        self._finish_link(operation)
        self.show_error("Liên kết Google", f"Xảy ra lỗi trong lúc liên kết Google: {message}")

    def _on_google_identity(self, operation: str, account: SelectedAccount, info) -> None:
        """
        Google đã xác thực xong: hiển thị hai tài khoản để người dùng kiểm tra trước khi lưu.
        """
        if self._link_operation != operation:
            return
        google_id = info.get("sub") if isinstance(info, dict) else None
        if not isinstance(google_id, str) or not google_id:
            self._finish_link(operation)
            self.show_error("Liên kết Google", "Không nhận được định danh tài khoản Google.")
            return

        google_email = info.get("email")
        google_label = (google_email if isinstance(google_email, str) and google_email
                        else f"Google ID: {google_id}")

        accepted = self.ask_yes_no(
            "Xác nhận liên kết Google",
            f"Tài khoản nội bộ:\n{account.email}\n\n"
            f"Tài khoản Google:\n{google_label}\n\n"
            "Bạn có muốn liên kết hai tài khoản này không?",
        )

        # Hộp thoại chạy vòng lặp sự kiện lồng nhau -> phải kiểm tra lại sau khi nó đóng.
        if self._link_operation != operation or not self.is_alive:
            return
        if not accepted:
            self._finish_link(operation)
            return

        self.run_async(
            lambda: self.db.link_google_account(user_email=account.email, google_id=google_id,
                                                google_email=google_email),
            on_success=lambda result: self._show_database_result(result, account),
            on_error=lambda _error: self._show_database_result(None),
            on_done=lambda: self._finish_link(operation),
            loading=True,
            name="LinkGoogle",
        )

    def _show_database_result(self, result, account: Optional[SelectedAccount] = None):
        """
        Hiển thị kết quả từ cơ sở dữ liệu sau khi cố gắng liên kết tài khoản Google với `account`.
        """
        if not isinstance(result, dict) or result.get("success") is not True:
            self.show_error(
                "Liên kết Google",
                "Chưa xác nhận được kết quả lưu liên kết. Hãy kiểm tra kết nối và thử lại với cùng tài khoản Google.")
            return

        # Cột đầu tiên của dòng đầu tiên là mã kết quả do procedure trả về
        rows = result.get("data") or []
        code = rows[0][0] if rows and rows[0] else None

        if code == "LINKED":
            # Procedure tăng AuthVersion của tài khoản khi liên kết: mọi phiên đăng nhập đã cấp trước đó hết hiệu
            # lực, phần mềm đang mở bằng tài khoản đó tự quay về màn hình đăng nhập (services/session_watcher.py).
            # Phải nói trước điều này, nếu không người dùng bị đưa ra mà không biết vì sao.
            if account is not None and self._is_current_user(account):
                note = ("Vì lý do an toàn, phiên đăng nhập hiện tại của bạn không còn hiệu lực: phần mềm sẽ tự "
                        "quay về màn hình đăng nhập sau ít giây. Hãy đăng nhập lại để dùng tiếp.")
            else:
                note = ("Vì lý do an toàn, mọi phiên đăng nhập của tài khoản này không còn hiệu lực: "
                        "người dùng đó sẽ phải đăng nhập lại.")
            self.show_info("Liên kết Google", f"Liên kết tài khoản Google thành công.\n\n{note}")
        elif code == "ALREADY_LINKED":
            self.show_info("Liên kết Google", "Tài khoản Google này đã được liên kết với bạn.")
        else:
            self.show_warning(
                "Liên kết Google",
                _LINK_RESULT_MESSAGES.get(
                    code, "Không thể liên kết tài khoản. Server trả về trạng thái chưa được hỗ trợ."))

    # ------------------------------------------------------------------
    # Dọn dẹp
    # ------------------------------------------------------------------
    def cleanup(self):
        """Bỏ qua kết quả liên kết Google còn đang chờ, đóng hộp thoại tạo tài khoản rồi dọn dẹp như mọi trang khác."""
        self._link_operation = None
        self._close_create_dialog()
        super().cleanup()


if __name__ == "__main__":
    root = customtkinter.CTk()
    root.title("Test chức năng")
    root.geometry("1200x700")

    # Thông số kết nối lấy từ cấu hình của máy (.env hoặc hộp thoại cấu hình), không viết trong mã nguồn
    from services.db_config import DatabaseSettings  # pylint: disable=import-outside-toplevel
    app_frame = HomePage(root, MyDatabase.from_settings(DatabaseSettings.load()))
    app_frame.pack(fill="both", expand=True)
    app_frame.on_show()

    root.mainloop()
