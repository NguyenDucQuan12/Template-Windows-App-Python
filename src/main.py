"""
==============================================================================
Author: Nguyễn Đức Quân
Date: 2025-07-16
Description: Cấu trúc dự án của một phần mềm máy tính xây dựng với ngôn ngữ python.
Version: 0.0.1
Software Name: Tên phần mềm
Software Description: Miêu tả chi tiết về phần mềm
Note: Một số lời nói khác
Khi sử dụng code này, vui lòng tôn trọng chủ sở hữu bằng cách giữ nguyên phần mô tả Author, Date, Description.
Nếu phát hiện các lỗi liên quan đến code, vui lòng liên hệ tác giả để được hỗ trợ, hoặc bạn có thể tự sửa lỗi và đóng góp cho cộng đồng.
Mọi hành vi sao chép, sử dụng lại code này mà không ghi rõ nguồn gốc đều không được chấp nhận. Tác giả sẽ rất tức giận và không làm gì.
=================================================================================
"""
from typing import Dict, Optional
import ctypes
import logging
import multiprocessing
import random
import sys
import threading
import time
import tkinter
from tkinter import TclError
from tkinter import messagebox
import customtkinter as ctk    # pip install customtkinter

# Hạ tầng dùng chung
from core.context import AppContext
from core.paths import data_path, user_data_dir
from core.ui_dispatcher import get_dispatcher

# Giao diện
from gui import appearance
from gui.db_setup_dialog import DatabaseSetupDialog
from gui.dpi import flush_pending_scaling, install_smooth_dpi_scaling
from gui.login_gui import LoginWindow
from gui.navigation import NavItem, NavigationBar, build_logout_item, build_nav_items, create_page
from gui.theme import apply_ttk_theme
from gui.top_bar import TopBar
from gui.tray_icon import TrayIcon

# Import các module dịch vụ, cơ sở dữ liệu, xác thực, và tiện ích
from schedule_work.builtin_tasks import register_builtin_tasks
from schedule_work.schedule_work import set_default_scheduler
from schedule_work.scheduler import JobScheduler
from schedule_work.tasks import ScheduledTaskManager
from services.auth_adapter import DatabaseAuthAdapter, AuthSession
from services.database_service import MyDatabase
from services.db_config import (DatabaseConfigError, DatabaseNotConfiguredError, DatabaseSettings,
                                configuration_locked)
from services import app_notices, db_machine_config, secret_cli
from services.notification_service import (Notification, NotificationCenter, NotificationServerSettings,
                                           NotificationServerSource)
from services.notification_store import NotificationStore
from services.session_watcher import SessionWatcher, session_end_message
from services.update_service import (SELF_TEST_FLAG, UpdateService, apply_on_startup,
                                     load_update_config, pop_skip_update_flag, run_self_test)
from utils.device_info import machine_name
from utils.secure_session_store import SessionStore, StoreError
from utils.constants import (
    ALLOW_DATABASE_SETUP_FROM_LOGIN,
    APP_MUTEX_NAME,
    CLOSE_BUTTON_ACTION,
    APP_NAME_SYSTEM,
    APP_TITLE,
    APP_UPDATER,
    FILE_PATH,
    IMAGE,
    LOGOUT_NAV,
    NOTIFICATION_TOAST_WHEN_HIDDEN,
    PERMISSION,
    SCHEDULE_NAV,
    SESSION_DIALOG_RETRY_MS,
    UPDATE_CHECK_INTERVAL_MS,
    UPDATE_CHECK_JITTER_MS,
    UPDATE_FIRST_CHECK_MS,
    UPDATE_FORCE_RESTART_DELAY_MS,
    UPDATE_PENDING_NOTICE_HOURS,
)
from utils.check_running import ActivationSignal, single_instance, AlreadyRunningError
from utils.resource import resource_path
from logger.logger import setup_logging

# pylint: disable=pointless-string-statement
"""
Cấu hình logging (xem logger/logger.py): log được lưu theo thư mục ngày, tự chuyển thư mục
khi sang ngày mới và tự xóa thư mục cũ. print()/traceback được ghi vào system_out.log.
Đối với file main sẽ dùng: logger = logging.getLogger()
Còn các file khác sẽ dùng: logger = logging.getLogger(__name__) thì sẽ tự động cùng lưu vào 1 file, cùng 1 định dạng như cấu hình ở tệp main.
Lưu ý: setup_logging() được gọi trong run_app() SAU khi kiểm tra single_instance, để lần mở
thứ 2 (bị chặn) không đụng tới thư mục log / system_out.log của phiên đang chạy.
Vì vậy KHÔNG ghi log ở cấp module (lúc import) — khi đó logging chưa được cấu hình.
"""
logger = logging.getLogger()
# Chặn log DEBUG không mong muốn từ thư viện PILLOW
# ví dụ: 2020-12-16 15:21:30,829 - DEBUG - PngImagePlugin - STREAM b'PLTE' 41 768
logging.getLogger("PIL").setLevel(logging.WARNING)
# Chặn log của các thư viện OAuth: máy chủ tạm của google_auth_oauthlib ghi nguyên dòng yêu cầu
# "GET /?state=...&code=..." ở mức INFO - tức là ghi MÃ XÁC THỰC của người dùng vào tệp log.
# (requests_oauthlib/oauthlib ở mức DEBUG còn ghi cả token.) Chỉ giữ lại cảnh báo và lỗi.
for _noisy_logger in ("google_auth_oauthlib", "requests_oauthlib", "oauthlib", "urllib3"):
    logging.getLogger(_noisy_logger).setLevel(logging.WARNING)

# Tên kênh để lần mở thứ hai yêu cầu phiên đang chạy hiện cửa sổ lên
ACTIVATION_SIGNAL_NAME = APP_MUTEX_NAME + ".Activate"


def _load_update_service() -> UpdateService:
    """Đọc thông tin cập nhật phần mềm từ tệp JSON; tệp lỗi thì bỏ qua việc kiểm tra cập nhật."""
    try:
        config = load_update_config(FILE_PATH["UPDATE_CONFIG"])
    except (OSError, ValueError) as config_exc:
        logger.error("Cấu hình cập nhật không hợp lệ; bỏ qua kiểm tra cập nhật", exc_info=config_exc)
        config = None
    return UpdateService(config, APP_NAME_SYSTEM, APP_UPDATER)

