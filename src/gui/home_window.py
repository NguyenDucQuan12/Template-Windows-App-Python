"""
Giao diện chính của chương trình: quản lý tài khoản đăng nhập phần mềm (dành cho Admin).
"""
import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Callable, Dict, Optional, Sequence

import customtkinter

# Mở comment 3 dòng bên dưới mỗi khi test (Chạy trực tiếp hàm if __main__)
# import os,sys
# PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# sys.path.append(PROJECT_DIR)

from auth.google_auth import GoogleAuthService
from gui.base_page import BasePage
from gui.theme import MISSING_VALUE_FOREGROUND
from gui.widgets import create_table
from services.database_service import MyDatabase
from utils.constants import (
    ACCOUNT_DISPLAY_TABLE_COLUMN_LIST,
    ACCOUNT_TABLE_COLUMN_LIST,
    COLOR,
    GOOGLE_CLIENT_SECRET_FILE,
    GOOGLE_OAUTH_SCOPES,
    LIST_PERMISSION,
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


@dataclass(frozen=True)
class SelectedAccount:
    """
    Tài khoản đang được chọn trong bảng.
    Được "chụp" lại tại thời điểm bấm nút nên luồng nền không phải đọc trạng thái giao diện.
    """
    user_id: str
    username: str
    email: str
    is_active: Any
    activated_at: Any
    role: str
    auth_version: Any


def _display_value(column_index: int, value: Any) -> str:
    """Chuyển giá trị từ CSDL thành chuỗi hiển thị trong bảng."""
    if value is None:
        return ""
    if column_index == 3:   # Cột "Trạng thái" (IsActivate)
        return "Đã kích hoạt" if value in (True, 1) else "Chưa kích hoạt"
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    return str(value)


class HomePage(BasePage):
    """
    Tạo giao diện cho trang chủ của phần mềm
    """
    def __init__(self, parent, database_service: MyDatabase, app_context=None):

        # Truyền vào đối tượng của phần mềm chính
        super().__init__(parent, database_service, app_context=app_context)

        # set grid layout 1x2
        self.grid_columnconfigure(0, weight=1)

        # Tài khoản đang chọn và dữ liệu gốc của từng dòng trong bảng (khóa là mã dòng của Treeview)
        self._selected: Optional[SelectedAccount] = None
        self._accounts: Dict[str, SelectedAccount] = {}

        # Dịch vụ đăng nhập Google chỉ được tạo khi người dùng bấm "Liên kết Google"
        self._google_service: Optional[GoogleAuthService] = None
        # Mã của thao tác liên kết Google đang chạy (None = không có). Kết quả của thao tác cũ bị bỏ qua.
        self._link_operation: Optional[str] = None

        self.treeview_account = self.create_treeview_account_login_frame(
            row=0, column=0, rowspan=2, title="Thông tin tài khoản")
        self.create_setting_account_login_frame(row=0, column=1, rowspan=2, title="Cài đặt tài khoản")
        self._refresh_action_buttons()

    # ------------------------------------------------------------------
    # Dựng giao diện
    # ------------------------------------------------------------------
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
            frame_configure, bg_color="transparent", anchor="center", text=title,
            font=customtkinter.CTkFont(size=20, weight="bold"))
        label_treeview.grid(row=0, column=0, columnspan=2, sticky="n")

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
        columns = [(name, name, 50, "center") for name in ACCOUNT_TABLE_COLUMN_LIST]
        # Chỉ cho chọn một tài khoản mỗi lần; số hàng muốn hiển thị = number_value
        treeview, scrollbar = create_table(parent, columns, selectmode="browse", height=number_value)
        # Cột ID là cột ẩn: vẫn có trong dữ liệu nhưng không hiển thị
        treeview.configure(displaycolumns=ACCOUNT_DISPLAY_TABLE_COLUMN_LIST)

        # Đặt Treeview xuống hàng (row=1) để không đè tiêu đề
        treeview.grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
        scrollbar.grid(row=1, column=1, sticky="ns", pady=10)

        # Màu đỏ cho dòng có giá trị còn thiếu
        treeview.tag_configure('missing', foreground=MISSING_VALUE_FOREGROUND)
        return treeview

    def create_setting_account_login_frame(self, row, column, rowspan, title):
        """
        Quản lý các tài khoản đăng nhập phần mềm
        """
        frame_configure = customtkinter.CTkFrame(self)
        frame_configure.grid(row=row, column=column, rowspan=rowspan, padx=5, pady=6, sticky="nsew")
        frame_configure.grid_columnconfigure(1, weight=1)

        title_label = customtkinter.CTkLabel(master=frame_configure, text=title, anchor="center",
                                             bg_color="transparent")
        title_label.grid(row=0, column=0, padx=5, columnspan=2)

        self.refresh_button = customtkinter.CTkButton(
            frame_configure, text="Danh sách tài khoản", anchor="center",
            command=self.get_info_all_user)
        self.refresh_button.grid(row=1, column=0, padx=5, pady=10)

        self.link_google_button = customtkinter.CTkButton(
            frame_configure, text="Liên kết Google", anchor="center", state="disabled",
            command=self.start_link_account)
        self.link_google_button.grid(row=1, column=1, padx=5, pady=10)

        self.activate_account_button = customtkinter.CTkButton(
            frame_configure, text="Kích hoạt tài khoản", anchor="center", state="disabled",
            command=self.activate_account_user)
        self.activate_account_button.grid(row=2, column=0, padx=5, pady=10)

        self.disable_account_button = customtkinter.CTkButton(
            frame_configure, text="Khóa tài khoản", anchor="center", state="disabled",
            command=lambda: self.activate_account_user(activate=False))
        self.disable_account_button.grid(row=2, column=1, padx=5, pady=10)

        self.delete_account_button = customtkinter.CTkButton(
            frame_configure, text="Xóa tài khoản", anchor="center", state="disabled",
            fg_color=COLOR["DANGER_BUTTON_COLOR"], command=self.delete_account_user)
        self.delete_account_button.grid(row=3, column=0, columnspan=2, padx=5, pady=10)

        self.change_role_account_button = customtkinter.CTkButton(
            frame_configure, text="Thay đổi quyền", anchor="center", state="disabled",
            fg_color="#b9770e", text_color="black", command=self.change_role_user)
        self.change_role_account_button.grid(row=4, column=0, padx=5, pady=10)

        # OptionMenu hiển thị danh sách quyền hạn người dùng
        self.optionmenu_privilege_user = customtkinter.StringVar(value=LIST_PERMISSION[-1])
        optionmenu = customtkinter.CTkOptionMenu(
            frame_configure, values=LIST_PERMISSION, anchor="center",
            variable=self.optionmenu_privilege_user)
        optionmenu.grid(row=4, column=1, padx=5, pady=10, sticky="w")

        # input để nhập đổi mật khẩu
        self.input_change_password = customtkinter.CTkEntry(
            frame_configure, placeholder_text="Nhập mật khẩu mới", show="*", width=150)
        self.input_change_password.grid(row=5, column=0, padx=5, pady=10, sticky="w")
        # input để nhập lại mật khẩu
        self.input_change_password_again = customtkinter.CTkEntry(
            frame_configure, placeholder_text="Nhập lại mật khẩu mới", show="*", width=150)
        self.input_change_password_again.grid(row=5, column=1, padx=5, pady=10, sticky="w")

        self.change_password_account_button = customtkinter.CTkButton(
            frame_configure, text="Đổi mật khẩu", anchor="center", state="disabled",
            fg_color=COLOR["WARNING_BUTTON_COLOR"], text_color="black",
            command=self.change_password_user)
        self.change_password_account_button.grid(row=6, column=0, columnspan=2, padx=5, pady=10)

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

    def clear_selected_account(self):
        """
        Xóa thông tin tài khoản đang chọn và khóa các nút thao tác.
        """
        self._selected = None
        self._refresh_action_buttons()

    def _require_selection(self) -> Optional[SelectedAccount]:
        """Trả về tài khoản đang chọn; nếu chưa chọn thì nhắc người dùng."""
        if self._selected is None:
            self.show_warning("Chưa chọn tài khoản", "Vui lòng chọn một tài khoản trước khi thao tác.")
        return self._selected

    # ------------------------------------------------------------------
    # Tải danh sách tài khoản
    # ------------------------------------------------------------------
    def get_info_all_user(self):
        """
        Nút bấm lấy thông tin tài khoản người dùng và hiển thị lên treeview
        """
        self.refresh_button.configure(state="disabled")
        # Truy vấn trong luồng nền, kết quả trả về luồng giao diện
        self.run_async(
            self.db.get_information_all_user,
            on_success=self.process_data_all_user,
            on_error=self._on_load_error,
            on_done=lambda: self.refresh_button.configure(state="normal"),
            loading=True,
            name="LoadAccounts",
        )

    def _on_load_error(self, error: BaseException) -> None:
        self.show_error("Lỗi truy vấn", f"Xảy ra lỗi: {error}. \nVui lòng thử lại sau.")

    def process_data_all_user(self, result):
        """
        Hiển thị dữ liệu người dùng lên treeview (chạy trên luồng giao diện)
        """
        if not isinstance(result, dict) or result.get("success") is not True:
            self.show_error("Lỗi truy vấn", "Không thể truy vấn dữ liệu người dùng từ CSDL.")
            return

        data = result.get("data") or []
        self.insert_data_to_treeview(self.treeview_account, data)
        if not data:
            # Nếu không có dữ liệu thì hiển thị thông báo
            self.show_warning("Không có dữ liệu", "Không tìm thấy dữ liệu về người dùng.")

    def insert_data_to_treeview(self, treeview, data: list, column_data: Optional[list] = None):
        """
        Hiển thị dữ liệu lên treeview tương ứng với dữ liệu thô thu được từ CSDL.
        Mỗi dòng dữ liệu: (UserId, UserName, Email, IsActivate, ActivatedAt, Privilege, AuthVersion)
        """
        del column_data  # Cột đã được cấu hình cố định khi tạo bảng; tham số giữ lại để tương thích

        # Bỏ thông tin lựa chọn cũ và xóa các hàng cũ trước khi cập nhật danh sách.
        self._accounts.clear()
        self.clear_selected_account()
        children = treeview.get_children()
        if children:
            treeview.delete(*children)

        expected = len(ACCOUNT_TABLE_COLUMN_LIST)
        for row in data:
            values = tuple(row)
            if len(values) < expected:
                logger.warning("Bỏ qua dòng tài khoản thiếu cột: nhận %d cột", len(values))
                continue
            # Dòng có giá trị None được tô đỏ để admin chú ý (ví dụ tài khoản chưa kích hoạt)
            row_tag = 'missing' if any(value is None for value in values[:expected]) else ''
            display = [_display_value(index, value) for index, value in enumerate(values[:expected])]
            item_id = treeview.insert("", "end", values=display, tags=(row_tag,))
            self._accounts[item_id] = SelectedAccount(
                user_id=values[0], username=values[1], email=values[2], is_active=values[3],
                activated_at=values[4], role=values[5], auth_version=values[6])

    # ------------------------------------------------------------------
    # Thao tác với tài khoản đang chọn
    # ------------------------------------------------------------------
    def _run_account_action(self, work: Callable[[], Any], *, success_message: str,
                            error_prefix: str, on_completed: Optional[Callable[[], None]] = None):
        """
        Chạy một thao tác CSDL với tài khoản trong luồng nền rồi báo kết quả.
        `work` trả về dict kết quả chuẩn của MyDatabase ({"success": ..., "message": ...}).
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

    def activate_account_user(self, activate=True):
        """
        Nút bấm kích hoạt (activate=True) hoặc khóa (activate=False) tài khoản người dùng
        """
        account = self._require_selection()
        if account is None:
            return
        action = "kích hoạt" if activate else "khóa"
        # Hiển popup xác nhận lại yêu cầu với người dùng
        if not self.ask_ok_cancel("Kích hoạt/ khóa tài khoản",
                                  f"Bạn có chắc chắn muốn {action} tài khoản người dùng: {account.username}"):
            return

        logger.info("Sử dụng chức năng %s tài khoản với người dùng: %s", action, account.username)
        self._run_account_action(
            lambda: self.db.activate_user(email=account.email, activate=activate, user_id=account.user_id),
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
        if not self.ask_ok_cancel("Xóa tài khoản người dùng",
                                  f"Bạn có chắc chắn muốn xóa tài khoản người dùng: {account.username}"):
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
        if not self.ask_ok_cancel(
                "Thay đổi quyền hạn",
                f"Bạn có chắc chắn muốn thay đổi quyền hạn người dùng: {account.username} thành {privilege}"):
            return

        logger.info("Sử dụng chức năng thay đổi quyền hạn người dùng: %s", account.username)
        self._run_account_action(
            lambda: self.db.change_role_user(privilege=privilege, email=account.email, user_id=account.user_id),
            success_message=f"Đã thay đổi quyền hạn {account.username}.",
            error_prefix="Không thể thay đổi quyền hạn người dùng",
        )

    def change_password_user(self):
        """
        Nút bấm thay đổi mật khẩu người dùng
        """
        account = self._require_selection()
        if account is None:
            return
        if not self.ask_ok_cancel("Thay đổi mật khẩu",
                                  f"Bạn có chắc chắn muốn thay đổi mật khẩu người dùng: {account.username}"):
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
            on_success=self._show_database_result,
            on_error=lambda _error: self._show_database_result(None),
            on_done=lambda: self._finish_link(operation),
            loading=True,
            name="LinkGoogle",
        )

    def _show_database_result(self, result):
        """
        Hiển thị kết quả từ cơ sở dữ liệu sau khi cố gắng liên kết tài khoản Google.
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
            self.show_info("Liên kết Google", "Liên kết tài khoản Google thành công.")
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
        """Bỏ qua kết quả liên kết Google còn đang chờ rồi dọn dẹp như mọi trang khác."""
        self._link_operation = None
        super().cleanup()


if __name__ == "__main__":
    root = customtkinter.CTk()
    root.title("Test chức năng")
    root.geometry("1000x600")

    # Thông số kết nối lấy từ cấu hình của máy (.env hoặc hộp thoại cấu hình), không viết trong mã nguồn
    from services.db_config import DatabaseSettings  # pylint: disable=import-outside-toplevel
    app_frame = HomePage(root, MyDatabase.from_settings(DatabaseSettings.load()))
    app_frame.pack(fill="both", expand=True)

    root.mainloop()
