"""
Hộp thoại "Cấu hình kết nối cơ sở dữ liệu".

Mục đích: tài khoản/mật khẩu kết nối CSDL KHÔNG nằm trong mã nguồn hay trong tệp exe. Mỗi máy nhập
một lần ở hộp thoại này; thông số được lưu vào %APPDATA%/<APP_FOLDER_DATA>/data/database.json với
mật khẩu mã hóa bằng Windows DPAPI (chỉ đúng tài khoản Windows trên đúng máy này giải mã được).

Hộp thoại tự mở khi:
- máy chưa có cấu hình (lần chạy đầu tiên) hoặc cấu hình hỏng/không giải mã được mật khẩu;
- người dùng bấm "⚙ Cấu hình kết nối CSDL" trên màn hình đăng nhập (đổi máy chủ, đổi mật khẩu).

An toàn:
- Mật khẩu đã lưu KHÔNG bao giờ được điền lại vào ô nhập (không ai xem được nó từ màn hình này).
- Để trống ô mật khẩu chỉ giữ lại mật khẩu cũ khi máy chủ và tên đăng nhập không đổi; đổi máy chủ
  hay tên đăng nhập thì phải nhập mật khẩu - tránh việc mật khẩu đã lưu bị gửi tới một máy chủ khác.
- Việc thử kết nối chạy trong luồng nền nên cửa sổ không bị đơ khi máy chủ không phản hồi.
"""
from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path
from tkinter import TclError, messagebox
from typing import Any, Callable, Dict, Optional

import customtkinter as ctk

from core.ui_dispatcher import get_dispatcher
from services.database_service import MyDatabase
from services.db_config import DatabaseConfigError, DatabaseSettings, environment_overrides
from services.sql_server_session import describe_sql_error
from utils.constants import IMAGE
from utils.resource import resource_path
from utils.utils import get_odbc_drivers_for_sql_server

logger = logging.getLogger(__name__)

LATEST_DRIVER_LABEL = "(Tự chọn bản mới nhất trên máy)"
STATUS_INFO_COLOR = ("#1f2937", "#d1d5db")
STATUS_OK_COLOR = ("#15803d", "#22c55e")
STATUS_ERROR_COLOR = ("#b91c1c", "#f87171")
STATUS_WARNING_COLOR = ("#b45309", "#f59e0b")


def test_database_settings(settings: DatabaseSettings) -> Dict[str, Any]:
    """Thử kết nối bằng `settings` (hàm CHẶN - chạy trong luồng nền). Ném lỗi nếu thất bại."""
    return MyDatabase.from_settings(settings).test_connection()