class App(ctk.CTk):
    """
    Lớp chính của ứng dụng, kế thừa từ ctk.CTk (CustomTkinter)
    Chứa các phương thức và thuộc tính để quản lý giao diện, điều hướng, đăng nhập, và cập nhật phần mềm.
    """
    def __init__(self, database_service: Optional[MyDatabase] = None, *,
                 database_settings: Optional[DatabaseSettings] = None,
                 database_problem: Optional[DatabaseConfigError] = None):
        """
        - database_service : dịch vụ CSDL đã tạo từ cấu hình của máy. None = máy chưa có cấu hình hợp lệ,
          khi đó ứng dụng mở hộp thoại "Cấu hình kết nối cơ sở dữ liệu" thay cho màn hình đăng nhập.
        - database_settings: thông số đã đọc được (kể cả khi chưa đủ) để điền sẵn vào hộp thoại.
        - database_problem : lý do cấu hình chưa dùng được, hiển thị trong hộp thoại.
        """
        # Kéo cửa sổ giữa hai màn hình khác tỉ lệ DPI không còn giật: giao diện chỉ được vẽ lại MỘT lần
        # sau khi thả chuột (xem gui/dpi.py). Phải cài trước khi tạo cửa sổ đầu tiên.
        install_smooth_dpi_scaling()
        super().__init__()

        # Thiết lập thông tin phần mềm: Tên, icon, kích thước
        self.title(APP_NAME_SYSTEM)
        self._set_window_icon()
        self.geometry("1600x800")
        self.withdraw() # Ẩn cửa sổ chính trước khi đăng nhập

        # Giao diện sáng/tối: dùng lại lựa chọn người dùng đã lưu ở lần trước (xem gui/appearance.py).
        # Áp dụng TRƯỚC khi tạo widget để cửa sổ đăng nhập mở ra đã đúng màu, không nháy đổi màu.
        self._ui_settings_path = data_path(FILE_PATH["UI_SETTINGS"], for_write=True)
        self._appearance_mode = appearance.apply_saved_mode(self._ui_settings_path)

        # Bố cục cửa sổ chính (lưới 2 hàng x 2 cột):
        #   cột 0 = thanh điều hướng (chiếm cả 2 hàng) | cột 1, hàng 0 = thanh trên cùng (cao cố định)
        #                                               | cột 1, hàng 1 = trang đang mở (co giãn theo cửa sổ)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # Trạng thái vòng đời
        self._closing = False
        self._logout_in_progress = False
        self._login_generation = 0
        self._login_pending = False
        self._login_window = None
        self._allow_auto_login = True
        self._update_task = None
        self._update_handed_off = False     # Đã giao cho Updater cài + mở lại phần mềm
        self._database_dialog = None
        self._tray_hint_shown = False

        # Bộ điều phối: mọi luồng nền gửi việc cần làm trên giao diện qua self.ui.post(...)
        self.ui = get_dispatcher(self)
        # Giao diện chung cho các bảng (Treeview) của toàn ứng dụng
        apply_ttk_theme(self)

        # Khởi tạo Database để dùng chung cho các frame, tránh tạo nhiều connection không cần thiết.
        # Thông số kết nối KHÔNG nằm trong mã nguồn: chúng được nạp từ biến môi trường/.env hoặc tệp cấu
        # hình của máy trong %APPDATA% (services/db_config.py). Chưa có cấu hình hợp lệ thì
        # database_service = None và hộp thoại cấu hình sẽ mở ở cuối hàm khởi tạo.
        if database_service is None and database_problem is None:
            database_settings, database_problem = DatabaseSettings.load_draft()
            if database_problem is None:
                database_service = MyDatabase.from_settings(database_settings)
        self.database_service = database_service
        self._database_settings = database_settings or DatabaseSettings()
        self._database_problem = database_problem
        self.auth_adapter = DatabaseAuthAdapter(self.database_service)
        try:
            self.session_store = SessionStore()
        except StoreError:
            self.session_store = None
        self.update_service = _load_update_service()
        # Nhật ký phiên bản: so bản đang chạy với lần mở trước, để sau khi đăng nhập báo "đã cập nhật lên
        # phiên bản mới" (services/app_notices.py)
        self._update_journal = app_notices.UpdateJournal(
            data_path(FILE_PATH["UPDATE_JOURNAL"], for_write=True), self.update_service.current_version)
        self._staged_seen: Dict[str, float] = {}    # phiên bản đã tải -> lúc thấy lần đầu (time.monotonic)
        # Tải ngầm bản mới: lần đầu sau khi mở một lúc, sau đó định kỳ (không cần đăng nhập).
        # Cộng thêm một khoảng ngẫu nhiên để các máy mở cùng giờ không cùng tải một lúc.
        self._force_restart_pending = False
        if self.update_service.enabled:
            logger.info("Cập nhật tự động: bật (phiên bản đang chạy %s)", self.update_service.current_version)
            first_delay = UPDATE_FIRST_CHECK_MS + random.randint(0, UPDATE_CHECK_JITTER_MS)
            self.after(first_delay, self._periodic_update_check)

        # Bộ lập lịch công việc tự động dùng chung cho toàn ứng dụng (một luồng duy nhất)
        self.scheduler = JobScheduler(
            state_path=user_data_dir() / FILE_PATH["SCHEDULER_STATE"],
            ui_post=self.ui.post,
            name="AppScheduler",
        )
        set_default_scheduler(self.scheduler)

        # Kho thông báo dùng chung: chuông ở thanh trên cùng đọc kho này. Trang nào cũng tự báo được:
        #     self.context.notifications.add("Tiêu đề", "Nội dung", severity="success")
        # Nguồn lấy thông báo từ máy chủ Notification Server chỉ chạy trong lúc có người đăng nhập
        # (xem _start_notifications); chưa cấu hình máy chủ thì chuông vẫn dùng được cho thông báo nội bộ.
        self.notifications = NotificationCenter()
        self._notification_source: Optional[NotificationServerSource] = None
        # Lưu thông báo của tài khoản đang đăng nhập vào bảng dbo.UserNotifications và nạp lại ở lần đăng nhập
        # sau; cũng chỉ chạy trong lúc có người đăng nhập (xem _start_notifications)
        self._notification_store: Optional[NotificationStore] = None
        # Bộ theo dõi phiên đăng nhập của chính phần mềm này: chỉ chạy trong lúc có người đăng nhập
        # (xem _start_session_watch). Phiên bị thu hồi từ máy khác -> tự về màn hình đăng nhập.
        self._session_watcher: Optional[SessionWatcher] = None
        # Tác vụ tự động chạy lỗi / bị lỡ giờ -> báo lên chuông (hàm được gọi từ luồng của bộ lập lịch)
        self.scheduler.add_listener(self._on_scheduler_event)

        # Các dịch vụ dùng chung truyền cho những trang có khai báo tham số `app_context`
        self.context = AppContext(
            app=self,
            database=self.database_service,
            scheduler=self.scheduler,
            ui=self.ui,
            get_session=lambda: self.current_auth,
            notifications=self.notifications,
        )

        # Trình quản lý tác vụ tự động: ghép các tác vụ đã khai báo với lịch do Admin đặt ở trang "Lập lịch"
        self.task_manager = ScheduledTaskManager(
            self.scheduler,
            config_path=data_path(FILE_PATH["SCHEDULED_TASKS"], for_write=True),
            app_context=self.context,
        )
        self.context.task_manager = self.task_manager

        # Danh sách các trang được khai báo trong gui/navigation.py (hàm build_nav_items)
        self.nav_items: Dict[str, NavItem] = build_nav_items()
        self.logout_items: Dict[str, NavItem] = {LOGOUT_NAV: build_logout_item()}
        # Kho chứa: nút điều hướng và frame đã tạo (lazy)
        self.nav_buttons: Dict[str, ctk.CTkButton] = {}
        self.frames: Dict[str, ctk.CTkFrame] = {}   # <== chỉ tạo khi show lần đầu
        self.active_nav: Optional[str] = None       # đang chọn tab nào
        self.permission = None                # quyền hạn hiện tại của người dùng (Admin / User / Guest)
        self.current_auth: Optional[AuthSession] = None
        self.current_session_token = None

        # Tạo navigation ứng dụng phía bên trái của phần mềm
        self.create_navigation()
        # Thanh trên cùng: tên trang đang mở, tài khoản đang đăng nhập và chuông thông báo
        self.top_bar = TopBar(self, self.notifications, on_new_notification=self._on_new_notification)
        self.top_bar.grid(row=0, column=1, sticky="ew")

        # Biểu tượng khay hệ thống: thuộc về ứng dụng, không thuộc người dùng đang đăng nhập
        self.tray = TrayIcon(
            name="Quan", title=APP_NAME_SYSTEM, icon_path=resource_path(IMAGE["ICO_IMG"]),
            post=self.ui.post,
            on_restore=self.restore_window,
            on_hide=self.hide_window,
            on_quit=lambda: self.on_closing(force_close=True),
            on_failed=self._on_tray_failed,
        )

        # Lắng nghe sự kiện đóng cửa sổ (nút X): thu xuống khay hay thoát hẳn tùy CLOSE_BUTTON_ACTION
        self.protocol("WM_DELETE_WINDOW", self._on_close_button)

        # Log thông tin khởi động ứng dụng
        logger.info ("-------------------------- Bắt đầu phiên làm việc mới --------------------------")

        # Đăng ký các công việc tự động hằng ngày rồi khởi động bộ lập lịch
        self._register_scheduled_jobs()
        self.scheduler.start()

        if self.database_service is None:
            # Máy chưa có cấu hình kết nối CSDL hợp lệ: cấu hình trước, đăng nhập sau
            self.open_database_setup()
        else:
            # Mở cửa sổ đăng nhập
            self.open_window_login()

    # ------------------------------------------------------------------
    # Khởi tạo
    # ------------------------------------------------------------------
    def _set_window_icon(self):
        """Đặt icon cửa sổ; thiếu/hỏng icon thì bỏ qua chứ không làm sập chương trình."""
        try:
            icon = resource_path(IMAGE["ICO_IMG"])
            self.iconbitmap(icon)
            # Icon mặc định cho MỌI cửa sổ phụ mở ra sau này (kể cả cửa sổ không kế thừa AppToplevel):
            # không cửa sổ nào của ứng dụng còn mang icon lông vũ của Tk.
            self.iconbitmap(default=icon)
        except (TclError, OSError, TypeError):
            logger.error("Không thể thiết lập icon cho chương trình")

    def report_callback_exception(self, exc, val, tb):
        """Ghi mọi lỗi chưa được xử lý trong callback giao diện vào log (thay vì chỉ in ra stderr)."""
        logger.error("Lỗi chưa được xử lý trong giao diện", exc_info=(exc, val, tb))

    def create_navigation(self):
        """
        Tạo thanh navigation bên trái từ cấu hình self.nav_items (khai báo trong gui/navigation.py).
        - Tự ẩn các nút không đủ quyền (khi đã biết self.permission)
        - Gắn cùng một handler: self.show_nav(name)
        """
        self.navigation_frame = NavigationBar(
            self,
            title=APP_TITLE,
            items=self.nav_items,
            logout_item=self.logout_items[LOGOUT_NAV],
            on_select=self.show_nav,
            on_logout=self.logout,
            on_appearance_change=self.change_appearance_mode_event,
        )
        # rowspan=2: thanh điều hướng cao bằng cả thanh trên cùng (hàng 0) lẫn vùng trang (hàng 1)
        self.navigation_frame.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.nav_buttons = self.navigation_frame.buttons
        self.logout_button = self.navigation_frame.logout_button
        self.appearance_mode_menu = self.navigation_frame.appearance_mode_menu

        # Ô chọn sáng/tối hiển thị đúng chế độ đã áp dụng lúc khởi động (lựa chọn đã lưu của người dùng)
        self.appearance_mode_menu.set(appearance.menu_label(self._appearance_mode))

    def change_appearance_mode_event(self, new_appearance_mode):
        """
        Thay đổi chế độ sáng/tối của chương trình và ghi nhớ cho lần mở sau
        """
        self._appearance_mode = appearance.set_mode(new_appearance_mode, path=self._ui_settings_path)

    # ------------------------------------------------------------------
    # Thông báo (chuông ở thanh trên cùng)
    # ------------------------------------------------------------------
    def _start_notifications(self):
        """
        Sau khi đăng nhập:
        1. Nạp thông báo đã lưu của tài khoản từ CSDL và bắt đầu lưu thông báo mới (NotificationStore).
           CSDL chưa có bảng dbo.UserNotifications thì chuông vẫn chạy, thông báo chỉ nằm trong bộ nhớ.
        2. Bắt đầu lấy thông báo từ máy chủ Notification Server ở luồng nền. Chưa khai báo
           NOTIFICATION_API_URL / tài khoản thì bỏ qua - chuông vẫn nhận thông báo nội bộ.
        Thông số đọc qua services.secret_store nên người dùng cuối không cần biết (xem docs/HUONG_DAN_THONG_BAO.md).
        """
        self._stop_notifications()
        auth = self.current_auth
        try:
            if auth is not None and NotificationStore.supported(self.database_service):
                store = NotificationStore(self.notifications, self.database_service, auth.email)
                if store.start():
                    self._notification_store = store
        except Exception: # pylint: disable=broad-except
            logger.exception("Không khởi động được việc lưu thông báo vào CSDL")
        try:
            settings = NotificationServerSettings.load()
            source = NotificationServerSource(self.notifications, settings)
            started = source.start()
        except Exception: # pylint: disable=broad-except
            # Thông báo là tính năng phụ: lỗi ở đây không được chặn việc đăng nhập
            logger.exception("Không khởi động được nguồn thông báo từ máy chủ")
            return
        if started:
            self._notification_source = source
            logger.info("Thông báo: đang lấy từ máy chủ %s", settings.api_url)
        else:
            logger.info("Thông báo: chưa nối máy chủ (%s); chỉ dùng thông báo trong phần mềm",
                        settings.problem())

    def _stop_notifications(self, flush_timeout: float = 0.0):
        """
        Dừng lưu thông báo và dừng lấy thông báo từ máy chủ (khi đăng xuất/thoát). Phải gọi TRƯỚC khi xóa kho:
        NotificationStore chụp lại kho lúc dừng để ghi nốt phần chưa lưu ở luồng nền.
        - flush_timeout: số giây chờ việc ghi nốt đó. Đăng xuất thì không chờ (giao diện không khựng); thoát
          phần mềm thì chờ một chút vì luồng nền bị hủy cùng tiến trình.
        """
        store, self._notification_store = self._notification_store, None
        if store is not None:
            try:
                store.stop(timeout=flush_timeout)
            except Exception: # pylint: disable=broad-except
                logger.exception("Lỗi khi dừng việc lưu thông báo")
        source, self._notification_source = self._notification_source, None
        if source is not None:
            try:
                source.stop(timeout=0)
            except Exception: # pylint: disable=broad-except
                logger.exception("Lỗi khi dừng nguồn thông báo")

    def _on_new_notification(self, notification: Notification):
        """
        Có thông báo mới (chạy trên luồng giao diện). Cửa sổ đang ẩn ở khay hệ thống hoặc thu nhỏ thì hiện
        bong bóng cạnh biểu tượng khay để người dùng biết; đang mở thì huy hiệu trên chuông là đủ.
        """
        if self._closing or not NOTIFICATION_TOAST_WHEN_HIDDEN or self.permission is None:
            return
        if notification.read:
            return      # Thông báo đã đọc ở máy khác, chỉ được nạp về cho đủ lịch sử
        try:
            hidden = self.state() in ("withdrawn", "iconic")
        except TclError:
            return
        if hidden:
            self.tray.notify((notification.body or notification.title)[:240], notification.title[:60])

    def _on_scheduler_event(self, event):
        """
        Bộ lập lịch báo kết quả một công việc (gọi từ LUỒNG NỀN - chỉ ghi vào kho thông báo, kho tự lo
        việc chuyển về luồng giao diện). Chỉ báo khi có vấn đề; chạy thành công thì không làm phiền.
        """
        if not self._can_manage_schedule():
            # Người dùng thường (hoặc lúc chưa ai đăng nhập) không xử lý được tác vụ hệ thống, và nội dung
            # lỗi có thể chứa tên máy chủ, đường dẫn... Lỗi vẫn nằm trong tệp log và ở trang Lập lịch.
            return
        # Mỗi tác vụ nhiều nhất một thông báo lỗi và một thông báo lỡ giờ mỗi ngày (xem scheduler_notice)
        notice = app_notices.scheduler_notice(event)
        if notice is not None:
            notice.add_to(self.notifications)

    def _add_login_notices(self, auth: AuthSession):
        """
        Các thông báo gắn với lần đăng nhập này (danh sách đầy đủ: services/app_notices.py):
        - Máy vừa được cập nhật lên phiên bản mới: mỗi tài khoản được báo một lần.
        - Đăng nhập trên thiết bị mới: hỏi lịch sử đăng nhập ở luồng nền rồi mới báo.
        Lỗi ở đây không được chặn việc đăng nhập.
        """
        try:
            applied = self._update_journal.applied_update(auth.email)
            if applied is not None:
                app_notices.updated_notice(applied, machine_name()).add_to(self.notifications)
                self._update_journal.mark_told(auth.email)
        except Exception: # pylint: disable=broad-except
            logger.exception("Không tạo được thông báo về bản cập nhật vừa cài")

        database = self.database_service
        # newly_issued: phiên vừa được tạo (đăng nhập thật), không phải tự đăng nhập lại bằng phiên đã ghi nhớ
        if auth.token and auth.newly_issued and callable(getattr(database, "list_own_login_devices", None)):
            generation = self._login_generation
            self.ui.tasks.submit(
                database.list_own_login_devices, auth.token,
                on_success=lambda result: self._on_login_devices(generation, result),
                on_error=lambda _error: None,       # Không hỏi được thì thôi: đây chỉ là một lời nhắc
                name="LoginDevices",
            )

    def _on_login_devices(self, generation, result):
        """Đã có lịch sử đăng nhập của tài khoản (trên luồng giao diện): máy này là máy mới thì báo."""
        if self._closing or generation != self._login_generation or self.permission is None:
            return
        if not isinstance(result, dict) or not result.get("success"):
            return
        notice = app_notices.new_device_notice(result.get("records") or [])
        if notice is not None:
            notice.add_to(self.notifications)

    def _can_manage_schedule(self) -> bool:
        """
        Người đang đăng nhập có quản lý tác vụ tự động không: là người mở được trang "Lập lịch"
        (app đã bỏ trang đó khỏi thanh điều hướng thì tính là Admin). Gọi được từ luồng nền.
        """
        item = self.nav_items.get(SCHEDULE_NAV)
        allowed = item.required_permissions if item is not None else (PERMISSION["ADMIN"],)
        return self.permission in allowed

    # ------------------------------------------------------------------
    # Theo dõi phiên đăng nhập (bị đăng xuất từ xa thì ra ngay)
    # ------------------------------------------------------------------
    def _start_session_watch(self):
        """
        Sau khi đăng nhập: luồng nền định kỳ hỏi CSDL xem phiên của phần mềm này còn hiệu lực không và ghi
        nhịp "đang mở phần mềm" (services/session_watcher.py). Không có token (chưa tạo được phiên) hoặc
        dịch vụ CSDL không hỗ trợ thì bỏ qua.
        """
        self._stop_session_watch()
        auth = self.current_auth
        if auth is None or not auth.token or not SessionWatcher.supported(self.database_service):
            return
        # generation: kết quả của một lượt đăng nhập cũ (đã đăng xuất rồi đăng nhập lại) sẽ bị bỏ qua
        generation = self._login_generation
        watcher = SessionWatcher(
            self.database_service, auth.token, post=self.ui.post,
            on_invalid=lambda state: self._on_session_invalid(generation, state))
        if watcher.start():
            self._session_watcher = watcher

    def _stop_session_watch(self):
        """Dừng theo dõi phiên (khi đăng xuất/thoát). Không chờ luồng nền."""
        watcher, self._session_watcher = self._session_watcher, None
        if watcher is not None:
            watcher.stop()

    def _has_open_dialog(self) -> bool:
        """
        Cửa sổ chính có đang bị một hộp thoại chặn không: hộp thoại của ứng dụng đang giữ quyền nhập liệu,
        hoặc hộp thông báo của Windows (Windows vô hiệu hóa cửa sổ chủ trong lúc hộp thông báo mở).
        """
        try:
            if self.grab_current() is not None:
                return True
            frame = ctypes.windll.user32.GetParent(self.winfo_id())
            return bool(frame) and not ctypes.windll.user32.IsWindowEnabled(frame)
        except (AttributeError, OSError, TclError):
            return False

    def _on_session_invalid(self, generation, state):
        """
        Phiên đăng nhập hết hiệu lực trong lúc đang dùng (bị đăng xuất từ xa, tài khoản bị khóa, đổi mật
        khẩu/quyền...): đưa người dùng về màn hình đăng nhập và nói rõ lý do. Chạy trên luồng giao diện.
        """
        if self._closing or generation != self._login_generation or self.permission is None:
            return
        if self._logout_in_progress or self._has_open_dialog():
            # Đang có hộp thoại chờ người dùng trả lời: hủy các trang lúc này thì đoạn mã đang chờ hộp thoại
            # sẽ chạy tiếp trên widget đã bị hủy. Chờ hộp thoại đóng rồi mới đăng xuất.
            self.after(SESSION_DIALOG_RETRY_MS, self._on_session_invalid, generation, state)
            return
        logger.warning("Phiên đăng nhập hết hiệu lực (%s): về màn hình đăng nhập", state)
        self.logout(forget_device=True, confirm=False)
        if self.permission is not None:     # Không đăng xuất được (phần mềm đang thoát)
            return
        # Báo lý do ở một lượt after riêng: hộp thoại chờ người dùng bấm OK, không được giữ hàng đợi của
        # UiDispatcher (nơi gọi hàm này) trong lúc chờ
        self.after(0, self._show_session_end, state)

    def _show_session_end(self, state):
        """Hộp thoại cho người dùng biết vì sao họ vừa bị đưa về màn hình đăng nhập."""
        if self._closing:
            return
        parent = self._login_window if self._login_window is not None else self
        messagebox.showwarning("Phiên đăng nhập đã kết thúc", session_end_message(state), parent=parent)

    # ------------------------------------------------------------------
    # Công việc tự động hằng ngày
    # ------------------------------------------------------------------
    def _register_scheduled_jobs(self):
        """
        Đăng ký các công việc tự động của ứng dụng.

        - Tác vụ để Admin bật/tắt, đổi giờ ở trang "Lập lịch": khai báo trong
          schedule_work/builtin_tasks.py (hoặc gọi self.task_manager.register(...)).
        - Công việc cố định không cần giao diện: đăng ký thẳng với bộ lập lịch, ví dụ
              self.scheduler.add_daily_job(self.send_daily_report, "07:30", job_id="report.daily")
        """
        register_builtin_tasks(self.task_manager)

    # ------------------------------------------------------------------
    # Đăng xuất
    # ------------------------------------------------------------------
    def logout(self, forget_device: bool = True, confirm: bool = True):
        """
        Đổi tài khoản trong cùng App; tray thuộc ứng dụng, không thuộc user.
        - forget_device: nếu True thì xóa session_token trong config để lần sau không auto login nữa
        - confirm: True = hỏi người dùng trước (bấm nút Đăng xuất). False = bị buộc đăng xuất vì phiên đã
          hết hiệu lực (_on_session_invalid): không hỏi, và không dừng lại khi không xóa được phiên đã lưu.
        """
        if self._closing or self._logout_in_progress or self.permission is None:
            return

        self._logout_in_progress = True
        try:
            if confirm and not messagebox.askyesno("Đăng xuất", "Đăng xuất và bỏ ghi nhớ tài khoản trên máy này?", parent=self):
                return
            # Xóa local trước; không để tài khoản cũ tự đăng nhập khi đổi user.
            if forget_device:
                try:
                    if self.session_store is not None:
                        self.session_store.clear()
                except StoreError:
                    if confirm:
                        messagebox.showerror("Đăng xuất", "Không xóa được phiên đã lưu. Kiểm tra quyền thư mục trước khi tiếp tục.", parent=self)
                        return
                    # Bị buộc đăng xuất: phiên đã hết hiệu lực trên CSDL nên tệp ghi nhớ còn sót lại cũng
                    # không tự đăng nhập được nữa. Vẫn đăng xuất.
                    logger.warning("Không xóa được phiên đã lưu trên máy khi bị buộc đăng xuất")

            # Đưa các giá trị về mặc định
            token = self.current_auth.token if self.current_auth else None
            # Tăng generation để hủy các luồng đang chạy liên quan đến phiên cũ, xóa quyền hạn
            self._login_generation += 1
            self._allow_auto_login = False
            self.permission = None
            self.current_auth = None
            self.current_session_token = None

            # Thông báo thuộc về phiên vừa kết thúc: dừng nguồn máy chủ và xóa hết để người đăng nhập sau
            # không thấy thông báo của người trước
            self._stop_session_watch()
            self._stop_notifications()
            self.notifications.clear()
            self.top_bar.close_popups()
            self.top_bar.set_user(None)
            self.top_bar.set_title("")

            # Ẩn cửa sổ chính, xóa các frame và ẩn các nút nav
            self.withdraw()
            self._clear_session_frames()
            self.navigation_frame.hide_all()

            # Mở lại cửa sổ đăng nhập
            self.open_window_login()
            if token:
                # Thu hồi token trên server trong luồng nền; kết quả trả về luồng giao diện.
                # Bị buộc đăng xuất thì phiên vốn đã hết hiệu lực trên server: không cần báo kết quả thu hồi.
                report = self._on_logout_revoked if confirm else (lambda _success: None)
                self.ui.tasks.submit(
                    self.auth_adapter.revoke, token,
                    on_success=report,
                    on_error=lambda _error: report(False),
                    name="LogoutRevoke",
                )
        finally:
            self._logout_in_progress = False

    def _on_logout_revoked(self, success):
        """Báo cho người dùng nếu chưa xác nhận được việc thu hồi phiên trên server."""
        if success or self._closing:
            return
        parent = self._login_window if self._login_window is not None else self
        messagebox.showwarning("Đăng xuất",
            "Đã xóa phiên trên máy này nhưng chưa xác nhận thu hồi phiên trên server. "
            "Vui lòng kiểm tra kết nối hoặc liên hệ quản trị viên.", parent=parent)

    def _clear_session_frames(self):
        """
        cleanup() của từng Page phải dừng worker/timer trước khi destroy.
        """
        # Lấy danh sách frame hiện có, xóa khỏi self.frames để tránh callback sau khi destroy
        frames = list(self.frames.values())
        self.frames.clear()

        # Xóa nút nav đang hoạt động
        self.active_nav = None
        # Gọi cleanup() và destroy() cho từng frame
        for frame in frames:
            try:
                cleanup = getattr(frame, "cleanup", None)
                if callable(cleanup):
                    cleanup()
            except Exception: # pylint: disable=broad-except
                logger.exception("Lỗi cleanup trang %s", type(frame).__name__)
            finally:
                try:
                    frame.destroy()
                except Exception: # pylint: disable=broad-except
                    logger.exception("Lỗi hủy trang %s", type(frame).__name__)

        # Cuối cùng cập nhật màu nút nav: không có nút nào được chọn
        self._update_nav_button_colors("")

    # ------------------------------------------------------------------
    # Cập nhật phần mềm
    # ------------------------------------------------------------------
    # Người dùng không phải thao tác gì (xem services/update_service.py và update_app/README.md):
    # tải ngầm định kỳ -> cài khi phần mềm thoát hoặc lần khởi động sau.
    def _periodic_update_check(self):
        """Tải ngầm bản mới rồi hẹn lượt sau."""
        if self._closing:
            return
        self.get_information_from_server()
        self.after(UPDATE_CHECK_INTERVAL_MS, self._periodic_update_check)

    def get_information_from_server(self):
        """
        Gọi Updater tải ngầm bản mới (nếu có) trong luồng nền, không làm treo giao diện.
        Tên hàm giữ nguyên vì tác vụ lập lịch "Kiểm tra cập nhật" gọi tới.
        """
        # Bỏ qua nếu đang đóng app, chạy mã nguồn/không có Updater, hoặc cấu hình không khớp phần mềm
        if self._closing or self._update_handed_off or not self.update_service.enabled:
            return

        # Nếu lượt tải trước chưa xong, không tạo lượt mới
        if self._update_task is not None and not self._update_task.done:
            return

        self._update_task = self.ui.tasks.submit(
            self.update_service.run_stage,
            on_success=self._on_update_staged,
            on_error=lambda _error: None,       # Lỗi đã được ghi log, không làm phiền người dùng
            name="UpdateCheck",
        )

    def _on_update_staged(self, staged):
        """Nhận kết quả tải ngầm (trên luồng giao diện)."""
        if self._closing or staged is None:
            return
        self._remember_update_notes(staged)
        if staged.force_restart:
            # Bản vá khẩn: báo trước rồi mới khởi động lại để người dùng kịp lưu công việc.
            # Updater cài xong tự mở lại phần mềm.
            self._schedule_force_restart(staged)
        else:
            logger.info("Bản %s đã tải xong, sẽ cài khi phần mềm thoát", staged.version)
            self._remind_pending_update(staged)

    def _remember_update_notes(self, staged):
        """
        Giữ lại ghi chú phát hành của bản đang chờ cài: cài xong Updater xóa gói chờ, lúc đó không còn chỗ nào
        để đọc. Lần mở phần mềm sau dùng ghi chú này cho thông báo "đã cập nhật lên phiên bản mới".
        """
        self._update_journal.remember_notes(staged.version, getattr(staged, "notes", ""))

    def _remind_pending_update(self, staged):
        """
        Bản mới chỉ được cài khi phần mềm thoát. Phần mềm nằm dưới khay hệ thống nhiều ngày thì bản mới cứ
        chờ mãi: quá UPDATE_PENDING_NOTICE_HOURS giờ kể từ lúc tải xong thì nhắc người đang đăng nhập thoát
        hẳn phần mềm. Hàm được gọi ở mỗi lượt kiểm tra cập nhật; thông báo có mã cố định nên chỉ hiện một dòng.
        """
        first_seen = self._staged_seen.setdefault(staged.version, time.monotonic())
        if self.permission is None or time.monotonic() - first_seen < UPDATE_PENDING_NOTICE_HOURS * 3600:
            return
        app_notices.pending_update_notice(staged.version).add_to(self.notifications)

    def _schedule_force_restart(self, staged):
        """Báo người dùng (bong bóng khay hệ thống) và hẹn giờ khởi động lại để cài bản vá khẩn."""
        if self._force_restart_pending:
            return              # Đã hẹn ở lượt kiểm tra trước
        self._force_restart_pending = True
        minutes = max(1, round(UPDATE_FORCE_RESTART_DELAY_MS / 60000))
        logger.info("Bản %s yêu cầu khởi động lại: sẽ khởi động lại sau %d phút", staged.version, minutes)
        message = (f"Đã tải bản cập nhật quan trọng {staged.version}. Phần mềm sẽ tự khởi động lại sau "
                   f"{minutes} phút, hãy lưu công việc đang làm.")
        if not self.tray.notify(message, APP_NAME_SYSTEM):
            # Chưa có biểu tượng khay: đang ở màn hình đăng nhập hoặc hộp thoại cấu hình CSDL. Lúc đó cửa sổ
            # chính đang ẩn nên hộp thoại phải gắn với cửa sổ ĐANG HIỆN, nếu không người dùng không được báo
            # gì mà phần mềm vẫn tự khởi động lại. Hộp thoại chặn giao diện cho tới khi bấm OK, nhưng đồng
            # hồ vẫn tính từ lúc này.
            parent = self._visible_window()
            if parent is not None:
                def show_notice():
                    try:
                        messagebox.showinfo("Cập nhật phần mềm", message, parent=parent)
                    except TclError:
                        pass    # Cửa sổ vừa đóng: bỏ qua, phần mềm vẫn khởi động lại đúng hẹn
                self.after(0, show_notice)
        self.after(UPDATE_FORCE_RESTART_DELAY_MS, self.restart_for_update)

    def _visible_window(self):
        """
        Cửa sổ đang hiện trên màn hình để gắn hộp thoại: hộp thoại cấu hình CSDL / màn hình đăng nhập nếu đang
        mở, không thì cửa sổ chính. Trả None khi mọi cửa sổ đang ẩn (chương trình nằm dưới khay hệ thống).
        """
        for window in (self._database_dialog, self._login_window, self):
            if window is None:
                continue
            try:
                if window.winfo_exists() and window.state() != "withdrawn":
                    return window
            except TclError:
                continue
        return None

    def restart_for_update(self):
        """Giao cho Updater cài bản đã tải rồi mở lại phần mềm; phần mềm này thoát ngay."""
        if self._closing or self._update_handed_off:
            return
        if self.update_service.spawn_apply(relaunch=True, app_args=sys.argv[1:]):
            self._update_handed_off = True
            self.on_closing(force_close=True)
        else:
            # Không giao được cho Updater (lý do đã nằm trong log): bỏ cờ để lượt kiểm tra cập nhật kế tiếp
            # báo và hẹn lại, thay vì im lặng mãi tới khi người dùng tự thoát phần mềm.
            self._force_restart_pending = False

    def _install_update_on_exit(self):
        """Phần mềm đang thoát mà có bản mới đã tải: Updater cài sau khi phần mềm tắt hẳn."""
        if self._update_handed_off:
            return
        try:
            staged = self.update_service.staged_update()
            if staged is not None:
                self._remember_update_notes(staged)
                self._update_handed_off = self.update_service.spawn_apply(relaunch=False)
        except Exception: # pylint: disable=broad-except
            logger.exception("Không giao được việc cài bản mới khi thoát")

    # ------------------------------------------------------------------
    # Điều hướng
    # ------------------------------------------------------------------
    def _user_can_access(self, nav_name: str) -> bool:
        """
        Lấy ra quyền hạn của người dùng với navigation hiện tại
        """
        item = self.nav_items.get(nav_name)
        if not item:
            return False
        return getattr(self, "permission", None) in item.required_permissions

    def _ensure_frame(self, nav_name: str):
        """
        Khởi tạo frame nếu chưa có (lazy).
        Chỉ hiển thị khi người dùng click vào nó, còn chưa click thì chưa khởi tạo
        """
        if nav_name in self.frames:
            return
        # Mọi frame nhận (parent, database_service); frame nào khai báo thêm `app_context` thì được truyền self.context
        self.frames[nav_name] = create_page(
            self.nav_items[nav_name], self, self.database_service, self.context)

    def _update_nav_button_colors(self, active: str):
        """Tô màu nút đang chọn, các nút khác trong suốt."""
        self.navigation_frame.set_active(active)

    @staticmethod
    def _call_page_hook(frame, hook_name: str):
        """Gọi on_show/on_hide của trang nếu trang có khai báo; lỗi trong hook không làm hỏng điều hướng."""
        hook = getattr(frame, hook_name, None)
        if callable(hook):
            try:
                hook()
            except Exception: # pylint: disable=broad-except
                logger.exception("Lỗi %s của trang %s", hook_name, type(frame).__name__)

    def show_nav(self, nav_name: str):
        """Handler duy nhất khi bấm bất kỳ nút nav nào."""
        # Kiểm tra quyền hạn người dùng
        if not self._user_can_access(nav_name):
            logger.warning("Người dùng không có quyền truy cập vào %s", nav_name)
            return self.denied_function()

        # Đang ở đúng trang này rồi thì không cần vẽ lại
        if nav_name == self.active_nav and nav_name in self.frames:
            return None

        # Đảm bảo frame đã tồn tại. Tạo trang lỗi thì giữ nguyên trang đang xem.
        try:
            self._ensure_frame(nav_name)
        except Exception: # pylint: disable=broad-except
            logger.exception("Không tạo được trang %s", nav_name)
            messagebox.showerror("Lỗi", f"Không mở được trang \"{nav_name}\".\nXem tệp log để biết chi tiết.", parent=self)
            return None

        # Ẩn frame cũ nếu có
        previous = self.frames.get(self.active_nav) if self.active_nav else None
        if previous is not None:
            previous.grid_forget()
            self._call_page_hook(previous, "on_hide")

        # Hiển thị frame. Nếu vừa đổi màn hình (DPI) mà trang này còn đang chờ co giãn ở nền thì
        # hoàn tất ngay để trang không hiện lên với tỉ lệ cũ.
        flush_pending_scaling(self)
        frame = self.frames[nav_name]
        # Hàng 1: ngay dưới thanh trên cùng (hàng 0)
        frame.grid(row=1, column=1, sticky="nsew")
        self.active_nav = nav_name
        self.top_bar.set_title(nav_name)
        self.top_bar.close_popups()
        self._update_nav_button_colors(nav_name)
        self._call_page_hook(frame, "on_show")
        logger.info("Người dùng đã truy cập vào %s", nav_name)
        return None

    def denied_function(self):
        """
        Hiển thị thông báo từ chối truy cập khi người dùng không có quyền truy cập vào chức năng.
        """
        messagebox.showwarning("Từ chối truy cập", "Bạn không có quyền truy cập vào chức năng này!", parent=self)

    # ------------------------------------------------------------------
    # Đóng ứng dụng
    # ------------------------------------------------------------------
    @property
    def closing(self) -> bool:
        """Ứng dụng đang hoặc đã đóng (destroy() đã được gọi)."""
        return self._closing

    def on_closing(self, force_close=False):
        """
        Đóng ứng dụng, hỏi xác nhận nếu không phải force_close.
        """
        if self._closing:
            return
        if not force_close and not messagebox.askokcancel(
                "Đóng ứng dụng", "Bạn có chắc chắn muốn thoát không?", parent=self):
            return
        self.destroy()

    def destroy(self):
        """
        Mọi đường thoát (kể cả callback cũ) đều dọn tài nguyên một lần.
        """
        if self._closing:
            return
        self._closing = True
        self._login_generation += 1
        self._login_pending = False
        # Phiên ngắn (không chọn ghi nhớ) chỉ sống trong lần chạy này: thu hồi trên CSDL trước khi thoát
        self._revoke_unremembered_session(self.current_auth)
        self.permission = None
        self.current_auth = None
        self.current_session_token = None

        # Dừng luồng theo dõi phiên và các luồng thông báo trước khi hủy giao diện. Chờ tối đa 1,5 giây để
        # thông báo chưa kịp lưu (vừa tới, vừa bấm "đã đọc") được ghi nốt xuống CSDL.
        self._stop_session_watch()
        self._stop_notifications(flush_timeout=1.5)
        self._clear_session_frames()
        self._destroy_login_window()
        dialog, self._database_dialog = self._database_dialog, None
        if dialog is not None:
            try:
                dialog.destroy()
            except TclError:
                pass
        # Dừng bộ lập lịch: chờ tối đa 2 giây cho công việc đang chạy dở
        try:
            self.scheduler.shutdown(wait=True, timeout=2.0)
        except Exception: # pylint: disable=broad-except
            logger.exception("Lỗi khi dừng bộ lập lịch")
        self.tray.stop()
        self.ui.stop()
        # Có bản mới đã tải sẵn -> Updater cài ngay sau khi phần mềm tắt hẳn
        self._install_update_on_exit()
        logger.info("Kết thúc chương trình %s", APP_NAME_SYSTEM)
        super().destroy()

    def _revoke_unremembered_session(self, auth: Optional[AuthSession]) -> None:
        """
        Thu hồi token của phiên KHÔNG ghi nhớ khi thoát app (chờ tối đa 3 giây, lỗi thì bỏ qua:
        token vẫn tự hết hạn sau SESSION_DAYS). Phiên ghi nhớ giữ nguyên để lần sau tự đăng nhập.
        """
        if auth is None or auth.remembered or not auth.token:
            return
        worker = threading.Thread(target=self.auth_adapter.revoke, args=(auth.token,),
                                  name="ExitRevoke", daemon=True)
        worker.start()
        worker.join(timeout=3.0)

    # ------------------------------------------------------------------
    # Cấu hình kết nối cơ sở dữ liệu (thông số chỉ lưu trên máy, không nằm trong mã nguồn)
    # ------------------------------------------------------------------
    def open_database_setup(self):
        """
        Mở hộp thoại "Cấu hình kết nối cơ sở dữ liệu".
        Được gọi khi máy chưa có cấu hình hợp lệ (lần chạy đầu tiên) hoặc khi người dùng bấm liên kết
        cấu hình trên màn hình đăng nhập. Chỉ dùng khi CHƯA đăng nhập.
        """
        if self._closing or self.permission is not None:
            return
        if self._database_dialog is not None:
            try:
                self._database_dialog.lift()
                self._database_dialog.focus_force()
            except TclError:
                pass
            return

        # Đóng màn hình đăng nhập (nếu đang mở) để không có hai cửa sổ cùng chờ nhập liệu
        self._login_generation += 1
        self._login_pending = False
        self._destroy_login_window()

        problem = self._database_problem
        if configuration_locked():
            # Cấu hình nhúng trong exe / cấu hình chung của máy đã KHÓA (--lock): người dùng không sửa
            # được (tệp của họ bị bỏ qua), nên báo lỗi để liên hệ quản trị viên thay vì mở hộp thoại.
            messagebox.showerror(
                "Cấu hình kết nối",
                "Kết nối cơ sở dữ liệu do quản trị viên thiết lập sẵn trong phần mềm"
                + (f" và hiện chưa dùng được:\n{problem}" if problem else ".")
                + "\n\nHãy liên hệ quản trị viên.", parent=self)
            self._on_database_setup_cancelled()
            return
        if isinstance(problem, DatabaseNotConfiguredError):
            message = ("Máy này chưa được cấu hình kết nối cơ sở dữ liệu. Hãy nhập thông số do quản trị "
                       "viên cung cấp (chỉ cần làm một lần).")
        elif problem is not None:
            message = f"Cấu hình kết nối hiện tại chưa dùng được: {problem}"
        else:
            message = ""
        try:
            self._database_dialog = DatabaseSetupDialog(
                self,
                settings=self._database_settings,
                message=message,
                on_saved=self._on_database_configured,
                on_cancel=self._on_database_setup_cancelled,
            )
        except Exception: # pylint: disable=broad-except
            logger.exception("Không mở được hộp thoại cấu hình kết nối cơ sở dữ liệu")
            self._database_dialog = None
            self._on_database_setup_cancelled()

    def _on_database_configured(self, settings: DatabaseSettings):
        """Người dùng đã lưu thông số kết nối mới: tạo lại dịch vụ CSDL rồi mở màn hình đăng nhập."""
        self._database_dialog = None
        if self._closing:
            return
        try:
            database = MyDatabase.from_settings(settings)
        except Exception as exc: # pylint: disable=broad-except
            logger.exception("Không khởi tạo được dịch vụ cơ sở dữ liệu từ thông số vừa lưu")
            messagebox.showerror("Cấu hình kết nối", f"Không dùng được thông số vừa lưu:\n{exc}", parent=self)
            self._database_settings = settings
            self._database_problem = DatabaseConfigError(str(exc))
            self.open_database_setup()
            return
        self._apply_database(database, settings)
        logger.info("Đã áp dụng cấu hình kết nối cơ sở dữ liệu mới (máy chủ %s)", settings.server)
        # Cấu hình vừa đổi: cho phép thử tự đăng nhập lại bằng phiên đã ghi nhớ
        self._allow_auto_login = True
        self.open_window_login()

    def _on_database_setup_cancelled(self):
        """Đóng hộp thoại cấu hình mà không lưu: chưa có CSDL thì không thể dùng tiếp chương trình."""
        self._database_dialog = None
        if self._closing:
            return
        if self.database_service is None:
            self.on_closing(force_close=True)
        else:
            self.open_window_login()

    def _apply_database(self, database, settings: DatabaseSettings):
        """Đổi dịch vụ CSDL dùng chung ở mọi nơi đang giữ tham chiếu tới nó."""
        self.database_service = database
        self._database_settings = settings
        self._database_problem = None
        self.auth_adapter = DatabaseAuthAdapter(database)
        self.context.database = database

    def _request_database_setup(self, generation):
        """Liên kết "Cấu hình kết nối CSDL" trên màn hình đăng nhập (bỏ qua nếu thuộc lượt đăng nhập cũ)."""
        if generation == self._login_generation and self._login_pending:
            self.open_database_setup()

    # ------------------------------------------------------------------
    # Đăng nhập
    # ------------------------------------------------------------------
    def _destroy_login_window(self):
        """
        Đóng cửa sổ đăng nhập nếu đang mở, và đặt self._login_window = None.
        """
        window, self._login_window = self._login_window, None
        if window is not None:
            try:
                if window.winfo_exists():
                    window.destroy()
            except TclError:
                pass

    def open_window_login(self):
        """
        Mở cửa sổ đăng nhập nếu chưa có, hoặc đưa lên trước nếu đang mở.
        """
        if self._closing:
            return
        if self.database_service is None:
            # Chưa có kết nối CSDL thì chưa thể đăng nhập: quay về bước cấu hình
            self.open_database_setup()
            return
        if self._login_pending:
            if self._login_window is not None:
                try:
                    self._login_window.deiconify()
                    self._login_window.lift()
                    self._login_window.focus_force()
                except TclError:
                    pass
            return

        self._login_generation += 1
        generation = self._login_generation
        self._login_pending = True

        # Callback chỉ đưa việc vào hàng đợi giao diện: an toàn cả khi LoginWindow gọi từ worker.
        try:
            self._login_window = LoginWindow(
                self,
                lambda auth: self.ui.post(self._on_login_result, generation, auth),
                lambda: self.ui.post(self._on_login_closed, generation),
                software_name=APP_NAME_SYSTEM,
                auto_login=self._allow_auto_login,
                session_store=self.session_store,
                database_service=self.database_service,
                # Ẩn liên kết "⚙ Cấu hình kết nối CSDL" khi quản trị viên đã khóa cấu hình chung của máy
                on_configure_database=(
                    (lambda: self.ui.post(self._request_database_setup, generation))
                    if ALLOW_DATABASE_SETUP_FROM_LOGIN
                    and not configuration_locked() else None),
            )
            # LoginWindow có thể đã khởi tạo store khi main chưa khởi tạo được.
            self.session_store = self._login_window.store
            self._allow_auto_login = False
        except Exception:
            self._login_pending = False
            raise

    def _on_login_result(self, generation, auth):
        """Kết quả đăng nhập từ LoginWindow; bỏ qua nếu thuộc một lượt đăng nhập cũ."""
        if generation == self._login_generation and self._login_pending:
            self.login_success(auth)

    def _on_login_closed(self, generation):
        """Người dùng đóng cửa sổ đăng nhập khi chưa đăng nhập."""
        if generation == self._login_generation and self._login_pending:
            self.close_login_window()

    def login_success(self, auth):
        """
        Sau khi đăng nhập:
        - Lưu quyền
        - Gọi kiểm tra cập nhật
        - Ẩn/hiện các nút nav theo quyền
        - Mặc định mở tab hợp lệ đầu tiên
        """
        if self._closing or not self._login_pending:
            return

        # Đánh dấu đăng nhập thành công và hủy cửa sổ đăng nhập
        self._login_pending = False
        self._destroy_login_window()

        # Không trả về thông tin phiên đăng nhập thì báo lỗi
        if not isinstance(auth, AuthSession):
            raise TypeError("LoginWindow phải trả AuthSession")

        self.current_auth = auth
        self.current_session_token = auth.token
        self.permission = auth.permission
        # Thanh trên cùng: hiện tài khoản vừa đăng nhập; bắt đầu lấy thông báo từ máy chủ (nếu đã cấu hình)
        self.top_bar.set_user(auth.email, auth.permission)
        self._start_notifications()
        self._add_login_notices(auth)
        # Từ lúc này phần mềm tự kiểm tra phiên của mình: bị đăng xuất từ xa thì về màn hình đăng nhập ngay
        self._start_session_watch()
        self.deiconify()
        # Tạo tray_icon cho phần mềm nếu đã login thành công
        self.create_tray_icon()
        # Cập nhật phần mềm chạy ngầm định kỳ từ lúc mở ứng dụng (xem _periodic_update_check)

        # Ẩn/hiện nút theo quyền
        first_allowed = self.navigation_frame.apply_permissions(self._user_can_access)

        # Mặc định mở tab đầu tiên mà người dùng được vào
        if first_allowed:
            self.show_nav(first_allowed)
        else:
            # Không có quyền vào mục nào -> thoát
            self.denied_function()
            self.on_closing(force_close=True)

    def close_login_window(self):
        """
        Xử lý khi cửa sổ đăng nhập bị đóng mà chưa đăng nhập thành công.
        """
        self.on_closing(force_close=True)

    # ------------------------------------------------------------------
    # Ẩn/hiện cửa sổ và khay hệ thống
    # ------------------------------------------------------------------
    def on_quit(self):
        """
        Gọi khi người dùng chọn "Đóng chương trình" từ tray icon.
        """
        self.ui.post(self.on_closing, True)

    def _on_close_button(self):
        """
        Người dùng bấm nút X của cửa sổ chính.
        - CLOSE_BUTTON_ACTION = "tray": thu xuống khay hệ thống; chương trình VẪN CHẠY NỀN để thực hiện
          các tác vụ đã lập lịch (vẫn thấy tiến trình trong Task Manager - đây là chủ ý).
        - CLOSE_BUTTON_ACTION = "exit": hỏi xác nhận rồi thoát hẳn.
        """
        if CLOSE_BUTTON_ACTION == "exit":
            self.on_closing()
        else:
            self.hide_window()

    def hide_window(self):
        """
        Ẩn cửa sổ chính, nếu chưa có tray icon thì tạo tray icon trước.
        """
        if self._closing:
            return
        if self.permission is None:
            self.open_window_login()
            return
        # Không ẩn app khi chưa có icon để mở lại.
        if not self.tray.ready:
            self.create_tray_icon()
            return
        self.top_bar.close_popups()
        self.withdraw()
        # Lần đầu thu xuống khay trong phiên: nhắc rằng chương trình vẫn đang chạy và cách thoát hẳn
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.tray.notify(
                f"{APP_NAME_SYSTEM} vẫn đang chạy ở khay hệ thống để thực hiện các tác vụ đã lập lịch. "
                "Muốn thoát hẳn: bấm chuột phải vào biểu tượng rồi chọn \"Đóng chương trình\".",
                APP_NAME_SYSTEM)

    def restore_window(self):
        """
        Khôi phục cửa sổ chính (từ khay hệ thống, hoặc khi người dùng mở chương trình lần thứ hai).
        Chưa đăng nhập thì đưa cửa sổ đăng nhập lên trước.
        """
        if self._closing:
            return
        if self.permission is None:
            self.open_window_login()
            return
        self.deiconify()
        self.lift()
        try:
            self.focus_force()
        except TclError:
            pass

    def quit_app_from_tray_icon(self):
        """
        Gọi khi người dùng chọn "Đóng chương trình" từ tray icon.
        """
        self.on_quit()

    def create_tray_icon(self):
        """Gọi nhiều lần vẫn chỉ có một icon/thread hoạt động."""
        if self._closing:
            return
        self.tray.start()

    def _on_tray_failed(self):
        """Không chạy được biểu tượng khay: giữ cửa sổ mở để người dùng không mất chương trình."""
        if self._closing:
            return
        self.restore_window()
        messagebox.showwarning("Khay hệ thống", "Không thể chạy biểu tượng khay. Cửa sổ được giữ mở.", parent=self)


