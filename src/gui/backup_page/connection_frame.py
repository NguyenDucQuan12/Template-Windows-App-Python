"""
Mục "Kết nối": nhập thông số, kiểm tra kết nối tới SQL Server và chọn CSDL đưa vào danh sách backup.

Kết nối thành công thì thông số được ghi vào `owner.sql` (SqlServerSession) để mọi mục khác dùng chung.
Mật khẩu chỉ nằm trong bộ nhớ, không ghi ra tệp cấu hình.
"""
import logging
from typing import List

import customtkinter as ctk

from gui.backup_page.base import BackupFrame
from gui.widgets import LogBox, create_table, replace_rows
from services.sql_server_session import SqlConnectionInfo, describe_sql_error
from utils.utils import get_odbc_drivers_for_sql_server

logger = logging.getLogger(__name__)

_LIST_DATABASES_SQL = """
    SELECT name, state_desc, recovery_model_desc
    FROM sys.databases
    WHERE database_id > 4  -- Các DB có id <= 4 là DB gốc: master, tempdb, model, msdb
    ORDER BY name ASC
"""

STATUS_PENDING_COLOR = "#f59e0b"
STATUS_OK_COLOR = "#22c55e"


class ConnectionFrame(BackupFrame):
    """Khung kết nối SQL Server và danh sách Database của máy chủ."""

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(self, text="Kết nối SQL Server", font=ctk.CTkFont(size=18, weight="bold"))\
            .grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")

        self._build_login_form()
        self._build_database_list()

        # Ẩn hiện ô nhập tài khoản đăng nhập SQL Server
        self._toggle_auth()

    # ----------------- dựng giao diện -----------------
    def _build_login_form(self):
        """Frame thông tin đăng nhập bên trái."""
        connection = self.owner.settings["connection"]

        login_frame = ctk.CTkFrame(self)
        login_frame.grid(row=1, column=0, padx=16, pady=8, sticky="nsew")
        login_frame.grid_columnconfigure(1, weight=1)
        login_frame.grid_rowconfigure(6, weight=1)

        # Driver
        ctk.CTkLabel(login_frame, text="ODBC Driver:").grid(row=0, column=0, padx=(12, 8), pady=6, sticky="w")
        drivers = self.owner.odbc_drivers or get_odbc_drivers_for_sql_server()
        # Tạo combobox để người dùng lựa chọn driver
        self.cbo_driver = ctk.CTkComboBox(login_frame, values=drivers, width=260)
        self.cbo_driver.grid(row=0, column=1, padx=8, pady=6, sticky="w")
        if drivers:
            # Ưu tiên driver đã lưu nếu còn cài trên máy; nếu không lấy bản mới nhất
            saved_driver = connection.get("driver")
            self.cbo_driver.set(saved_driver if saved_driver in drivers else drivers[-1])
        else:
            self.cbo_driver.set("")

        # Server
        ctk.CTkLabel(login_frame, text="Server/Instance:").grid(row=1, column=0, padx=(12, 8), pady=6, sticky="w")
        self.ent_server = ctk.CTkEntry(login_frame, width=260,
                                       placeholder_text="HOST\\INSTANCE hoặc 10.0.0.5,1433")
        self.ent_server.grid(row=1, column=1, padx=8, pady=6, sticky="w")
        # Nếu có thông tin lưu trữ đăng nhập thì tự động điền vào
        if connection.get("server"):
            self.ent_server.insert(0, connection["server"])

        # Auth mode
        ctk.CTkLabel(login_frame, text="Chế độ đăng nhập:").grid(row=2, column=0, padx=(12, 8), pady=6, sticky="w")
        self.auth_mode = ctk.StringVar(value=connection.get("auth_mode") or "sql")
        auth_mode_frame = ctk.CTkFrame(login_frame, fg_color="transparent")
        auth_mode_frame.grid(row=2, column=1, padx=8, pady=6, sticky="w")
        # Tạo radiobutton, chỉ được lựa chọn 1 trong 2 nút
        ctk.CTkRadioButton(auth_mode_frame, text="SQL Server (sa/…)", variable=self.auth_mode,
                           value="sql", command=self._toggle_auth).pack(side="left", padx=(0, 12))
        ctk.CTkRadioButton(auth_mode_frame, text="Windows", variable=self.auth_mode,
                           value="windows", command=self._toggle_auth).pack(side="left")

        # User/Pass
        ctk.CTkLabel(login_frame, text="Username:").grid(row=3, column=0, padx=(12, 8), pady=6, sticky="w")
        self.ent_user = ctk.CTkEntry(login_frame, width=260, placeholder_text="sa hoặc user SQL")
        self.ent_user.grid(row=3, column=1, padx=8, pady=6, sticky="w")
        if connection.get("username"):
            self.ent_user.insert(0, connection["username"])

        ctk.CTkLabel(login_frame, text="Password:").grid(row=4, column=0, padx=(12, 8), pady=6, sticky="w")
        self.ent_pass = ctk.CTkEntry(login_frame, width=260, placeholder_text="••••••••", show="*")
        self.ent_pass.grid(row=4, column=1, padx=8, pady=6, sticky="w")
        # Nhấn Enter ở ô mật khẩu cũng kết nối
        self.ent_pass.bind("<Return>", lambda _event: self._do_connect())

        # Nút kết nối tới CSDL
        self.btn_connect = ctk.CTkButton(login_frame, text="Kết nối", command=self._do_connect)
        self.btn_connect.grid(row=5, column=0, columnspan=2, padx=8, pady=(10, 6), sticky="ew")

        # Textbox hiển thị nội dung kết nối
        self.lbl_status = LogBox(login_frame, width=1, height=1, text_color=STATUS_PENDING_COLOR, wrap="word")
        self.lbl_status.grid(row=6, column=0, columnspan=2, padx=8, pady=(4, 12), sticky="nsew")

    def _build_database_list(self):
        """Frame chứa danh sách DB bên phải."""
        database_frame = ctk.CTkFrame(self)
        database_frame.grid(row=1, column=1, padx=(0, 16), pady=8, sticky="nsew")
        database_frame.grid_rowconfigure(1, weight=1)
        database_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(database_frame, text="Danh sách Database", font=ctk.CTkFont(weight="bold"))\
            .grid(row=0, column=0, padx=12, pady=(12, 8), sticky="w")

        # Treeview hiển thị danh sách Database (cho phép chọn nhiều dòng)
        self.tv, scrollbar = create_table(database_frame, [
            ("name", "Name", 220, "w"),
            ("state", "State", 120, "w"),
            ("recovery", "Recovery", 120, "w"),
        ], selectmode="extended")
        self.tv.grid(row=1, column=0, sticky="nsew")
        scrollbar.grid(row=1, column=1, sticky="ns")

        # Frame chứa các chức năng
        control_frame = ctk.CTkFrame(database_frame, fg_color="transparent")
        control_frame.grid(row=2, column=0, padx=12, pady=8, sticky="ew")
        control_frame.grid_columnconfigure(0, weight=1)
        control_frame.grid_columnconfigure(1, weight=1)
        self.btn_refresh = ctk.CTkButton(control_frame, text="↻ Tải lại", command=self._refresh_dbs,
                                         state="disabled")
        self.btn_add = ctk.CTkButton(control_frame, text="➕ Thêm DB danh sách backup",
                                     command=self._add_selected, state="disabled")
        self.btn_refresh.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self.btn_add.grid(row=0, column=1, padx=(6, 0), sticky="ew")

    # ----------------- event handlers -----------------
    def _toggle_auth(self):
        """
        Ẩn hiện ô nhập tài khoản đăng nhập tùy theo chế độ đăng nhập
        """
        # Nếu sử dụng đăng nhập bằng Windows thì khóa 2 ô nhập tài khoản/ mật khẩu
        state = "disabled" if self.auth_mode.get() == "windows" else "normal"
        self.ent_user.configure(state=state)
        self.ent_pass.configure(state=state)

    def insert_status(self, text, color=STATUS_PENDING_COLOR):
        """
        Hiển thị nội dung vào textbox trạng thái
        """
        self.lbl_status.set_text(text, color)

    def _do_connect(self):
        """
        Kết nối tới CSDL
        """
        # Lấy thông tin kết nối tới SQL Server
        driver = self.cbo_driver.get().strip()
        server = self.ent_server.get().strip()
        mode = self.auth_mode.get()

        # Chỉ lấy thông tin đăng nhập nếu sử dụng chế độ đăng nhập bằng tài khoản
        user = self.ent_user.get().strip() if mode == "sql" else None
        pwd = self.ent_pass.get().strip() if mode == "sql" else None

        if not driver:
            self.show_warning("Thiếu thông tin", "Chọn ODBC Driver từ danh sách.\n"
                              "Nếu không tìm thấy danh sách driver, vui lòng cài đặt từ trang chủ Microsoft")
            return
        if not server:
            self.show_warning("Thiếu thông tin", "Nhập Server/Instance.")
            return
        if mode == "sql" and (not user or not pwd):
            self.show_warning("Thiếu thông tin", "Nhập Username/Password cho SQL Auth.")
            return

        info = SqlConnectionInfo(driver=driver, server=server, auth_mode=mode, username=user, password=pwd)

        # Hiển thị quá trình kết nối và khóa không cho bấm nút kết nối nữa
        self.insert_status("Đang kết nối...")
        self.btn_connect.configure(state="disabled")

        # Lưu config kết nối (không lưu password) vào tệp cấu hình
        self.owner.settings["connection"].update({
            "driver": driver,
            "server": server,
            "auth_mode": mode,
            "username": user,
        })
        self.owner.save_config(silent=True)

        # Thử kết nối trong luồng nền
        self.run_async(
            self.sql.test, info,
            on_success=lambda _result: self._on_connected(info),
            on_error=self._on_connect_failed,
            on_done=lambda: self.btn_connect.configure(state="normal"),
            loading=True,
            name="SqlConnect",
        )

    def _on_connected(self, info: SqlConnectionInfo):
        """Kết nối thành công: ghi nhận thông số dùng chung và nạp danh sách Database."""
        self.sql.configure(info)
        logger.info("Đã kết nối tới SQL Server %s", info.server)

        # Hiển thị trạng thái đã kết nối và kích hoạt các nút chức năng
        self.insert_status("Đã kết nối", color=STATUS_OK_COLOR)
        self.btn_refresh.configure(state="normal")
        self.btn_add.configure(state="normal")
        self.show_info("Đã kết nối", "Kết nối tới SQL Server thành công.")

        # Báo các mục khác (Database, Restore, Logs...) nạp lại theo máy chủ mới
        self.owner.notify_connection_changed()
        # Lấy danh sách Database từ SQL Server
        self._refresh_dbs()

    def _on_connect_failed(self, error: BaseException):
        """Kết nối thất bại: quên thông số cũ và hiện lỗi."""
        self.sql.clear()
        self.btn_refresh.configure(state="disabled")
        self.btn_add.configure(state="disabled")
        # Diễn giải lỗi của ODBC thành câu dễ hiểu kèm gợi ý (sai mật khẩu, không thấy máy chủ...)
        self.insert_status(f"Không thể kết nối tới SQL Server:\n{describe_sql_error(error)}")
        self.owner.notify_connection_changed()

    def _refresh_dbs(self):
        """
        Truy vấn danh sách Database và hiển thị lên frame bên phải
        """
        if not self.require_connection():
            return
        # Khóa nút Tải lại, không cho click liên tục
        self.btn_refresh.configure(state="disabled")
        replace_rows(self.tv, [])

        self.run_async(
            lambda: [tuple(row) for row in self.sql.query(_LIST_DATABASES_SQL)],
            on_success=self.insert_database_into_treeview,
            on_error=self._on_list_failed,
            on_done=lambda: self.btn_refresh.configure(state="normal"),
            loading=True,
            name="ListDatabases",
        )

    def _on_list_failed(self, error: BaseException):
        self.insert_status(f"Xảy ra lỗi khi truy vấn thông tin database: \n{error}")
        self.show_error("Lỗi kết nối", "Không thể lấy danh sách database")

    def insert_database_into_treeview(self, data: List[tuple]):
        """
        Hiển thị danh sách Database lên treeview
        """
        # Nếu không có dữ liệu thì thông báo
        if not data:
            self.show_info("Không có dữ liệu", "Không tìm thấy danh sách CSDL từ SQL Server")
            return
        replace_rows(self.tv, data)

    def _add_selected(self):
        """
        Thêm các database đang chọn trong treeview vào danh sách Database sử dụng backup
        """
        # Người dùng có thể chọn nhiều dòng một lúc
        items = self.tv.selection()
        if not items:
            self.show_info("Chưa chọn", "Chọn ít nhất một DB.")
            return

        added = []
        for item_id in items:
            name = self.tv.item(item_id, "values")[0]
            if self.owner.add_database_for_backup(name):
                added.append(name)

        # Nếu có database được thêm thì lưu vào tệp cấu hình và báo các mục khác cập nhật danh sách
        if added:
            self.owner.save_config(silent=True)
            self.owner.notify_databases_changed()
            self.show_info("Đã thêm", "\n".join(added))
        else:
            self.show_info("Thông báo", "Các DB đã có trong danh sách.")