class DatabaseSetupDialog(ctk.CTkToplevel):
    """Nhập, kiểm tra và lưu thông số kết nối CSDL của ứng dụng trên máy này."""

    def __init__(self, master, *, settings: DatabaseSettings, message: str = "",
                 on_saved: Callable[[DatabaseSettings], None],
                 on_cancel: Callable[[], None],
                 config_path: Optional[Path] = None,
                 tester: Optional[Callable[[DatabaseSettings], Dict[str, Any]]] = None) -> None:
        """
        - settings   : thông số đang có (điền sẵn vào biểu mẫu, trừ mật khẩu).
        - message    : lý do mở hộp thoại (ví dụ "Máy này chưa được cấu hình...").
        - on_saved   : gọi với DatabaseSettings mới sau khi đã lưu thành công.
        - on_cancel  : gọi khi người dùng đóng hộp thoại mà không lưu.
        - config_path: nơi lưu (mặc định là tệp cấu hình của máy trong %APPDATA%).
        - tester     : hàm thử kết nối, thay được bằng hàm giả khi kiểm thử.
        """
        super().__init__(master)
        self._base = settings
        self._on_saved = on_saved
        self._on_cancel = on_cancel
        self._config_path = Path(config_path) if config_path else DatabaseSettings.local_config_path()
        self._tester = tester or test_database_settings
        self._closed = False
        self._busy = False
        self._has_saved_password = bool(settings.password)
        self.ui = get_dispatcher(self)

        self.title("Cấu hình kết nối cơ sở dữ liệu")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _event: self._cancel())
        self.bind("<Return>", lambda _event: self._save())

        self._build(message)
        self._toggle_auth()
        # Các hẹn giờ được ghi lại để hủy khi hộp thoại đóng sớm (nếu không, Tk báo "invalid command
        # name" khi tới giờ gọi hàm của một cửa sổ đã bị hủy).
        # CTkToplevel tự đặt icon mặc định sau 200 ms -> đặt icon của ứng dụng sau thời điểm đó.
        self._timers = [self.after(300, self._set_icon), self.after(80, self._bring_to_front)]

    # ------------------------------------------------------------------ dựng giao diện
    def _build(self, message: str) -> None:
        settings = self._base
        body = ctk.CTkFrame(self, corner_radius=0)
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(body, text="Kết nối cơ sở dữ liệu của ứng dụng",
                     font=ctk.CTkFont(size=18, weight="bold"))\
            .grid(row=0, column=0, columnspan=2, padx=20, pady=(18, 4), sticky="w")

        intro = message or "Nhập thông số kết nối tới SQL Server chứa dữ liệu của ứng dụng."
        ctk.CTkLabel(body, text=intro, wraplength=500, justify="left",
                     text_color=STATUS_WARNING_COLOR if message else STATUS_INFO_COLOR)\
            .grid(row=1, column=0, columnspan=2, padx=20, pady=(0, 10), sticky="w")

        # ODBC Driver
        ctk.CTkLabel(body, text="ODBC Driver:").grid(row=2, column=0, padx=(20, 10), pady=6, sticky="w")
        drivers = get_odbc_drivers_for_sql_server()
        self.cbo_driver = ctk.CTkComboBox(body, values=[LATEST_DRIVER_LABEL] + drivers, width=330,
                                          state="readonly")
        self.cbo_driver.set(settings.driver if settings.driver in drivers else LATEST_DRIVER_LABEL)
        self.cbo_driver.grid(row=2, column=1, padx=(0, 20), pady=6, sticky="w")

        # Máy chủ
        ctk.CTkLabel(body, text="Máy chủ / Instance:")\
            .grid(row=3, column=0, padx=(20, 10), pady=6, sticky="w")
        self.ent_server = ctk.CTkEntry(body, width=330,
                                       placeholder_text="MAYCHU\\SQLEXPRESS hoặc 10.0.0.5,1433")
        self.ent_server.grid(row=3, column=1, padx=(0, 20), pady=6, sticky="w")
        if settings.server:
            self.ent_server.insert(0, settings.server)

        # Cơ sở dữ liệu
        ctk.CTkLabel(body, text="Cơ sở dữ liệu:").grid(row=4, column=0, padx=(20, 10), pady=6, sticky="w")
        self.ent_database = ctk.CTkEntry(body, width=330, placeholder_text="Tên cơ sở dữ liệu")
        self.ent_database.grid(row=4, column=1, padx=(0, 20), pady=6, sticky="w")
        if settings.database:
            self.ent_database.insert(0, settings.database)

        # Chế độ đăng nhập
        ctk.CTkLabel(body, text="Đăng nhập bằng:").grid(row=5, column=0, padx=(20, 10), pady=6, sticky="w")
        self.auth_mode = ctk.StringVar(value=settings.auth_mode if settings.auth_mode in ("sql", "windows")
                                       else "sql")
        auth_frame = ctk.CTkFrame(body, fg_color="transparent")
        auth_frame.grid(row=5, column=1, padx=(0, 20), pady=6, sticky="w")
        ctk.CTkRadioButton(auth_frame, text="Tài khoản SQL Server", variable=self.auth_mode,
                           value="sql", command=self._toggle_auth).pack(side="left", padx=(0, 14))
        ctk.CTkRadioButton(auth_frame, text="Tài khoản Windows", variable=self.auth_mode,
                           value="windows", command=self._toggle_auth).pack(side="left")

        # Tên đăng nhập / mật khẩu
        ctk.CTkLabel(body, text="Tên đăng nhập:").grid(row=6, column=0, padx=(20, 10), pady=6, sticky="w")
        self.ent_user = ctk.CTkEntry(body, width=330, placeholder_text="Tài khoản SQL (quyền tối thiểu)")
        self.ent_user.grid(row=6, column=1, padx=(0, 20), pady=6, sticky="w")
        if settings.username:
            self.ent_user.insert(0, settings.username)

        ctk.CTkLabel(body, text="Mật khẩu:").grid(row=7, column=0, padx=(20, 10), pady=6, sticky="w")
        password_frame = ctk.CTkFrame(body, fg_color="transparent")
        password_frame.grid(row=7, column=1, padx=(0, 20), pady=6, sticky="w")
        # Mật khẩu đã lưu không được điền lại vào ô: không ai xem được nó từ màn hình này
        placeholder = ("Để trống = giữ mật khẩu đã lưu" if self._has_saved_password
                       else "Mật khẩu của tài khoản SQL")
        self.ent_password = ctk.CTkEntry(password_frame, width=240, show="*",
                                         placeholder_text=placeholder)
        self.ent_password.pack(side="left")
        self.show_password = ctk.BooleanVar(value=False)
        self.chk_show = ctk.CTkCheckBox(password_frame, text="Hiện", width=70,
                                        variable=self.show_password, command=self._toggle_show)
        self.chk_show.pack(side="left", padx=(12, 0))

        # Tùy chọn mã hóa đường truyền
        self.trust_certificate = ctk.BooleanVar(value=bool(settings.trust_server_certificate))
        self.chk_trust = ctk.CTkCheckBox(
            body, text="Tin cậy chứng chỉ của máy chủ (máy chủ nội bộ dùng chứng chỉ tự ký)",
            variable=self.trust_certificate)
        self.chk_trust.grid(row=8, column=0, columnspan=2, padx=20, pady=(8, 4), sticky="w")

        # Biến môi trường / .env đang ghi đè thông số nào thì báo cho người dùng biết
        overrides = environment_overrides()
        if overrides:
            ctk.CTkLabel(
                body, wraplength=500, justify="left", text_color=STATUS_WARNING_COLOR,
                text=("Lưu ý: biến môi trường/tệp .env đang ghi đè " + ", ".join(overrides) + ". "
                      "Ở lần mở chương trình sau, các biến đó vẫn được ưu tiên hơn thông số lưu tại "
                      "đây - hãy sửa hoặc xóa chúng nếu muốn dùng thông số mới."))\
                .grid(row=9, column=0, columnspan=2, padx=20, pady=(4, 0), sticky="w")

        # Trạng thái
        self.lbl_status = ctk.CTkLabel(body, text="", wraplength=500, justify="left", anchor="w")
        self.lbl_status.grid(row=10, column=0, columnspan=2, padx=20, pady=(8, 4), sticky="ew")

        # Nút bấm
        buttons = ctk.CTkFrame(body, fg_color="transparent")
        buttons.grid(row=11, column=0, columnspan=2, padx=20, pady=(6, 8), sticky="ew")
        buttons.grid_columnconfigure(0, weight=1)
        self.btn_test = ctk.CTkButton(buttons, text="Kiểm tra kết nối", width=150,
                                      fg_color="transparent", border_width=1,
                                      text_color=("gray10", "gray90"), command=self._test)
        self.btn_test.grid(row=0, column=0, sticky="w")
        self.btn_cancel = ctk.CTkButton(buttons, text="Hủy", width=90, fg_color="gray40",
                                        hover_color="gray30", command=self._cancel)
        self.btn_cancel.grid(row=0, column=1, padx=(0, 10))
        self.btn_save = ctk.CTkButton(buttons, text="Lưu và tiếp tục", width=150, command=self._save)
        self.btn_save.grid(row=0, column=2)

        ctk.CTkLabel(
            body, wraplength=500, justify="left", text_color="gray55", font=ctk.CTkFont(size=11),
            text=(f"Lưu tại: {self._config_path}\n"
                  "Mật khẩu được mã hóa bằng Windows DPAPI: chỉ tài khoản Windows này trên máy này "
                  "đọc được, không nằm trong mã nguồn hay tệp cài đặt."))\
            .grid(row=12, column=0, columnspan=2, padx=20, pady=(0, 16), sticky="w")

    def _set_icon(self) -> None:
        if self._closed:
            return
        try:
            self.iconbitmap(resource_path(IMAGE["ICO_IMG"]))
        except (TclError, OSError, TypeError):
            pass

    def _bring_to_front(self) -> None:
        """Đưa hộp thoại ra giữa màn hình, lên trên cùng và giữ quyền nhập liệu."""
        if self._closed:
            return
        try:
            self.update_idletasks()
            width, height = self.winfo_width(), self.winfo_height()
            x = max(0, (self.winfo_screenwidth() - width) // 2)
            y = max(0, (self.winfo_screenheight() - height) // 3)
            self.geometry(f"+{x}+{y}")
            self.deiconify()
            self.lift()
            self.focus_force()
            self.grab_set()
            (self.ent_server if not self.ent_server.get() else self.ent_password).focus_set()
        except TclError:
            pass

    # ------------------------------------------------------------------ xử lý sự kiện
    def _toggle_auth(self) -> None:
        """Đăng nhập bằng tài khoản Windows thì không cần tên đăng nhập/mật khẩu."""
        state = "normal" if self.auth_mode.get() == "sql" else "disabled"
        self.ent_user.configure(state=state)
        self.ent_password.configure(state=state)
        self.chk_show.configure(state=state)

    def _toggle_show(self) -> None:
        self.ent_password.configure(show="" if self.show_password.get() else "*")

    def _set_status(self, text: str, color=STATUS_INFO_COLOR) -> None:
        self.lbl_status.configure(text=text, text_color=color)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        if self._closed:
            return      # Hộp thoại vừa đóng (lưu xong): không còn nút nào để đổi trạng thái
        state = "disabled" if busy else "normal"
        for button in (self.btn_test, self.btn_save):
            button.configure(state=state)

    def collect(self) -> DatabaseSettings:
        """Đọc biểu mẫu thành DatabaseSettings đã kiểm tra. Ném DatabaseConfigError nếu thiếu/sai."""
        base = self._base
        driver = self.cbo_driver.get().strip()
        server = self.ent_server.get().strip()
        database = self.ent_database.get().strip()
        mode = self.auth_mode.get()
        username = self.ent_user.get().strip() if mode == "sql" else ""
        password = self.ent_password.get() if mode == "sql" else ""

        if not server:
            raise DatabaseConfigError("Hãy nhập tên máy chủ SQL Server.")
        if not database:
            raise DatabaseConfigError("Hãy nhập tên cơ sở dữ liệu.")
        if mode == "sql" and not username:
            raise DatabaseConfigError("Hãy nhập tên đăng nhập SQL Server.")
        if mode == "sql" and not password:
            same_target = (server.casefold() == (base.server or "").casefold()
                           and username == (base.username or ""))
            if self._has_saved_password and same_target:
                password = base.password or ""
            elif self._has_saved_password:
                raise DatabaseConfigError(
                    "Bạn đã đổi máy chủ hoặc tên đăng nhập: hãy nhập mật khẩu của tài khoản SQL.")
            else:
                raise DatabaseConfigError("Hãy nhập mật khẩu của tài khoản SQL.")

        return replace(
            base,
            server=server,
            database=database,
            auth_mode=mode,
            username=username or None,
            password=password or None,
            driver=None if not driver or driver == LATEST_DRIVER_LABEL else driver,
            trust_server_certificate=bool(self.trust_certificate.get()),
        ).validated()

    def _read_form(self) -> Optional[DatabaseSettings]:
        try:
            return self.collect()
        except DatabaseConfigError as error:
            self._set_status(str(error), STATUS_ERROR_COLOR)
            return None

    def _run_test(self, settings: DatabaseSettings,
                  on_ok: Optional[Callable[[], None]] = None,
                  on_failed: Optional[Callable[[str], None]] = None) -> None:
        """Thử kết nối trong luồng nền; kết quả hiện ở dòng trạng thái."""
        self._set_busy(True)
        self._set_status("Đang kiểm tra kết nối...")

        def succeeded(info: Dict[str, Any]) -> None:
            self._set_status(
                f"Kết nối thành công: máy chủ {info.get('server')}, cơ sở dữ liệu {info.get('database')}, "
                f"đăng nhập {info.get('login')} (SQL Server {info.get('version')}).", STATUS_OK_COLOR)
            if on_ok is not None:
                on_ok()

        def failed(error: BaseException) -> None:
            explanation = describe_sql_error(error)
            self._set_status("Không kết nối được: " + explanation, STATUS_ERROR_COLOR)
            if on_failed is not None:
                on_failed(explanation)

        self.ui.tasks.submit(
            self._tester, settings,
            on_success=succeeded, on_error=failed,
            on_done=lambda: self._set_busy(False),
            guard=lambda: not self._closed,
            name="DatabaseSetupTest",
            log_errors=False,       # Lỗi kết nối ở đây là thông tin cho người dùng, không phải lỗi phần mềm
        )

    def _test(self) -> None:
        if self._busy or self._closed:
            return
        settings = self._read_form()
        if settings is not None:
            self._run_test(settings)

    def _save(self) -> None:
        """Thử kết nối rồi lưu; kết nối thất bại thì hỏi lại trước khi lưu."""
        if self._busy or self._closed:
            return
        settings = self._read_form()
        if settings is None:
            return

        def ask_save_anyway(explanation: str) -> None:
            if messagebox.askyesno(
                    "Kết nối thất bại",
                    f"{explanation}\n\nVẫn lưu thông số này? (Chương trình sẽ chưa đăng nhập được "
                    "cho tới khi kết nối được tới cơ sở dữ liệu.)", parent=self, default="no"):
                self._commit(settings)

        self._run_test(settings, on_ok=lambda: self._commit(settings), on_failed=ask_save_anyway)

    def _commit(self, settings: DatabaseSettings) -> None:
        try:
            path = settings.save(self._config_path)
        except (OSError, DatabaseConfigError) as error:
            logger.error("Không lưu được cấu hình kết nối cơ sở dữ liệu: %s", error)
            messagebox.showerror("Cấu hình kết nối",
                                 f"Không lưu được thông số vào:\n{self._config_path}\n\n{error}",
                                 parent=self)
            return
        logger.info("Đã lưu cấu hình kết nối cơ sở dữ liệu vào %s", path)
        self._finish(lambda: self._on_saved(settings))

    def _cancel(self) -> None:
        if not self._closed:
            self._finish(self._on_cancel)

    def _finish(self, callback: Callable[[], None]) -> None:
        self._closed = True
        try:
            self.grab_release()
        except TclError:
            pass
        self.destroy()
        callback()

    def destroy(self):
        """Đánh dấu đã đóng để kết quả thử kết nối còn đang chạy không chạm vào widget đã hủy."""
        self._closed = True
        for timer in getattr(self, "_timers", ()):
            try:
                self.after_cancel(timer)
            except (TclError, ValueError):
                pass
        super().destroy()