def _install_exception_hooks():
    """Ghi vào log mọi lỗi chưa được bắt ở luồng chính và các luồng nền."""
    def log_unhandled(exc_type, exc_value, exc_traceback):
        logger.critical("Lỗi chưa được xử lý", exc_info=(exc_type, exc_value, exc_traceback))

    def log_thread_error(args):
        if args.exc_type is SystemExit:
            return
        thread_name = args.thread.name if args.thread is not None else "?"
        logger.error("Lỗi chưa được xử lý trong luồng %s", thread_name,
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = log_unhandled
    threading.excepthook = log_thread_error


def _show_fatal_error(message: str):
    """Báo lỗi nghiêm trọng lúc khởi động (khi chưa có cửa sổ chính)."""
    try:
        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror(APP_NAME_SYSTEM, message, parent=root)
        root.destroy()
    except Exception: # pylint: disable=broad-except
        logger.exception("Không hiển thị được hộp thoại báo lỗi khởi động")


def _discard_broken_window():
    """
    App.__init__() lỗi giữa chừng: hủy cửa sổ dở dang để nó không nằm trơ trên màn hình cạnh hộp thoại báo
    lỗi, và để bộ lập lịch (nếu đã chạy) dừng lại.
    """
    root = getattr(tkinter, "_default_root", None)
    if root is None:
        return
    try:
        root.destroy()              # App.destroy(): dọn đầy đủ nếu lỗi xảy ra ở cuối __init__
    except Exception: # pylint: disable=broad-except
        # Lỗi xảy ra sớm nên App.destroy() thiếu thứ để dọn: hủy thẳng cửa sổ bằng lớp cơ sở
        logger.debug("Không dọn được cửa sổ dở dang theo cách đầy đủ, hủy trực tiếp", exc_info=True)
        try:
            (ctk.CTk if isinstance(root, ctk.CTk) else tkinter.Tk).destroy(root)
        except Exception: # pylint: disable=broad-except
            logger.debug("Không hủy được cửa sổ dở dang", exc_info=True)


def run_app():
    """
    Kiểm tra xem ứng dụng đã chạy chưa, nếu đã chạy thì không mở lại.
    Nếu chưa chạy thì mở ứng dụng.
    """
    # Cờ nội bộ do Updater thêm vào; gỡ khỏi sys.argv để không truyền tiếp cho lần mở lại sau
    skip_update = pop_skip_update_flag(sys.argv)
    try:
        # APP_MUTEX_NAME giống như ID của ứng dụng, nếu mở 1 ID 2 lần là bị chặn
        with single_instance(APP_MUTEX_NAME):
            # Chỉ cấu hình logging khi chắc chắn đây là phiên duy nhất.
            # Đổi thành logging.DEBUG khi cần xem log chi tiết.
            setup_logging(logging.INFO)
            _install_exception_hooks()

            # Có bản mới đã tải sẵn (ví dụ lần trước máy bị tắt ngang) -> cài trước khi mở giao diện.
            # Updater chờ tiến trình này thoát, cài xong tự mở lại phần mềm. Khi Updater cài lỗi, nó
            # mở lại phần mềm kèm --skip-update để không lặp lại vòng này.
            if apply_on_startup(_load_update_service(), sys.argv[1:], skip=skip_update):
                return 0

            # Thông số kết nối CSDL không nằm trong mã nguồn. Thứ tự nạp (services/db_config.py):
            #   biến môi trường/.env  >  tệp của máy trong %APPDATA%  >  tệp mặc định đi kèm chương trình
            # Chưa có cấu hình hợp lệ (lần chạy đầu tiên, đổi máy, mật khẩu không giải mã được...) thì
            # ứng dụng mở hộp thoại "Cấu hình kết nối cơ sở dữ liệu" thay cho màn hình đăng nhập.
            database_settings, database_problem = DatabaseSettings.load_draft()
            database_service = None
            if database_problem is None:
                try:
                    database_service = MyDatabase.from_settings(database_settings)
                except Exception as exc: # pylint: disable=broad-except
                    # Lỗi không sửa được bằng hộp thoại cấu hình (ví dụ máy chưa cài ODBC Driver)
                    logger.exception("Không khởi tạo được dịch vụ cơ sở dữ liệu")
                    _show_fatal_error(
                        "Không thể khởi động phần mềm.\n"
                        f"{exc}\n\n"
                        "Hãy kiểm tra ODBC Driver for SQL Server và cấu hình kết nối cơ sở dữ liệu.")
                    return 1
            else:
                logger.warning("Chưa có cấu hình kết nối cơ sở dữ liệu dùng được: %s", database_problem)

            try:
                app = App(database_service, database_settings=database_settings,
                          database_problem=database_problem)
            except Exception as exc: # pylint: disable=broad-except
                # Lỗi khi dựng cửa sổ chính (thiếu tệp ảnh, một thành phần giao diện lỗi...). Không bắt ở đây
                # thì chương trình tắt im lặng: người dùng nhấp đúp mà không thấy gì, chỉ có dòng trong log.
                logger.exception("Không khởi tạo được cửa sổ chính")
                _discard_broken_window()
                _show_fatal_error(
                    "Không thể khởi động phần mềm.\n"
                    f"{type(exc).__name__}: {exc}\n\n"
                    "Chi tiết nằm trong tệp log. Hãy liên hệ bộ phận IT.")
                return 1
            if app.closing:
                # Ứng dụng đã tự đóng ngay trong lúc khởi tạo: cấu hình CSDL bị khóa mà không dùng được
                # (người dùng đã được báo bằng hộp thoại). Cửa sổ không còn nên không chạy vòng lặp sự kiện.
                return 1
            # Lắng nghe yêu cầu "hiện cửa sổ" từ lần mở chương trình thứ hai
            activation = ActivationSignal(ACTIVATION_SIGNAL_NAME)
            activation.listen(lambda: app.ui.post(app.restore_window))
            try:
                app.mainloop()
            finally:
                activation.close()
                app.destroy()
    except AlreadyRunningError as exc:
        # Phiên khác đang chạy (thường đang ẩn dưới khay hệ thống): yêu cầu nó hiện cửa sổ lên
        if not ActivationSignal.notify(ACTIVATION_SIGNAL_NAME):
            print(exc)
        return 0
    return 0

# Ví dụ chạy thử:
if __name__ == "__main__":
    multiprocessing.freeze_support()
    # Lệnh quản trị cấu hình kết nối dùng chung cho cả máy (không mở giao diện), ví dụ:
    #   DucQuan.exe --provision-db D:\db_provision.json --lock      (cần Run as administrator)
    #   DucQuan.exe --show-machine-db  |  DucQuan.exe --remove-machine-db
    # Xem services/db_machine_config.py.
    # Updater chạy thử bản mới ngay sau khi thay tệp (xem services/update_service.py): chỉ kiểm tra
    # mọi module/trang/ảnh nạp được rồi thoát, KHÔNG mở giao diện, không chạm CSDL.
    if SELF_TEST_FLAG in sys.argv[1:]:
        sys.exit(run_self_test(
            resources=[path for path in IMAGE.values() if isinstance(path, str)],
            loaders=[item.frame_loader for item in build_nav_items().values() if item.frame_loader]))
    if db_machine_config.wants_cli(sys.argv[1:]):
        # redirect_std=False: kết quả phải hiện trên cửa sổ dòng lệnh, không chỉ trong tệp log
        setup_logging(logging.INFO, redirect_std=False)
        sys.exit(db_machine_config.run_cli(sys.argv[1:]))
    # Lệnh quản trị kho khóa bí mật dùng chung cho cả máy (mật khẩu email, tài khoản dịch vụ...), ví dụ:
    #   DucQuan.exe --provision-secrets D:\secrets_provision.json --delete-source   (cần Run as administrator)
    #   DucQuan.exe --show-machine-secrets  |  DucQuan.exe --remove-machine-secrets
    # Xem services/secret_cli.py và docs/HUONG_DAN_KHOA_BI_MAT.md.
    if secret_cli.wants_cli(sys.argv[1:]):
        setup_logging(logging.INFO, redirect_std=False)
        sys.exit(secret_cli.run_cli(sys.argv[1:]))
    # Tắt hỗ trợ HIGH DPI của customtkinter, tuy nhiên nếu kích thước màn hình lớn hơn 100% khiến giao diện bị mờ
    # chức năng này tự động bật, và có thể làm co giãn kích thước theo độ phân giải màn hình, cũng gây ra lỗi chữ bé hơn trong các treeview được đặt vào frame
    # ctk.deactivate_automatic_dpi_awareness()
    # Kiểm tra xem ứng dụng đã chạy chưa, nếu đã chạy thì không mở lại
    sys.exit(run_app())
