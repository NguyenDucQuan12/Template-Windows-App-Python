# Trang Trò chuyện (giao diện)

Trang "Trò chuyện" cho phép người dùng hỏi đáp với Chatbot (một máy chủ riêng, địa chỉ lấy từ `CHATBOT_API_URL` trong `.env`) ngay trong phần mềm. Phần giao diện gồm hai tệp: `chat_window.py` là trang chính (điều phối kết nối, danh sách cuộc trò chuyện, gửi câu hỏi, nhận câu trả lời dần từng mẩu) và `chat_widgets.py` là các khối giao diện nhỏ cùng hàm định dạng giờ, nguồn trích. Việc gọi mạng nằm ở `src/services/chatbot_client.py`, việc vẽ Markdown nằm ở `src/gui/markdown_view.py` (xem `08b_markdown_va_chatbot_client.md`).

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/chat_window.py`](../../src/gui/chat_window.py) | 965 | Trang Trò chuyện `ChatPage`: kết nối, danh sách, gửi/nhận, lỗi, đổi tên, lưu trữ |
| [`src/gui/chat_widgets.py`](../../src/gui/chat_widgets.py) | 389 | Thanh thông báo, danh sách cuộc trò chuyện, ô nhập, hàm định dạng giờ/nguồn |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/gui/chat_window.py`

**Vai trò.** Đây là trang "Trò chuyện" của phần mềm: người dùng hỏi, Chatbot (một máy chủ riêng) trả lời dần từng mẩu chữ. Lớp `ChatPage` kế thừa `BasePage` ([`src/gui/base_page.py`](../../src/gui/base_page.py)). Trang được tạo lười: `build_nav_items()` trong [`src/gui/navigation.py`](../../src/gui/navigation.py) khai báo `frame_loader=_load_chat_page`, hàm này chỉ `import gui.chat_window` khi người dùng bấm vào mục Trò chuyện lần đầu. Trang dựa vào `ChatbotClient` ([`src/services/chatbot_client.py`](../../src/services/chatbot_client.py)) để gọi mạng, `MarkdownRenderer` ([`src/gui/markdown_view.py`](../../src/gui/markdown_view.py)) để vẽ câu trả lời, và ba khối giao diện con trong [`src/gui/chat_widgets.py`](../../src/gui/chat_widgets.py).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Hằng số, `CONNECTION`, `_Ask` | 51–91 | Thông số, bảng trạng thái kết nối, dữ liệu một câu hỏi đang xử lý |
| `ChatPage.__init__` | 96–128 | Trạng thái ban đầu, dựng giao diện |
| `_build_sidebar`, `_build_chat_area` | 131–202 | Cột trái (danh sách) và vùng chat bên phải |
| `_set_scaling`, `_set_appearance_mode` | 205–215 | Đổi DPI / sáng-tối thì vẽ lại phần Markdown |
| `on_show`, `on_hide`, `cleanup` | 218–231 | Vòng đời trang |
| `connect`, `refresh`, `_on_connected`, `_schedule_retry` | 234–297 | Kết nối, thử lại tự động |
| `_handle_error`, `_notify`, `_flash`, `_refresh_controls` | 300–392 | Xử lý lỗi, thông báo, bật/tắt nút |
| `_watch_scroll`, `_write`, `_draw_*` | 395–497 | Khung hội thoại: cuộn, vẽ câu hỏi/trả lời |
| `load_conversations`, `_describe`, `_touch` | 524–604 | Danh sách cuộc trò chuyện, chế độ admin |
| `new_conversation`, `open_conversation`, `_show_conversation` | 607–692 | Mở / tạo cuộc trò chuyện |
| `send`, `_start`, `_ask_worker`, `_on_stream_event`, `_redraw_stream`, `_tick` | 695–823 | Gửi câu hỏi, nhận stream, vẽ lại có giãn nhịp |
| `_on_answer_done`, `stop`, `_on_answer_error`, `_fail`, `_retry`, `_edit` | 834–916 | Kết thúc, dừng, lỗi, hỏi lại |
| `rename_current`, `archive_current` | 922–965 | Đổi tên, lưu trữ |

### Dòng 1–26 — Docstring đầu tệp

```python
# ◄ toàn bộ docstring này là bản mô tả hành vi của trang: xác thực bằng token phiên, xử lý lỗi, chế độ admin xem tất cả, cấu hình CHATBOT_API_URL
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
```

Hai điểm quan trọng từ docstring: (1) trang **không có màn hình đăng nhập riêng**, nó dùng lại token của phiên đăng nhập phần mềm, còn máy chủ Chatbot tự tra token đó trong CSDL của app để biết người dùng là ai; (2) mọi lệnh gọi mạng chạy ở luồng nền qua `self._call`, giao diện chỉ được cập nhật trên luồng giao diện qua `self.ui`.

### Dòng 27–49 — Import và logger

```python
from __future__ import annotations  # ◄ cho phép dùng kiểu gợi ý ngay cả khi tên lớp khai báo phía sau (đánh giá chậm kiểu)

import logging
import threading  # ◄ luồng nền; ở đây chỉ dùng `threading.Event` làm cờ "bấm Dừng"
import time  # ◄ `time.monotonic()` đo thời gian chờ, không bị ảnh hưởng khi người dùng chỉnh đồng hồ
import tkinter as tk  # ◄ Tk gốc: `tk.Menu` (menu chuột phải) và `tk.TclError`
from dataclasses import dataclass, field  # ◄ `dataclass`/`field` để khai báo gọn lớp `_Ask`
from datetime import datetime  # ◄ `datetime` dùng ghi giờ hỏi và giờ hoạt động cuối của cuộc trò chuyện
from typing import Any, Callable, Dict, List, Optional

import customtkinter as ctk  # ◄ CustomTkinter, bộ widget giao diện của cả phần mềm

from gui.app_toplevel import AppInputDialog  # ◄ hộp thoại hỏi một dòng chữ của ứng dụng, dùng ở nút "Đổi tên"
from gui.base_page import BasePage  # ◄ lớp cơ sở có sẵn `run_async`, `ui`, `later`, `debounce`...
# ◄ các hằng số màu, giới hạn và hàm định dạng dùng chung với `chat_widgets.py`
from gui.chat_widgets import (HOVER_COLOR, MAX_QUESTION, MUTED_COLOR, NO_TITLE, TEXT_COLOR, Composer,
                              ConversationList, NoticeBar, format_sources, format_time)
from gui.dpi import get_scaling  # ◄ tỉ lệ DPI hiện tại của cửa sổ, để co giãn chữ Markdown
from gui.markdown_view import MarkdownRenderer  # ◄ bộ dựng Markdown trong ô Text của Tk
# ◄ các loại lỗi riêng của máy khách Chatbot, để mỗi loại có cách xử lý riêng
from services.chatbot_client import (ChatbotAuthError, ChatbotClient, ChatbotClosed, ChatbotConfigError,
                                     ChatbotError, ChatbotNotFound, ChatbotUnavailable)
from utils.constants import COLOR, PERMISSION  # ◄ `COLOR` bảng màu chung, `PERMISSION` các mức quyền (Admin, User, Guest)

logger = logging.getLogger(__name__)  # ◄ logger riêng của tệp; lỗi cố ý ghi gọn, không ghi nội dung hội thoại
```

### Dòng 51–75 — Hằng số, câu gợi ý, bảng trạng thái kết nối

```python
TITLE_MAX = 60                      # tiêu đề tự đặt = 60 ký tự đầu của câu hỏi đầu tiên  # ◄ ký tự đầu của câu hỏi đầu tiên làm tiêu đề tự đặt
HISTORY_TURNS = 30                  # mở một cuộc trò chuyện: chỉ tải bấy nhiêu lượt gần nhất trước  # ◄ số lượt gần nhất tải khi mở cuộc trò chuyện (muốn xem hết thì bấm "Tải các tin nhắn cũ hơn")
STREAM_REDRAW_MS = 90               # vẽ lại câu trả lời đang stream: nhanh nhất ~11 lần/giây  # ◄ chu kỳ vẽ lại câu đang stream: tối thiểu 90 ms, tức tối đa khoảng 11 lần mỗi giây
SLOW_SECONDS = 60                   # chờ lâu hơn thì nhắc người dùng có thể bấm Dừng  # ◄ sau 60 giây chưa có chữ nào thì nhắc người dùng có thể bấm Dừng
RETRY_SECONDS = (10, 20, 40, 60)    # khoảng cách giữa các lần tự kết nối lại  # ◄ tuple độ trễ (giây) giữa các lần tự thử kết nối lại; lần cuối (60 s) lặp mãi

# Câu gợi ý ở màn hình trống (bấm vào thì điền sẵn vào ô nhập, chưa gửi)
SUGGESTIONS = (  # ◄ câu gợi ý ở màn hình chào, bấm vào thì điền vào ô nhập (chưa gửi)
    "Bạn có thể giúp tôi những việc gì?",
    "Bạn có thể tra cứu những tài liệu và dữ liệu nào?",
    "Tóm tắt giúp tôi nội dung chính của tài liệu ",  # ◄ có dấu cách cuối câu: code gợi ý hiển thị thêm "..." để báo là câu cần gõ tiếp
)

# Trạng thái kết nối -> (màu chấm, chữ)
CONNECTION = {  # ◄ từ trạng thái kết nối sang (màu chấm, chữ hiển thị)
    "idle": (COLOR["DISABLED_COLOR"], "Chưa kết nối"),
    "connecting": (COLOR["WARNING_COLOR"], "Đang kết nối..."),
    "ok": (COLOR["SUCCESS_COLOR"], "Đã kết nối"),
    "offline": (COLOR["ERROR_COLOR"], "Mất kết nối"),
    "auth": (COLOR["ERROR_COLOR"], "Cần đăng nhập lại"),
    "config": (COLOR["ERROR_COLOR"], "Chưa cấu hình đúng"),
}

QUESTION_MARK = "question_start"    # mốc đầu câu hỏi cuối cùng (để vẽ lại khi hỏi lại)  # ◄ tên mốc (mark) của Tk đặt ở đầu câu hỏi cuối cùng, để xóa-vẽ lại khi "Thử lại"
ANSWER_MARK = "answer_start"        # mốc đầu câu trả lời đang stream  # ◄ mốc đầu câu trả lời đang stream; mỗi lần vẽ lại xóa từ mốc này tới cuối
```

`COLOR[...]` lấy từ [`src/utils/constants.py`](../../src/utils/constants.py). Sáu trạng thái trong `CONNECTION` là tập đóng: `_set_connection` tra thẳng bảng này nên thêm trạng thái mới phải thêm cả vào đây.

### Dòng 78–91 — `_Ask`: dữ liệu một câu hỏi đang xử lý

```python
# ◄ `@dataclass(eq=False)`: tự sinh `__init__` từ các trường; `eq=False` để so sánh `ask is self._ask` và dùng làm khóa theo danh tính, không so theo giá trị
@dataclass(eq=False)
class _Ask:  # ◄ lớp bọc mọi thứ về một lượt hỏi: câu hỏi, cuộc trò chuyện, phần đã trả lời, trạng thái
    """Một câu hỏi đang được trả lời (hoặc vừa lỗi)."""

    question: str
    conversation_id: Optional[str]
    # ◄ client dùng lúc hỏi; giữ lại vì `self.client` có thể bị thay khi nạp lại cấu hình
    client: ChatbotClient                               # client đã dùng để hỏi (cấu hình có thể được nạp lại)
    text: str = ""                                      # phần câu trả lời đã nhận  # ◄ phần câu trả lời đã nhận (nối dần từ các sự kiện `delta`)
    status: str = "Đang gửi câu hỏi..."  # ◄ dòng trạng thái ban đầu khi chưa có chữ
    started: float = field(default_factory=time.monotonic)  # ◄ thời điểm bắt đầu (đồng hồ đơn điệu) để đếm số giây chờ
    asked_at: datetime = field(default_factory=datetime.now)  # ◄ giờ thật (đồng hồ treo tường) để in cạnh câu hỏi
    stop: threading.Event = field(default_factory=threading.Event)  # ◄ `threading.Event`: cờ an toàn giữa các luồng; luồng nền hỏi cờ này để biết có bị bấm Dừng chưa
    failure: str = ""                                   # lý do không có câu trả lời trọn vẹn  # ◄ lý do lỗi, để vẽ dòng cảnh báo và để nút "Thử lại" biết đã lỗi

```

**Vì sao viết như vậy.** Mỗi câu hỏi là một đối tượng `_Ask` riêng. Các callback từ luồng nền luôn kèm `ask` và so với `self._ask`: nếu không còn là câu hiện tại (đã bấm Dừng, đã chuyển cuộc) thì kết quả muộn bị bỏ.

### Dòng 93–128 — `ChatPage.__init__`: trạng thái ban đầu

```python
class ChatPage(BasePage):
    """Trang hỏi đáp với Chatbot."""

    def __init__(self, parent, database_service=None, app_context=None):  # ◄ `parent` là khung chứa trang, `database_service` là kết nối CSDL dùng chung, `app_context` chứa phiên đăng nhập và quyền
        super().__init__(parent, database_service, app_context=app_context)  # ◄ khởi tạo `BasePage` (tạo bộ điều phối giao diện, danh sách `after`, v.v.)
        self.client: Optional[ChatbotClient] = None  # ◄ máy khách Chatbot; `None` tới khi `connect()` tạo từ `.env`
        self.conversations: List[Dict[str, Any]] = []  # ◄ các cuộc trò chuyện đang hiện ở cột trái (danh sách các từ điển do server trả)
        self.current_id: Optional[str] = None  # ◄ mã cuộc trò chuyện đang mở; `None` = màn hình chào / cuộc mới chưa tạo trên server
        # ◄ thông tin người dùng từ server (`/me`)
        self.me: Optional[Dict[str, Any]] = None          # kết quả /me (ai đang dùng, có quyền admin xem không)
        self.admin_allowed = False  # ◄ server cho phép chế độ admin xem tất cả (cần cả quyền Admin trong app)
        self.admin_mode = False  # ◄ công tắc "Xem tất cả" đang bật
        self.connection = "idle"  # ◄ một trong sáu khóa của `CONNECTION`
        self._visible = False  # ◄ trang đang được hiển thị (để chỉ tự kết nối lại khi người dùng đang nhìn thấy)
        self._read_only = False                             # đang xem hội thoại người khác (admin)  # ◄ đang xem hội thoại của người khác nên không được hỏi tiếp
        # ◄ cuộc trò chuyện đang mở đã lưu trữ hoặc hết hạn
        self._closed = False                                # cuộc trò chuyện đang mở đã lưu trữ/hết hạn
        self._user_labels: Dict[str, str] = {}              # "app:<UserId>" -> "Tên (email)"  # ◄ tra tên chủ hội thoại cho admin
        self._ask: Optional[_Ask] = None                    # câu đang chờ trả lời  # ◄ câu hỏi đang chờ trả lời (tối đa một)
        # ◄ câu vừa lỗi, nằm cuối khung chat để còn nút "Thử lại"
        self._failed: Optional[_Ask] = None                 # câu vừa lỗi, nằm cuối khung (còn nút Thử lại)
        self._view = 0                                      # số thứ tự nội dung đang xem  # ◄ số thứ tự "lần mở nội dung": kết quả tải về muộn của lần mở cũ bị bỏ qua
        self._list_request = 0  # ◄ số thứ tự lần tải danh sách, cùng mục đích
        self._retry_id: Optional[str] = None  # ◄ id `after` của lần tự kết nối lại đang hẹn
        self._retry_count = 0  # ◄ đã tự thử lại mấy lần (chọn độ trễ trong `RETRY_SECONDS`)
        self._redraw_id: Optional[str] = None  # ◄ id `after` của lần vẽ stream đang hẹn
        self._redraw_cost = 0.0                             # giây của lần vẽ gần nhất  # ◄ thời gian lần vẽ stream gần nhất; dùng để giãn nhịp vẽ khi câu trả lời dài
        self._notice_about_connection = False  # ◄ thông báo đang hiện là về kết nối (để biết khi nào được phép ẩn)
        # ◄ tới thời điểm này dòng trạng thái còn giữ thông báo ngắn, `_tick` không ghi đè
        self._flash_until = 0.0                             # tới lúc này thì dòng trạng thái còn giữ thông báo ngắn

        self.grid_columnconfigure(1, weight=1)  # ◄ cột 1 (vùng chat) giãn theo bề ngang; cột 0 (cột trái) rộng cố định
        self.grid_rowconfigure(0, weight=1)  # ◄ hàng 0 giãn theo chiều dọc
        self._build_sidebar()  # ◄ dựng cột trái
        self._build_chat_area()  # ◄ dựng vùng chat
        self._text = self.messages._textbox                 # pylint: disable=protected-access  # ◄ lấy ô `tk.Text` thật bên trong `CTkTextbox` để thao tác thẻ/mốc
        # ◄ tạo bộ dựng Markdown cho ô Text, theo DPI và chế độ sáng/tối hiện tại
        self.md = MarkdownRenderer(self._text, scaling=get_scaling(self), mode=ctk.get_appearance_mode())
        self._watch_scroll()  # ◄ gắn bộ theo dõi vị trí cuộn
        self._show_welcome()  # ◄ vẽ màn hình chào
        self._refresh_controls()  # ◄ bật/tắt nút theo trạng thái ban đầu
```

`_set_scaling` và `_set_appearance_mode` (dòng 205–215) có thể bị CustomTkinter gọi ngay trong lúc `super().__init__` đang chạy, trước khi `self.md` tồn tại; vì vậy chúng dùng `getattr(self, "md", None)`.

### Dòng 130–157 — `_build_sidebar`: cột trái

```python
    # ------------------------------------------------------------ giao diện
    def _build_sidebar(self) -> None:
        side = ctk.CTkFrame(self, width=280)  # ◄ khung cột trái rộng 280 điểm
        side.grid(row=0, column=0, sticky="nsew", padx=(10, 5), pady=10)  # ◄ đặt vào cột 0, lề trái 10, lề phải 5
        # ◄ `grid_propagate(False)`: khung giữ bề rộng đã đặt, không co theo nội dung bên trong
        side.grid_propagate(False)                          # giữ nguyên bề rộng, không co theo nội dung
        side.grid_rowconfigure(2, weight=1)  # ◄ hàng 2 (danh sách) giãn hết chiều cao còn lại
        side.grid_columnconfigure(0, weight=1)

        # ◄ nút tạo cuộc trò chuyện mới, gọi `new_conversation`
        self.new_button = ctk.CTkButton(side, text="+  Cuộc trò chuyện mới", height=36, command=self.new_conversation)
        self.new_button.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        # Chỉ hiện khi server cho phép (grid trong _on_connected)  # ◄ công tắc admin được tạo nhưng chưa `grid`; chỉ hiện khi server cho phép
        # ◄ công tắc "Xem tất cả", đổi trạng thái gọi `_toggle_admin`
        self.admin_switch = ctk.CTkSwitch(side, text="Xem tất cả (admin – kiểm thử)", command=self._toggle_admin,
                                          progress_color=COLOR["DANGER_BUTTON_COLOR"])
        self.list = ConversationList(side, on_open=self.open_conversation, describe=self._describe)  # ◄ danh sách cuộc trò chuyện (khối `ConversationList`); bấm một mục thì gọi `open_conversation`, `describe` tạo dòng thứ hai của mục
        self.list.grid(row=2, column=0, sticky="nsew")

        footer = ctk.CTkFrame(side, fg_color="transparent")  # ◄ chân cột: chấm trạng thái, chữ trạng thái, nút làm mới
        footer.grid(row=3, column=0, sticky="ew", padx=8, pady=(4, 6))
        footer.grid_columnconfigure(1, weight=1)
        self.connection_dot = ctk.CTkLabel(footer, text="●", width=16)  # ◄ chấm tròn màu (đổi màu theo trạng thái kết nối)
        self.connection_dot.grid(row=0, column=0)
        self.connection_label = ctk.CTkLabel(footer, text="", anchor="w", text_color=MUTED_COLOR,  # ◄ nhãn chữ trạng thái kết nối
                                             font=ctk.CTkFont(size=12))
        self.connection_label.grid(row=0, column=1, sticky="w", padx=(4, 0))
        # ◄ nút "Làm mới" trong suốt có viền
        self.refresh_button = ctk.CTkButton(footer, text="⟳  Làm mới", width=84, height=28, fg_color="transparent",
                                            border_width=1, text_color=TEXT_COLOR, hover_color=HOVER_COLOR,
                                            command=self.refresh)
        self.refresh_button.grid(row=0, column=2)
```

### Dòng 159–178 — `_build_chat_area`: tiêu đề cuộc trò chuyện và thanh thông báo

```python
    def _build_chat_area(self) -> None:
        area = ctk.CTkFrame(self)  # ◄ khung vùng chat bên phải
        area.grid(row=0, column=1, sticky="nsew", padx=(5, 10), pady=10)
        area.grid_columnconfigure(0, weight=1)
        area.grid_rowconfigure(2, weight=1)  # ◄ hàng 2 (khung hội thoại) giãn dọc

        header = ctk.CTkFrame(area, fg_color="transparent")  # ◄ hàng tiêu đề: tên cuộc trò chuyện và hai nút
        header.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 4))
        header.grid_columnconfigure(0, weight=1)
        self.title_label = ctk.CTkLabel(header, text="Cuộc trò chuyện mới", anchor="w",  # ◄ tiêu đề cuộc trò chuyện (đổi khi mở cuộc khác)
                                        font=ctk.CTkFont(size=16, weight="bold"))
        self.title_label.grid(row=0, column=0, sticky="ew")
        # ◄ các tùy chọn chung cho hai nút viền; ban đầu `disabled`, `_refresh_controls` bật khi hợp lệ
        outline = {"height": 28, "fg_color": "transparent", "border_width": 1, "text_color": TEXT_COLOR,
                   "hover_color": HOVER_COLOR, "state": "disabled"}
        # ◄ `**outline` trải từ điển thành tham số của nút
        self.rename_button = ctk.CTkButton(header, text="Đổi tên", width=80, command=self.rename_current, **outline)
        self.rename_button.grid(row=0, column=1, padx=4)
        # ◄ nút "Lưu trữ" (vô hiệu hóa cuộc trò chuyện trên server)
        self.archive_button = ctk.CTkButton(header, text="Lưu trữ", width=80, command=self.archive_current, **outline)
        self.archive_button.grid(row=0, column=2, padx=(4, 0))

        self.notice = NoticeBar(area, row=1, column=0, sticky="ew", padx=8, pady=(0, 4))  # ◄ thanh thông báo nằm ngay trong trang (ẩn tới khi `show()`), thay cho hộp thoại chặn
```

### Dòng 180–198 — `_build_chat_area`: khung hội thoại, trạng thái, ô nhập

```python
        # ◄ ô văn bản chỉ đọc chứa toàn bộ hội thoại; `spacing1/3` là khoảng cách trên/dưới mỗi đoạn
        self.messages = ctk.CTkTextbox(area, wrap="word", state="disabled", padx=12, pady=8, spacing1=1, spacing3=2)
        self.messages.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 4))
        self.messages.bind("<Button-3>", self._show_menu)  # ◄ chuột phải mở menu sao chép
        self.messages.bind("<Escape>", lambda _event: self.stop())  # ◄ phím Esc trong khung hội thoại = Dừng
        self.menu = tk.Menu(self, tearoff=0)  # ◄ menu chuột phải của Tk (`tearoff=0`: không có đường kẻ đứt cho kéo rời menu)
        self.menu.add_command(label="Sao chép phần đã chọn", command=self._copy_selection)  # ◄ mục 0: sao chép phần đã chọn
        self.menu.add_command(label="Sao chép toàn bộ cuộc trò chuyện",  # ◄ mục 1: sao chép cả cuộc trò chuyện
                              command=lambda: self._copy(self._text.get("1.0", "end-1c").strip()))
        # ◄ nút nổi "↓ Mới nhất"; nằm trong khung hội thoại và chỉ hiện khi dùng `place`
        self.jump_button = ctk.CTkButton(self.messages, text="↓ Mới nhất", width=96, height=28, corner_radius=14,
                                         command=self._jump_to_end)

        # ◄ dòng trạng thái ("Chatbot đang trả lời... 5 giây")
        self.status_label = ctk.CTkLabel(area, text="", anchor="w", height=20, text_color=MUTED_COLOR,
                                         font=ctk.CTkFont(size=12))
        self.status_label.grid(row=3, column=0, sticky="ew", padx=14)

        self.composer = Composer(area, on_send=self.send, on_stop=self.stop)  # ◄ ô nhập câu hỏi; `on_send`/`on_stop` là hàm của trang
        self.composer.grid(row=4, column=0, sticky="ew", padx=8, pady=(0, 6))
        self.composer.textbox.bind("<Control-n>", self._on_new_shortcut)  # ◄ Ctrl+N tạo cuộc mới ngay trong ô nhập
        self.input_box, self.send_button = self.composer.textbox, self.composer.button  # ◄ tên tắt để các hàm khác dùng
```

### Dòng 200–202 — `_on_new_shortcut`

```python
    def _on_new_shortcut(self, _event) -> str:
        self.new_conversation()
        return "break"                                      # Ctrl+N của Text là "xuống một dòng"  # ◄ trả `"break"` để Tk không chạy xử lý mặc định (Ctrl+N của ô Text là "xuống một dòng")
```

### Dòng 204–215 — Đổi DPI và sáng/tối

```python
    # ------------------------------------------------------------ DPI / sáng tối
    # ◄ hàm này CustomTkinter tự gọi khi tỉ lệ màn hình đổi (kéo cửa sổ sang màn hình khác tỉ lệ)
    def _set_scaling(self, new_widget_scaling, new_window_scaling):
        """CustomTkinter gọi khi đổi tỉ lệ màn hình: co giãn phông/lề của phần Markdown theo."""
        super()._set_scaling(new_widget_scaling, new_window_scaling)  # ◄ chạy phần việc gốc của CustomTkinter trước
        if getattr(self, "md", None) is not None:  # ◄ bỏ qua nếu bộ dựng Markdown chưa được tạo
            self.md.apply_style(scaling=new_widget_scaling)  # ◄ cho bộ Markdown co giãn phông và lề theo tỉ lệ mới

    # ◄ tương tự, được gọi khi đổi Light/Dark
    def _set_appearance_mode(self, mode_string):
        """CustomTkinter gọi khi đổi Light/Dark: đổi bảng màu của phần Markdown."""
        super()._set_appearance_mode(mode_string)
        if getattr(self, "md", None) is not None:
            self.md.apply_style(mode=mode_string)  # ◄ đổi bảng màu chữ/khối mã của Markdown
```

### Dòng 217–231 — Vòng đời trang: `on_show`, `on_hide`, `cleanup`

```python
    # ------------------------------------------------------------ vòng đời
    def on_show(self) -> None:  # ◄ `MainWindow` gọi khi trang được hiện
        self._visible = True  # ◄ ghi nhận trang đang hiện
        if self.connection in ("idle", "offline", "auth", "config"):  # ◄ chưa kết nối, mất kết nối hay lỗi cấu hình/đăng nhập thì thử kết nối lại mỗi lần mở trang
            self.connect()

    def on_hide(self) -> None:
        # ◄ `MainWindow` gọi khi chuyển sang trang khác
        self._visible = False                               # câu đang hỏi vẫn chạy tiếp; chỉ ngừng tự kết nối lại
        self._cancel_retry()  # ◄ câu đang hỏi vẫn chạy tiếp ở nền, chỉ ngừng tự kết nối lại
# ◄ hủy lần hẹn kết nối lại

    def cleanup(self) -> None:  # ◄ `BasePage` gọi khi trang bị hủy (đóng app hoặc đăng xuất)
        if self._ask is not None:  # ◄ có câu đang hỏi?
            self._ask.stop.set()  # ◄ báo luồng nền dừng
            self._ask.client.cancel()  # ◄ hủy yêu cầu mạng đang treo
        super().cleanup()  # ◄ cho `BasePage` dọn nốt (hủy `after`, đánh dấu trang đã chết)
```

### Dòng 233–252 — `connect`: kiểm tra cấu hình, máy chủ, token

```python
    # ------------------------------------------------------------ kết nối
    def connect(self) -> None:
        """Kiểm tra cấu hình, máy chủ và token rồi tải danh sách. Gọi lại được bất kỳ lúc nào."""  # ◄ hủy lần tự thử lại đang hẹn (tránh kết nối chồng)
        self._cancel_retry()
        if self.connection == "connecting":  # ◄ đang kết nối thì không làm lại
            return
        if self.client is None:  # ◄ chưa có client thì tạo từ `.env`
            try:
                self.client = ChatbotClient.from_env(self._current_token)  # ◄ `from_env` đọc `CHATBOT_API_URL` qua [`src/core/env.py`](../../src/core/env.py); truyền hàm lấy token, không truyền token cố định, để token mới sau đăng nhập lại được dùng
            except ChatbotError as error:  # ◄ lỗi cấu hình (thiếu/sai địa chỉ) là `ChatbotError`
                self._on_connect_error(error)  # ◄ chuyển sang xử lý lỗi chung
                return
        if not self._current_token():  # ◄ không có token thì không thể xác thực với server
            self._on_connect_error(ChatbotAuthError(  # ◄ `ChatbotAuthError(message, status)` giống lỗi 401 từ server
                "Phiên đăng nhập này không có token nên chưa dùng được Trò chuyện. "
                "Hãy đăng xuất rồi đăng nhập lại.", 401))
            return
        self._set_connection("connecting")  # ◄ chuyển sang "Đang kết nối..."
        # ◄ chạy `client.connect` ở luồng nền; thành công thì `_on_connected`, lỗi thì `_on_connect_error`
        self._call(self.client.connect, on_success=self._on_connected, on_error=self._on_connect_error,
                   name="ChatConnect")
```

### Dòng 254–297 — Làm mới, kết nối xong, đặt trạng thái, tự thử lại

```python
    def refresh(self) -> None:  # ◄ nút "Làm mới"
        """Nút "Làm mới": đang kết nối tốt thì tải lại danh sách, không thì kết nối lại."""
        self._retry_count = 0  # ◄ bấm tay thì tính lại từ lần thử đầu
        if self.connection == "ok":  # ◄ đã kết nối tốt thì chỉ tải lại danh sách
            self.load_conversations()
        else:
            self.connect()  # ◄ chưa tốt thì kết nối lại

    def _on_connected(self, info: Dict[str, Any]) -> None:  # ◄ callback thành công của `connect`; `info` là kết quả `/me`
        first = self.me is None  # ◄ lần đầu có thông tin người dùng?
        self.me = info or {}  # ◄ lưu thông tin (rỗng nếu server trả `None`)
        self._retry_count = 0  # ◄ kết nối được: đặt lại bộ đếm thử lại
        self._set_connection("ok")  # ◄ chấm xanh "Đã kết nối"
        if self._notice_about_connection:  # ◄ thông báo đang hiện là lỗi kết nối thì giờ ẩn đi
            self.notice.hide()
        is_admin = getattr(self.context, "permission", None) == PERMISSION["ADMIN"]  # ◄ quyền của người đang đăng nhập so với `PERMISSION["ADMIN"]` ([`src/utils/constants.py`](../../src/utils/constants.py))
        self.admin_allowed = bool(self.me.get("admin_view")) and is_admin  # ◄ cần cả hai: server báo `admin_view` (biến `CHAT_ADMIN_VIEW`) và tài khoản là Admin
        if self.admin_allowed:
            self.admin_switch.grid(row=1, column=0, sticky="w", padx=10, pady=(4, 0))  # ◄ hiện công tắc admin
        if first and self._is_blank():  # ◄ lần đầu và đang ở màn trống thì vẽ lại màn chào để chào bằng tên
            self._show_welcome()                            # vẽ lại để chào bằng tên
        self.load_conversations()  # ◄ tải danh sách cuộc trò chuyện

    def _on_connect_error(self, error: BaseException) -> None:  # ◄ callback lỗi của `connect`
        self._handle_error(error, retry=self.connect)  # ◄ dùng `_handle_error`, nút "Thử lại" gọi lại `connect`

    def _set_connection(self, state: str) -> None:  # ◄ một nơi duy nhất đổi trạng thái kết nối
        self.connection = state
        color, text = CONNECTION[state]  # ◄ lấy màu và chữ từ bảng `CONNECTION`
        self.connection_dot.configure(text_color=color)  # ◄ đổi màu chấm
        self.connection_label.configure(text=text)  # ◄ đổi chữ
        self._refresh_controls()  # ◄ trạng thái kết nối ảnh hưởng nút bấm nên cập nhật nút

    def _schedule_retry(self) -> None:  # ◄ hẹn tự kết nối lại
        """Tự kết nối lại sau một lúc (giãn dần). Chỉ khi trang đang mở, để không gọi mạng vô ích."""
        self._cancel_retry()  # ◄ hủy hẹn cũ để không có hai hẹn chồng nhau
        if self._visible and self.connection == "offline":  # ◄ chỉ khi trang đang hiện và đang "mất kết nối"
            delay = RETRY_SECONDS[min(self._retry_count, len(RETRY_SECONDS) - 1)]  # ◄ lấy độ trễ theo số lần đã thử, lần thứ năm trở đi dùng giá trị cuối (60 s)
            self._retry_count += 1  # ◄ tăng bộ đếm
            self._retry_id = self.later(int(delay * 1000), self.connect)  # ◄ `self.later` là `after` an toàn của `BasePage` (trả id để hủy)

    def _cancel_retry(self) -> None:  # ◄ hủy hẹn
        self.cancel_later(self._retry_id)  # ◄ `cancel_later` chấp nhận `None`
        self._retry_id = None  # ◄ xóa id
```

**Vì sao viết như vậy.** Nhịp thử lại 10, 20, 40, 60 giây tránh dội máy chủ khi nó đang tắt; chỉ chạy khi trang hiện (`self._visible`) để không gọi mạng vô ích khi người dùng đang ở trang khác.

### Dòng 299–341 — `_call`, `_notify` và `_handle_error`: phân loại lỗi

```python
    # ------------------------------------------------------------ lỗi & thông báo
    def _call(self, func: Callable[..., Any], *args: Any, **options: Any) -> None:
        # ◄ `log_errors=False` vì `_handle_error` tự ghi một dòng gọn
        """Gọi mạng trong luồng nền. Lỗi được ghi gọn một dòng ở _handle_error thay vì cả traceback mỗi lần."""
        self.run_async(func, *args, log_errors=False, **options)  # ◄ đưa việc cho `BasePage.run_async` chạy ở luồng nền

    def _notify(self, message: str, kind: str = "error", action: str = "",  # ◄ hiện thông báo ở thanh trên khung hội thoại
                command: Optional[Callable[[], None]] = None, connection: bool = False) -> None:
        self._notice_about_connection = connection  # ◄ nhớ thông báo này có phải về kết nối không
        self.notice.show(message, kind, action, command)  # ◄ nút xử lý (`action`) chạy `command`

    def _handle_error(self, error: BaseException, retry: Optional[Callable[[], None]] = None,  # ◄ điểm tập trung mọi lỗi từ luồng nền
                      quiet: bool = False) -> None:
        """
        Lỗi từ luồng nền -> trạng thái kết nối + thông báo + nút xử lý phù hợp.
        quiet=True: chỗ gọi đã tự hiện thông báo (câu hỏi lỗi hiện ngay trong khung chat).
        """
        # ◄ lỗi do client chủ động ném
        if isinstance(error, ChatbotError):                 # không ghi nội dung hội thoại vào nhật ký
            logger.warning("Trò chuyện: %s (HTTP %s)", type(error).__name__, error.status or "-")  # ◄ chỉ ghi tên lớp lỗi và mã HTTP, không ghi nội dung hội thoại
        if isinstance(error, ChatbotAuthError):  # ◄ lỗi xác thực (token sai/hết hạn)
            self._set_connection("auth")  # ◄ trạng thái "Cần đăng nhập lại"
            app = getattr(self.context, "app", None)  # ◄ `self.context.app` là cửa sổ chính, có hàm `logout` hay không
            logout = getattr(app, "logout", None)
            # ◄ nút "Đăng xuất" chỉ hiện nếu `logout` gọi được
            self._notify(str(error), "warning", "Đăng xuất" if callable(logout) else "", logout, connection=True)
        elif isinstance(error, ChatbotConfigError):  # ◄ lỗi cấu hình (`.env` sai)
            self._set_connection("config")
            self._notify(str(error), "error", "Kiểm tra lại", self._reload_config, connection=True)  # ◄ nút "Kiểm tra lại" nạp lại cấu hình
        elif isinstance(error, ChatbotUnavailable):  # ◄ không với tới được máy chủ
            self._set_connection("offline")  # ◄ trạng thái "Mất kết nối"
            self._schedule_retry()  # ◄ hẹn tự thử lại
            if not quiet:  # ◄ `quiet=True` nghĩa là chỗ gọi đã tự hiện thông báo
                self._notify(str(error), "error", "Thử lại", retry or self.connect, connection=True)
        elif isinstance(error, ChatbotError):  # ◄ lỗi khác từ server (HTTP 4xx/5xx...)
            # ◄ đang trong lúc kiểm tra kết nối thì coi như chưa dùng được
            if self.connection == "connecting":             # máy chủ có trả lời nhưng báo lỗi khi kiểm tra
                self._set_connection("offline")
                self._schedule_retry()
            if not quiet:
                self._notify(str(error), "error", "Thử lại" if retry else "", retry)  # ◄ nút "Thử lại" chỉ có nếu có hàm `retry`
        else:  # ◄ ngoại lệ không phải `ChatbotError` thì là lỗi lập trình
            logger.error("Lỗi không mong đợi ở trang Trò chuyện", exc_info=error)  # ◄ ghi đầy đủ traceback
            if self.connection == "connecting":
                self._set_connection("offline")
            if not quiet:
                self._notify("Có lỗi không mong đợi khi gọi Chatbot. Xem tệp nhật ký để biết thêm.")  # ◄ người dùng chỉ thấy câu chung chung, chi tiết nằm trong nhật ký
```

### Dòng 343–360 — `_reload_config`, `_set_status`, `_flash`

```python
    def _reload_config(self) -> None:
        """Đọc lại cấu hình rồi kết nối (ví dụ máy chủ vừa được sửa .env và khởi động lại)."""
        self.client = None  # ◄ bỏ client cũ để `connect` tạo lại từ `.env`
        self.connect()  # ◄ kết nối lại

    def _set_status(self, text: str, error: bool = False) -> None:  # ◄ đặt chữ dòng trạng thái, đỏ nếu `error`
        self.status_label.configure(text=text, text_color=COLOR["ERROR_COLOR"] if error else MUTED_COLOR)

    def _flash(self, text: str) -> None:  # ◄ thông báo ngắn tự mất
        """Thông báo ngắn ở dòng trạng thái, tự mất sau 3 giây."""
        self._set_status(text)
        self._flash_until = time.monotonic() + 3  # ◄ tới lúc này `_tick` không ghi đè

        def clear() -> None:  # ◄ hàm lồng nhau chạy khi hết hạn
            # ◄ đang trả lời thì `_tick` tự ghi lại dòng trạng thái mỗi giây
            if self._ask is None:                           # đang trả lời thì _tick tự ghi lại dòng này
                self._set_status(self._idle_status(), error=self._read_only)  # ◄ chế độ chỉ đọc thì trả về dòng cảnh báo chỉ đọc

        self.debounce("chat_flash", 3000, clear)  # ◄ `debounce`: chạy `clear` sau 3 s, gọi `_flash` lần nữa thì hẹn cũ bị hủy
```

### Dòng 362–392 — Tiện ích và `_refresh_controls`

```python
    # ------------------------------------------------------------ tiện ích
    def _current_token(self) -> Optional[str]:  # ◄ lấy token phiên hiện tại
        session = getattr(self.context, "session", None) if self.context is not None else None  # ◄ `context` có thể `None` khi chạy thử trang riêng; `session` có thể chưa có
        return getattr(session, "token", None)  # ◄ `None` nếu thiếu

    def _my_owner(self) -> Optional[str]:  # ◄ định danh chủ hội thoại của mình ("app:<UserId>"), lấy từ `/me`
        return ((self.me or {}).get("user") or {}).get("owner")  # ◄ chuỗi `.get` an toàn từng tầng

    def _is_blank(self) -> bool:  # ◄ trang chào?
        """Đang ở màn hình trống (chưa mở cuộc nào, chưa hỏi gì)."""
        return self.current_id is None and self._ask is None and self._failed is None  # ◄ chưa mở cuộc nào, không có câu hỏi đang chờ hay lỗi

    def _idle_status(self) -> str:  # ◄ dòng trạng thái khi rảnh
        if self._read_only:  # ◄ đang xem hội thoại người khác
            conv = self._find(self.current_id) or {}  # ◄ tìm cuộc trò chuyện đang mở trong danh sách
            return f"Đang xem hội thoại của {self._owner_label(conv.get('user_id', ''))} (chỉ đọc – chế độ admin)."
        return ""

    def _refresh_controls(self) -> None:  # ◄ một nơi duy nhất bật/tắt nút
        """Bật/tắt nút theo trạng thái hiện tại (một nơi duy nhất, tránh nút bị kẹt)."""
        usable = self.connection not in ("auth", "config")  # ◄ `auth`/`config` là các lỗi chặn dùng
        if self._ask is not None:  # ◄ đang trả lời
            mode = "answering"  # ◄ ô nhập ở chế độ "answering" (nút thành Dừng)
        else:
            mode = "ready" if usable and not self._read_only and not self._closed else "disabled"  # ◄ `ready` chỉ khi dùng được, không chỉ đọc và chưa lưu trữ
        if self.composer.mode != mode:  # ◄ chỉ gọi `set_mode` khi khác để tránh vẽ lại thừa
            self.composer.set_mode(mode)
        self.new_button.configure(state="disabled" if self._ask is not None else "normal")  # ◄ đang hỏi thì khóa nút "mới"
        # ◄ được đổi tên khi có cuộc mở, không đang hỏi, dùng được, không chỉ đọc
        editable = self.current_id is not None and self._ask is None and usable and not self._read_only
        self.rename_button.configure(state="normal" if editable else "disabled")
        # ◄ lưu trữ cần thêm điều kiện chưa lưu trữ
        self.archive_button.configure(state="normal" if editable and not self._closed else "disabled")
```

### Dòng 394–433 — Khung hội thoại: theo dõi cuộn và nút "↓ Mới nhất"

```python
    # ------------------------------------------------------------ khung hội thoại
    def _watch_scroll(self) -> None:
        """  # ◄ docstring giải thích 2 việc: hiện/ẩn nút, và giữ nguyên "ghim ở cuối" khi khung đổi kích thước
        Theo dõi vị trí cuộn: hiện/ẩn nút "↓ Mới nhất", và đang ở cuối thì vẫn ở cuối khi khung đổi kích thước
        (ô nhập giãn ra, thanh thông báo hiện lên, đổi cỡ cửa sổ).
        """
        scrollbar = self.messages._y_scrollbar              # pylint: disable=protected-access  # ◄ thanh cuộn dọc nội bộ của `CTkTextbox`
        text = self._text  # ◄ ô `tk.Text` thật
        state = {"size": (0, 0), "pinned": True}  # ◄ `state` là từ điển dùng chung cho các hàm lồng nhau (cách tránh `nonlocal`): kích thước đã biết và cờ đang ghim ở cuối

        def size():  # ◄ kích thước hiện tại của ô Text
            return text.winfo_width(), text.winfo_height()  # ◄ (rộng, cao) tính bằng pixel

        def on_scroll(first, last):  # ◄ Tk gọi hàm này mỗi khi vùng nhìn thấy đổi (cuộn hoặc thêm chữ)
            scrollbar.set(first, last)  # ◄ chuyển tiếp cho thanh cuộn để thanh vẫn chạy
            # ◄ nếu kích thước không đổi thì nguyên nhân là cuộn/thêm chữ
            if size() == state["size"]:                     # do cuộn/thêm chữ, không phải do đổi kích thước
                state["pinned"] = float(last) >= 0.999  # ◄ `last >= 0.999` nghĩa là đáy đang nhìn thấy: người dùng ở cuối
            self.debounce("chat_scroll", 60, self._update_jump_button)  # ◄ dời việc cập nhật nút sang sau 60 ms để không làm mỗi lần cuộn

        def on_resize(_event):  # ◄ được gọi khi Tk đổi kích thước ô Text
            if size() != state["size"]:  # ◄ kích thước thay đổi thật
                state["size"] = size()  # ◄ ghi nhận kích thước mới
                if state["pinned"] and not self._is_blank():  # ◄ đang ghim ở cuối thì giữ ở cuối
                    text.see("end")

        text.configure(yscrollcommand=on_scroll)  # ◄ gắn lại lệnh cuộn
        text.bind("<Configure>", on_resize, add="+")  # ◄ `add="+"` thêm sự kiện mà không bỏ cái CustomTkinter đã gắn

    def _at_bottom(self) -> bool:  # ◄ dòng cuối có đang nhìn thấy?
        return self._text.dlineinfo("end-1c") is not None   # dòng cuối đang nhìn thấy  # ◄ `dlineinfo` trả `None` khi dòng nằm ngoài vùng nhìn

    def _update_jump_button(self) -> None:  # ◄ hiện/ẩn nút nổi
        if self._at_bottom():
            self.jump_button.place_forget()  # ◄ ở cuối thì bỏ nút
        elif not self.jump_button.winfo_ismapped():  # ◄ chưa hiện thì mới đặt
            self.jump_button.place(relx=0.5, rely=1.0, y=-14, anchor="s")  # ◄ `place`: đặt nút nổi giữa, sát đáy, cách đáy 14 pixel

    def _jump_to_end(self) -> None:  # ◄ bấm nút: cuộn xuống cuối
        self._text.see("end")
        self._update_jump_button()
```

### Dòng 435–453 — `_write`: mở khóa, vẽ, khóa lại

```python
    def _write(self, draw: Callable[[], None], scroll: str = "auto") -> None:
        """  # ◄ khung hội thoại là chỉ đọc; chỉ mở ra khi vẽ
        Khung hội thoại ở chế độ chỉ đọc; mở ra để vẽ rồi khóa lại.
        scroll: "end" = luôn cuộn xuống cuối · "top" = về đầu · "auto" = chỉ cuộn theo nếu người dùng đang ở
        cuối; đã cuộn lên đọc phần trước thì giữ nguyên chỗ đang đọc.
        """
        follow = scroll == "end" or (scroll == "auto" and self._at_bottom())  # ◄ có cuộn xuống cuối không (bắt buộc, hoặc đang ở cuối khi "auto")
        top = self._text.index("@0,0")  # ◄ chỉ số ký tự ở góc trên trái đang nhìn, để khôi phục vị trí đọc
        self._text.configure(state="normal")  # ◄ mở khóa
        try:  # ◄ `try/finally` đảm bảo luôn khóa lại dù `draw` ném lỗi
            draw()  # ◄ hàm vẽ do chỗ gọi truyền vào
        finally:
            self._text.configure(state="disabled")  # ◄ khóa lại
            if scroll == "top":  # ◄ về đầu
                self._text.yview("1.0")  # ◄ cuộn tới dòng đầu
            elif follow:  # ◄ cuộn xuống đáy
                self._text.see("end")  # ◄ xuống đáy
            else:
                self._text.yview(top)  # ◄ người dùng đang đọc phần trên: giữ đúng chỗ
```

**Vì sao viết như vậy.** Câu trả lời đang stream được vẽ lại liên tục. Nếu luôn cuộn xuống đáy thì người dùng không đọc được phần trên; vì vậy chế độ `"auto"` chỉ theo kịp khi họ vốn đang ở cuối.

### Dòng 455–470 — `_show_welcome`: màn hình chào

```python
    def _show_welcome(self) -> None:
        name = (((self.me or {}).get("user") or {}).get("name") or "").strip()  # ◄ tên người dùng từ `/me` (nếu có)

        def draw():  # ◄ hàm vẽ nội dung
            self.md.clear()  # ◄ xóa nội dung cũ trong ô Text
            self.md.render(f"## Xin chào{f' {name}' if name else ''}!\n\n"  # ◄ `render` dựng văn bản Markdown; tiêu đề cấp 2 chào bằng tên
                           "Hãy đặt câu hỏi về tài liệu nội bộ hoặc dữ liệu trong cơ sở dữ liệu. "
                           "Chatbot nhớ nội dung của từng cuộc trò chuyện, nên mỗi chủ đề hãy mở một cuộc riêng.")
            self.md.write("Gợi ý (bấm để điền vào ô nhập):\n", "md_muted", small=True)  # ◄ ghi dòng nhỏ mờ
            for text in SUGGESTIONS:  # ◄ duyệt từng câu gợi ý
                self.md.write("•  ", "md_muted")  # ◄ chấm đầu dòng
                self.md.action(f"{text.strip()}{'...' if text.endswith(' ') else ''}",  # ◄ `action` tạo liên kết bấm được; câu có dấu cách cuối được hiện kèm "..."
                               lambda value=text: self.composer.set_text(value))  # ◄ `value=text` buộc giá trị hiện tại của vòng lặp vào lambda (tránh lỗi "lambda bắt biến cuối cùng")
                self.md.write("\n")  # ◄ xuống dòng

        self._write(draw, scroll="top")  # ◄ vẽ và cuộn về đầu
```

### Dòng 472–497 — `_draw_user`, `_draw_bot_label`, `_draw_answer`

```python
    def _draw_user(self, text: str, when: str = "") -> None:  # ◄ vẽ câu hỏi của người dùng
        self.md.write(f"Bạn{f'  ·  {when}' if when else ''}\n", "md_user", bold=True)  # ◄ nhãn "Bạn · 09:30" in đậm
        self.md.bubble(text)  # ◄ câu hỏi hiện trong khung bong bóng
        self.md.gap()  # ◄ khoảng cách giữa các lượt

    def _draw_bot_label(self, when: str = "") -> None:  # ◄ nhãn "Chatbot · giờ"
        self.md.write("Chatbot", "md_bot", bold=True)  # ◄ chữ "Chatbot" đậm
        self.md.write(f"{f'  ·  {when}' if when else ''}\n", "md_muted", small=True)  # ◄ giờ in nhỏ mờ

    def _draw_answer(self, text: str, sources=None, warnings=None) -> None:  # ◄ vẽ câu trả lời đầy đủ
        """Nội dung câu trả lời + nguồn + cảnh báo + nút sao chép."""
        start = self.md.begin_block()  # ◄ `begin_block` trả mốc đầu khối để lấy lại văn bản sao chép
        if text.strip():  # ◄ có chữ thật
            self.md.render(text)  # ◄ dựng Markdown
        else:
            self.md.write("(Chatbot không có nội dung trả lời)\n", "md_muted")  # ◄ không có nội dung thì ghi chú mờ
        cited = format_sources(sources)  # ◄ tạo chuỗi các nguồn đã được trích dẫn
        if cited:  # ◄ có nguồn thì in dưới câu trả lời
            self.md.write(f"Nguồn:\n{cited}\n", "md_muted", small=True)
        block = self.md.end_block(start)  # ◄ kết thúc khối; `block` dùng cho nút sao chép
        for warning in warnings or []:  # ◄ các cảnh báo từ server (nếu có)
            self.md.write(f"⚠ {warning}\n", "md_warn", small=True)  # ◄ dòng cảnh báo
        if text.strip():  # ◄ có chữ thì thêm nút sao chép
            # ◄ bấm thì sao chép đúng phần của khối này
            self.md.action("Sao chép", lambda: self._copy(self.md.block_text(block), "Đã sao chép câu trả lời."))
            self.md.write("\n", small=True)  # ◄ ngắt dòng nhỏ
        self.md.gap()  # ◄ khoảng cách cuối lượt
```

### Dòng 499–521 — Sao chép và menu chuột phải

```python
    # ----- sao chép
    def _copy(self, text: str, message: str = "Đã sao chép.") -> None:  # ◄ sao chép vào clipboard Windows
        if not text:  # ◄ rỗng thì không làm gì
            return
        self.clipboard_clear()  # ◄ xóa clipboard
        self.clipboard_append(text)  # ◄ ghi chữ mới
        self._flash(message)  # ◄ báo "Đã sao chép" ở dòng trạng thái

    def _selection(self) -> str:  # ◄ lấy phần chữ người dùng bôi đen
        try:
            return self._text.get("sel.first", "sel.last")  # ◄ `sel.first`/`sel.last` là hai đầu vùng chọn của Tk
        except tk.TclError:                                 # không bôi đen gì  # ◄ không có vùng chọn thì Tk ném `TclError`
            return ""  # ◄ trả chuỗi rỗng

    def _copy_selection(self) -> None:  # ◄ mục menu "Sao chép phần đã chọn"
        self._copy(self._selection())

    def _show_menu(self, event) -> None:  # ◄ mở menu tại vị trí con trỏ
        self.menu.entryconfigure(0, state="normal" if self._selection() else "disabled")  # ◄ bật mục sao chép chỉ khi có chọn
        try:
            self.menu.tk_popup(event.x_root, event.y_root)  # ◄ hiện menu tại tọa độ màn hình
        finally:
            self.menu.grab_release()  # ◄ `grab_release` để menu không giữ chuột sau khi đóng (lỗi hay gặp của `tk_popup` trên Windows)
```

### Dòng 523–549 — `load_conversations`: tải danh sách

```python
    # ------------------------------------------------------------ danh sách
    def load_conversations(self) -> None:
        if self.client is None or self.connection != "ok":  # ◄ chưa kết nối tốt thì kết nối trước (sẽ tự tải sau)
            self.connect()
            return
        self._list_request += 1  # ◄ số thứ tự lần tải mới
        request = self._list_request  # ◄ nhớ số này trong hàm lồng
        worker = self._admin_list_worker if self.admin_mode else self.client.list_conversations  # ◄ chế độ admin lấy mọi cuộc, chế độ thường chỉ của mình

        def loaded(items: List[Dict[str, Any]]) -> None:  # ◄ callback thành công
            if request == self._list_request:               # bỏ kết quả của lần tải cũ  # ◄ kết quả của lần tải cũ bị bỏ
                self._show_conversations(items)

        def failed(error: BaseException) -> None:  # ◄ callback lỗi
            if request == self._list_request:
                self._handle_error(error, retry=self.load_conversations)

        self.refresh_button.configure(state="disabled")  # ◄ khóa nút Làm mới trong lúc tải
        self._call(worker, on_success=loaded, on_error=failed,  # ◄ chạy nền; `on_done` luôn chạy dù thành công hay lỗi để mở lại nút
                   on_done=lambda: self.refresh_button.configure(state="normal"), name="ChatList")

    def _admin_list_worker(self) -> List[Dict[str, Any]]:  # ◄ hàm chạy ở LUỒNG NỀN
        """LUỒNG NỀN: mọi cuộc trò chuyện + (lần đầu) bảng tên người dùng từ CSDL của app."""
        items = self.client.admin_list_conversations()  # ◄ gọi API dành cho admin
        if not self._user_labels and self.db is not None:  # ◄ lần đầu cần bảng tên người dùng
            self._user_labels = self._load_user_labels()  # ◄ đọc CSDL của app
        return items
```

### Dòng 551–577 — Tên chủ hội thoại cho admin

```python
    def _load_user_labels(self) -> Dict[str, str]:  # ◄ tạo bảng "app:<UserId>" sang "Tên (email)"
        """'app:<UserId>' -> 'Tên (email)' để admin biết hội thoại của ai (lỗi thì bỏ qua)."""
        me_user = (self.me or {}).get("user") or {}  # ◄ thông tin người dùng hiện tại
        owner, user_id = me_user.get("owner") or "", me_user.get("user_id") or ""  # ◄ `owner` có dạng "app:5", `user_id` là "5"
        prefix = owner[:-len(user_id)] if user_id and owner.endswith(user_id) else "app:"  # ◄ tách tiền tố ("app:") bằng cách cắt đuôi `user_id`
        try:
            result = self.db.get_information_all_user()  # ◄ hàm của dịch vụ CSDL trả danh sách người dùng (dùng chung `self.db`)
        except Exception:  # pylint: disable=broad-except  # ◄ không để lỗi CSDL làm hỏng danh sách
            logger.warning("Không lấy được danh sách người dùng để hiển thị tên")
            return {}  # ◄ lỗi thì trả từ điển rỗng
        if not isinstance(result, dict) or result.get("success") is not True:  # ◄ kết quả không đúng dạng thì bỏ
            return {}
        # ◄ dựng từ điển: `row[0]` mã, `row[1]` tên, `row[2]` email
        return {f"{prefix}{row[0]}": f"{row[1]} ({row[2]})" for row in result.get("data") or [] if len(row) >= 3}

    def _owner_label(self, owner: str) -> str:  # ◄ nhãn hiển thị chủ hội thoại
        if owner == self._my_owner():  # ◄ là mình thì ghi "Bạn"
            return "Bạn"
        return self._user_labels.get(owner, owner)  # ◄ không có tên thì hiện nguyên mã

    def _describe(self, conv: Dict[str, Any]) -> str:  # ◄ dòng thứ hai của mỗi mục danh sách
        """Dòng thứ hai của một mục trong danh sách."""
        when = format_time(conv.get("last_activity_at"))  # ◄ giờ hoạt động cuối
        state = "" if conv.get("is_active", True) else " · lưu trữ"  # ◄ thêm "lưu trữ" nếu đã bị lưu trữ
        # ◄ chế độ admin thêm tên chủ
        if self.admin_mode:                                 # tên chủ hội thoại (email xem ở dòng trạng thái khi mở)
            owner = self._owner_label(conv.get("user_id") or "").split(" (")[0]  # ◄ chỉ lấy phần tên (bỏ phần email trong ngoặc)
            return f"{owner if len(owner) <= 18 else owner[:17] + '…'} · {when}{state}"  # ◄ cắt tên dài hơn 18 ký tự
        return f"{when}{state}"
```

### Dòng 579–604 — Chế độ admin, `_find`, `_touch`

```python
    def _toggle_admin(self) -> None:
        self.admin_mode = bool(self.admin_switch.get()) and self.admin_allowed  # ◄ bật chỉ khi công tắc bật và server cho phép
        # ◄ đổi tiêu đề danh sách
        self.list.set_title("Tất cả cuộc trò chuyện (admin)" if self.admin_mode else "Cuộc trò chuyện của bạn")
        if not self.admin_mode and self._read_only:  # ◄ tắt chế độ admin khi đang xem hội thoại người khác
            self.new_conversation()  # ◄ thoát về cuộc mới
        self.load_conversations()  # ◄ tải lại danh sách

    def _find(self, conversation_id: Optional[str]) -> Optional[Dict[str, Any]]:  # ◄ tìm cuộc trò chuyện theo mã
        return next((c for c in self.conversations if c.get("id") == conversation_id), None)  # ◄ `next(..., None)` lấy phần tử đầu khớp

    def _show_conversations(self, items: List[Dict[str, Any]]) -> None:  # ◄ nhận danh sách mới
        self.conversations = list(items)  # ◄ chép để không bị đổi ngoài ý muốn
        self._redraw_list()  # ◄ vẽ lại danh sách

    def _redraw_list(self) -> None:  # ◄ cập nhật cột trái
        self.list.set_items(self.conversations)  # ◄ nạp mục vào danh sách
        self.list.select(self.current_id)  # ◄ tô mục đang chọn

    def _touch(self, conversation_id: Optional[str]) -> None:  # ◄ đưa cuộc vừa hỏi lên đầu
        """Vừa hỏi trong cuộc này: đưa lên đầu danh sách (không cần tải lại từ server)."""
        conv = self._find(conversation_id)  # ◄ tìm cuộc
        if conv is not None:
            conv["last_activity_at"] = datetime.now().isoformat(timespec="seconds")  # ◄ cập nhật giờ hoạt động cuối (giờ máy này, kiểu ISO)
            self.conversations.remove(conv)  # ◄ bỏ khỏi vị trí cũ
            self.conversations.insert(0, conv)  # ◄ chèn lên đầu
            self._redraw_list()
```

### Dòng 606–626 — `_blocked_by_answer`, `new_conversation`

```python
    # ------------------------------------------------------------ một cuộc trò chuyện
    def _blocked_by_answer(self) -> bool:  # ◄ đang trả lời thì chặn chuyển cuộc
        if self._ask is None:
            return False
        # ◄ báo ngắn ở dòng trạng thái
        self._flash("Chatbot đang trả lời. Hãy đợi, hoặc bấm Dừng rồi chuyển sang cuộc trò chuyện khác.")
        return True

    def new_conversation(self) -> None:  # ◄ nút "Cuộc trò chuyện mới" hoặc Ctrl+N
        """Bắt đầu cuộc trò chuyện mới: tạo trên server khi gửi câu hỏi đầu tiên."""
        if self._blocked_by_answer():  # ◄ bị chặn thì thôi
            return
        self._view += 1                                     # bỏ qua kết quả tải của lần mở trước  # ◄ tăng số thứ tự để bỏ kết quả tải đang chờ
        self._failed = None  # ◄ bỏ câu lỗi
        self.current_id = None  # ◄ chưa có id: cuộc sẽ tạo khi gửi câu đầu
        self._read_only = self._closed = False  # ◄ gán đồng thời hai cờ = False
        self.title_label.configure(text="Cuộc trò chuyện mới")  # ◄ đặt lại tiêu đề
        self._show_welcome()  # ◄ vẽ màn chào
        self.list.select(None)  # ◄ bỏ chọn trong danh sách
        self._set_status("")  # ◄ xóa dòng trạng thái
        self._refresh_controls()  # ◄ nút cập nhật
        self.composer.focus_input()  # ◄ đưa con trỏ vào ô nhập
```

### Dòng 628–660 — `open_conversation`: mở một cuộc từ danh sách

```python
    def open_conversation(self, conversation_id: str, everything: bool = False) -> None:
        """Mở một cuộc trò chuyện: tải HISTORY_TURNS lượt gần nhất (everything=True: tải hết)."""
        if self.client is None or self._blocked_by_answer():  # ◄ cần client và không đang trả lời
            return
        self._view += 1  # ◄ số thứ tự mới của lần mở
        view = self._view  # ◄ nhớ cho các hàm lồng
        conv = self._find(conversation_id) or {}  # ◄ lấy dòng trong danh sách
        others = self.admin_mode and conv.get("user_id") not in (None, self._my_owner())  # ◄ admin mở cuộc của người khác (user_id khác của mình)
        fetch = self.client.admin_get_conversation if others else self.client.get_conversation  # ◄ chọn API tương ứng (admin hay thường)
        self.list.select(conversation_id)                   # phản hồi ngay khi bấm  # ◄ tô mục ngay khi bấm cho có phản hồi
        self._set_status("Đang tải cuộc trò chuyện...")  # ◄ nhắn "Đang tải..."

        def loaded(data: Dict[str, Any]) -> None:  # ◄ callback thành công
            if view == self._view:                          # người dùng chưa bấm sang cuộc khác  # ◄ nếu người dùng đã bấm sang cuộc khác thì bỏ
                self._show_conversation(data, others, scroll="top" if everything else "end")  # ◄ vẽ; xem hết thì cuộn về đầu, còn không thì xuống cuối

        def failed(error: BaseException) -> None:  # ◄ callback lỗi
            if view != self._view:
                return
            self._set_status(self._idle_status())  # ◄ gỡ dòng "Đang tải"
            self.list.select(self.current_id)  # ◄ chọn lại mục đang mở
            if isinstance(error, ChatbotNotFound):  # ◄ server bảo cuộc không còn
                self._forget(conversation_id)  # ◄ bỏ khỏi danh sách
            self._handle_error(error, retry=None if isinstance(error, ChatbotNotFound) else  # ◄ không thử lại với cuộc đã mất
                               lambda: self.open_conversation(conversation_id, everything))

        self._call(fetch, conversation_id, None if everything else HISTORY_TURNS,  # ◄ chạy nền với `None` = không giới hạn lượt
                   on_success=loaded, on_error=failed, name="ChatOpen")

    def _forget(self, conversation_id: Optional[str]) -> None:  # ◄ bỏ cuộc khỏi danh sách
        """Cuộc trò chuyện không còn trên server: bỏ khỏi danh sách."""
        self.conversations = [c for c in self.conversations if c.get("id") != conversation_id]  # ◄ lọc danh sách
        self._redraw_list()
```

### Dòng 662–692 — `_show_conversation`: vẽ cuộc đã tải

```python
    def _show_conversation(self, data: Dict[str, Any], read_only: bool = False, scroll: str = "end") -> None:
        conv = data.get("conversation") or {}  # ◄ phần `conversation` của dữ liệu server
        messages = [m for m in data.get("messages") or [] if isinstance(m, dict)]  # ◄ chỉ giữ các phần tử là từ điển
        self._failed = None  # ◄ bỏ câu lỗi cũ
        self.current_id = conv.get("id")  # ◄ id cuộc đang mở
        self._read_only = read_only  # ◄ cờ chỉ đọc
        self._closed = not conv.get("is_active", True)  # ◄ `is_active` mặc định True; sai nghĩa là đã lưu trữ
        self.title_label.configure(text=conv.get("title") or NO_TITLE)  # ◄ tiêu đề

        def draw():  # ◄ vẽ nội dung
            self.md.clear()  # ◄ xóa cũ
            if messages and (messages[0].get("turn") or 1) > 1:  # ◄ tin nhắn đầu có lượt (`turn`) > 1 nghĩa là còn tin cũ chưa tải
                self.md.action("↑ Tải các tin nhắn cũ hơn",  # ◄ liên kết "Tải các tin nhắn cũ hơn"
                               lambda: self.open_conversation(self.current_id, everything=True))
                self.md.write("\n")
                self.md.gap()
            for message in messages:  # ◄ duyệt tin nhắn
                when, content = format_time(message.get("created_at")), message.get("content") or ""  # ◄ giờ định dạng, nội dung
                if message.get("role") == "user":  # ◄ vai `user`
                    self._draw_user(content, when)
                else:
                    self._draw_bot_label(when)  # ◄ còn lại là Chatbot
                    self._draw_answer(content, message.get("sources"), message.get("warnings"))  # ◄ vẽ câu trả lời kèm nguồn và cảnh báo
            if self._closed:  # ◄ cuộc đã lưu trữ
                self.md.write("Cuộc trò chuyện này đã được lưu trữ, không hỏi tiếp được. "
                              "Hãy tạo cuộc trò chuyện mới.\n", "md_warn", small=True)

        self._write(draw, scroll)  # ◄ vẽ và cuộn
        self.list.select(self.current_id)  # ◄ chọn mục
        self._set_status(self._idle_status(), error=read_only)  # ◄ dòng trạng thái
        self._refresh_controls()  # ◄ cập nhật nút
```

### Dòng 694–712 — `send`: kiểm tra trước khi gửi

```python
    # ------------------------------------------------------------ gửi câu hỏi
    def send(self) -> None:
        question = self.composer.text()  # ◄ lấy chữ trong ô nhập (đã `strip`)
        if not question:  # ◄ rỗng thì bỏ
            return
        if self._ask is not None:  # ◄ đang trả lời câu trước: chặn; câu mới vẫn ở trong ô nhập
            self._flash("Chatbot đang trả lời câu trước. Câu này vẫn giữ trong ô nhập, gửi được khi trả lời xong.")
            return
        if self.composer.mode != "ready":  # ◄ ô nhập đang `disabled` thì không gửi
            return
        if len(question) > MAX_QUESTION:  # ◄ vượt `MAX_QUESTION` ký tự
            self._notify(f"Câu hỏi dài {len(question):,} ký tự, vượt giới hạn {MAX_QUESTION:,}. "  # ◄ tạo thông báo; số được định dạng "10.500"
                         "Hãy rút gọn hoặc tách thành nhiều câu.".replace(",", "."), "warning")  # ◄ lưu ý: `.replace(",", ".")` áp lên toàn bộ chuỗi ghép (hai literal ghép sát nhau), nên dấu phẩy sau "ký tự" cũng thành dấu chấm
            return
        if self.client is None or not self._current_token():  # ◄ chưa có client hoặc token
            # ◄ gọi `connect` để hiện lý do
            self.connect()                                  # hiện lý do; câu hỏi vẫn nằm trong ô nhập
            return
        self.composer.clear()  # ◄ xóa ô nhập
        self._start(question)  # ◄ bắt đầu hỏi
```

### Dòng 714–735 — `_start`: vẽ câu hỏi và chạy luồng nền

```python
    def _start(self, question: str) -> None:
        """Vẽ câu hỏi và bắt đầu nhận câu trả lời."""
        # ◄ có câu lỗi phía trên
        if self._failed is not None:                        # câu lỗi phía trên: bỏ nút Thử lại đã cũ
            self._draw_failed(self._failed, actions=False)  # ◄ vẽ lại câu lỗi nhưng bỏ nút
            self._failed = None  # ◄ bỏ tham chiếu
        elif self.current_id is None:  # ◄ cuộc mới thì xóa màn chào
            self._write(self.md.clear, scroll="top")        # xóa màn hình chào
        # ◄ chặn kết quả tải cuộc khác đang chờ
        self._view += 1                                     # kết quả tải cuộc khác (nếu đang chờ) không được đè lên
        self.list.select(self.current_id)  # ◄ chọn mục
        ask = self._ask = _Ask(question, self.current_id, self.client)  # ◄ tạo `_Ask` và gán luôn vào `self._ask`
        if not self._notice_about_connection:  # ◄ ẩn thông báo cũ (trừ thông báo kết nối)
            self.notice.hide()

        def draw():  # ◄ hàm vẽ
            self._set_mark(QUESTION_MARK)  # ◄ đặt mốc đầu câu hỏi
            self._draw_question(ask)  # ◄ vẽ câu hỏi và nhãn

        self._write(draw, scroll="end")  # ◄ vẽ và cuộn xuống đáy
        self._refresh_controls()  # ◄ khóa nút
        self._tick(ask)  # ◄ bắt đầu bộ đếm giây
        self._call(self._ask_worker, ask, on_success=lambda final: self._on_answer_done(ask, final),  # ◄ chạy `_ask_worker` ở nền; hai callback kèm `ask`
                   on_error=lambda error: self._on_answer_error(ask, error), name="ChatAsk")
```

### Dòng 737–753 — Mốc, `_draw_question`, `_draw_progress`

```python
    def _set_mark(self, name: str) -> None:
        self._text.mark_set(name, "end-1c")  # ◄ đặt mốc ở cuối khung (`end-1c` = trước ký tự xuống dòng cuối của Text)
        self._text.mark_gravity(name, "left")               # chữ chèn sau không đẩy mốc đi  # ◄ "gravity left": chữ chèn sau mốc không kéo mốc đi

    def _draw_question(self, ask: _Ask) -> None:  # ◄ vẽ câu hỏi và nhãn Chatbot
        when = ask.asked_at.strftime("%H:%M")  # ◄ giờ hỏi
        self._draw_user(ask.question, when)  # ◄ câu hỏi
        self._draw_bot_label(when)  # ◄ nhãn Chatbot
        self._set_mark(ANSWER_MARK)  # ◄ mốc đầu câu trả lời
        self._draw_progress(ask)  # ◄ vẽ phần đã có

    def _draw_progress(self, ask: _Ask) -> None:  # ◄ vẽ phần trả lời đã nhận
        """Phần câu trả lời đã nhận; chưa có chữ nào thì hiện Chatbot đang làm gì."""
        if ask.text:  # ◄ có chữ thì dựng Markdown
            self.md.render(ask.text)
        else:
            self.md.write(f"{ask.status}\n", "md_muted")  # ◄ chưa có chữ thì ghi trạng thái mờ
```

### Dòng 755–778 — `_ask_worker` và `_on_created`

```python
    def _ask_worker(self, ask: _Ask) -> Optional[Dict[str, Any]]:
        """LUỒNG NỀN: tạo cuộc trò chuyện nếu cần, rồi hỏi và nhận stream."""  # ◄ LUỒNG NỀN
        def stopped() -> bool:  # ◄ hàm kiểm tra dừng
            return ask.stop.is_set() or not self.is_alive  # ◄ bị `stop` hoặc trang đã chết

        if ask.conversation_id is None:  # ◄ cuộc mới: tạo trên server
            conv = ask.client.create_conversation(" ".join(ask.question.split())[:TITLE_MAX])  # ◄ tiêu đề = 60 ký tự đầu, gộp khoảng trắng
            # ◄ nhớ id: hỏi lỗi rồi "Thử lại" thì dùng tiếp cuộc này
            ask.conversation_id = conv["id"]                # hỏi lỗi rồi "Thử lại" thì dùng tiếp cuộc này
            self.ui(self._on_created, ask, conv)  # ◄ chuyển việc cập nhật giao diện sang luồng giao diện
        if stopped():  # ◄ đã dừng trong lúc tạo thì thôi
            return None  # ◄ trả `None`
        return ask.client.ask_stream(ask.conversation_id, ask.question,  # ◄ hỏi dạng stream
                                     # ◄ mỗi sự kiện từ server được chuyển sang luồng giao diện
                                     on_event=lambda kind, data: self.ui(self._on_stream_event, ask, kind, data),
                                     should_stop=stopped)  # ◄ `should_stop` để client ngắt vòng đọc

    def _on_created(self, ask: _Ask, conv: Dict[str, Any]) -> None:  # ◄ luồng giao diện: cuộc vừa tạo
        conv.setdefault("last_activity_at", datetime.now().isoformat(timespec="seconds"))  # ◄ bảo đảm có giờ
        if self._find(conv["id"]) is None:  # ◄ chưa có trong danh sách
            self.conversations.insert(0, conv)  # ◄ thêm lên đầu
        if ask is self._ask or ask is self._failed:         # vẫn đang xem câu hỏi này  # ◄ vẫn đang xem câu này
            self.current_id = conv["id"]  # ◄ cập nhật id
            self.title_label.configure(text=conv.get("title") or NO_TITLE)  # ◄ tiêu đề
        self._redraw_list()  # ◄ vẽ danh sách
        self._refresh_controls()  # ◄ cập nhật nút
```

### Dòng 780–823 — Nhận stream, vẽ lại giãn nhịp, đếm giây

```python
    def _on_stream_event(self, ask: _Ask, kind: str, data: Dict[str, Any]) -> None:  # ◄ xử lý một sự kiện stream (luồng giao diện)
        if ask is not self._ask:                            # đã bấm Dừng  # ◄ đã dừng thì bỏ
            return
        text = data.get("text")  # ◄ lấy `text` của sự kiện
        if not isinstance(text, str):  # ◄ không phải chuỗi thì bỏ
            return
        if kind == "status":  # ◄ `status` đổi dòng trạng thái
            ask.status = text
        elif kind == "delta":  # ◄ `delta` nối thêm chữ
            ask.text += text
        elif kind == "reset":  # ◄ `reset` thay toàn bộ (server sửa lại câu trả lời)
            ask.text = text
        else:
            return
        if self._redraw_id is None:  # ◄ chưa hẹn vẽ
            # Gom nhiều mẩu chữ vào một lần vẽ. Câu trả lời dài vẽ lâu hơn thì giãn ra, để giao diện luôn
            # rảnh ít nhất 2/3 thời gian (không dùng debounce: chữ về liên tục thì sẽ không bao giờ vẽ).
            delay = max(STREAM_REDRAW_MS, int(self._redraw_cost * 3000))  # ◄ giãn nhịp: lần vẽ lâu bao nhiêu thì chờ gấp ba, tối thiểu 90 ms
            self._redraw_id = self.later(delay, self._redraw_stream)  # ◄ hẹn vẽ

    def _redraw_stream(self) -> None:  # ◄ vẽ lại phần đang stream
        self._redraw_id = None  # ◄ xóa id hẹn
        ask = self._ask
        if ask is None:
            return
        began = time.perf_counter()  # ◄ đo thời gian vẽ
        self._replace_answer(lambda: self._draw_progress(ask))  # ◄ xóa từ mốc rồi vẽ lại
        self._redraw_cost = time.perf_counter() - began  # ◄ lưu thời gian

    def _replace_answer(self, draw: Callable[[], None], mark: str = ANSWER_MARK) -> None:  # ◄ xóa từ mốc và vẽ lại
        """Xóa từ mốc tới cuối rồi vẽ lại."""
        self._write(lambda: (self.md.truncate(mark), draw()))  # ◄ `truncate` xóa từ mốc tới cuối; tuple dùng để chạy hai việc trong một biểu thức lambda

    def _tick(self, ask: _Ask) -> None:  # ◄ bộ đếm giây
        """Mỗi giây cập nhật thời gian chờ ở dòng trạng thái."""
        if ask is not self._ask:  # ◄ không còn là câu hiện tại thì ngừng chuỗi `after`
            return
        seconds = int(time.monotonic() - ask.started)  # ◄ số giây
        text = f"Chatbot đang trả lời... {seconds} giây  ·  Esc để dừng"  # ◄ chữ trạng thái
        if seconds >= SLOW_SECONDS and not ask.text:  # ◄ lâu quá mà chưa có chữ
            text = f"Câu này mất nhiều thời gian hơn bình thường ({seconds} giây). Bạn có thể đợi hoặc bấm Dừng."
        if time.monotonic() >= self._flash_until:  # ◄ chưa hết thời gian giữ thông báo ngắn
            self._set_status(text)
        self.later(1000, self._tick, ask)  # ◄ hẹn lần sau sau 1 giây
```

**Vì sao viết như vậy.** Vẽ lại Markdown mỗi lần có mẩu chữ sẽ làm giao diện treo khi câu trả lời dài. Cách làm: gom nhiều mẩu vào một lần vẽ, và chờ lâu gấp ba thời gian lần vẽ trước. Ví dụ lần vẽ trước mất 100 ms thì lần sau hẹn sau 300 ms, giao diện rảnh ít nhất 2/3 thời gian.

### Dòng 825–845 — `_finish`, `_on_answer_done`

```python
    def _finish(self) -> None:
        """Câu đang hỏi đã kết thúc (xong, lỗi hoặc dừng)."""  # ◄ kết thúc một câu (xong, lỗi hay dừng)
        self.cancel_later(self._redraw_id)  # ◄ hủy hẹn vẽ
        self._redraw_id = None  # ◄ xóa id
        self._redraw_cost = 0.0  # ◄ đặt lại chi phí
        self._ask = None  # ◄ không còn câu đang hỏi
        self._set_status("")  # ◄ xóa trạng thái
        self._refresh_controls()  # ◄ cập nhật nút

    def _on_answer_done(self, ask: _Ask, final: Optional[Dict[str, Any]]) -> None:  # ◄ callback thành công
        if ask is not self._ask or final is None:  # ◄ bỏ nếu không còn là câu hiện tại hoặc kết quả rỗng
            return
        self._finish()  # ◄ kết thúc
        answer = final.get("answer")  # ◄ câu trả lời cuối cùng từ server
        # ◄ vẽ lại bằng bản cuối (dùng phần đã nhận nếu server không trả `answer`)
        self._replace_answer(lambda: self._draw_answer(answer if isinstance(answer, str) and answer else ask.text,
                                                       final.get("sources"), final.get("warnings")))
        self.current_id = ask.conversation_id  # ◄ id cuộc
        # ◄ chưa "ok" nhưng hỏi được thì máy chủ đã trở lại
        if self.connection != "ok":                         # vừa hỏi được nghĩa là máy chủ đã trở lại
            self.connect()
        self._touch(ask.conversation_id)  # ◄ đưa cuộc lên đầu danh sách
        self._refresh_controls()  # ◄ cập nhật nút
```

### Dòng 847–876 — `stop`, `_on_answer_error`, `_fail`

```python
    def stop(self) -> None:  # ◄ dừng câu đang trả lời
        """Dừng câu đang trả lời. Giao diện dùng lại được ngay, luồng nền tự kết thúc sau."""
        ask = self._ask
        if ask is None:  # ◄ không có thì thôi
            return
        ask.stop.set()  # ◄ bật cờ dừng cho luồng nền
        ask.client.cancel()  # ◄ hủy kết nối mạng đang đọc
        self._fail(ask, "Đã dừng. Phần trả lời dở có thể không được lưu trong cuộc trò chuyện.")  # ◄ đánh dấu câu lỗi với lý do

    def _on_answer_error(self, ask: _Ask, error: BaseException) -> None:  # ◄ callback lỗi
        if ask is not self._ask:  # ◄ bỏ nếu không phải câu hiện tại
            return
        if isinstance(error, ChatbotError):  # ◄ lỗi đã được client làm sẵn thông điệp tiếng Việt
            reason = str(error)
        else:
            reason = "Có lỗi không mong đợi khi gọi Chatbot. Xem tệp nhật ký để biết thêm."  # ◄ lỗi lạ: câu chung chung
        if isinstance(error, ChatbotClosed):  # ◄ cuộc đã lưu trữ
            self._closed = True  # ◄ ghi nhận
        self._fail(ask, reason)  # ◄ đánh dấu thất bại
        # ◄ cuộc đã bị xóa trên server
        if isinstance(error, ChatbotNotFound):              # cuộc trò chuyện đã bị xóa: lần sau tạo cuộc mới
            self._forget(ask.conversation_id)  # ◄ bỏ khỏi danh sách
            self.current_id = ask.conversation_id = None  # ◄ `current_id = ask.conversation_id = None` (gán chuỗi): lần hỏi lại sẽ tạo cuộc mới
        self._handle_error(error, quiet=True)  # ◄ phân loại cho kết nối nhưng không hiện thông báo trùng
        self._refresh_controls()

    def _fail(self, ask: _Ask, reason: str) -> None:  # ◄ đánh dấu câu thất bại
        ask.failure = reason  # ◄ lưu lý do
        self._finish()  # ◄ kết thúc
        self._failed = ask  # ◄ giữ để còn nút "Thử lại"
        self._draw_failed(ask)  # ◄ vẽ phần lỗi
```

### Dòng 878–916 — `_draw_failed`, `_drop_failed`, `_retry`, `_edit`

```python
    def _draw_failed(self, ask: _Ask, actions: bool = True) -> None:  # ◄ vẽ khối lỗi
        """Giữ phần đã nhận, ghi rõ lý do, kèm nút để không phải gõ lại câu hỏi."""
        def draw():  # ◄ hàm vẽ
            if ask.text:  # ◄ giữ phần đã nhận
                self.md.render(ask.text)
            self.md.write(f"⚠ {ask.failure}\n", "md_warn", small=True)  # ◄ dòng cảnh báo
            if actions:  # ◄ có nút xử lý
                self.md.action("Hỏi trong cuộc trò chuyện mới" if self._closed else "Thử lại",  # ◄ nếu cuộc đã lưu trữ thì nhãn đổi
                               lambda: self._retry(ask))
                self.md.write("    ", small=True)  # ◄ khoảng trắng giữa hai nút
                self.md.action("Sửa câu hỏi", lambda: self._edit(ask))  # ◄ nút "Sửa câu hỏi"
                self.md.write("\n", small=True)
            self.md.gap()

        self._replace_answer(draw)  # ◄ thay phần từ mốc trả lời

    def _drop_failed(self, ask: _Ask) -> bool:  # ◄ gỡ câu lỗi khỏi khung
        """Gỡ câu lỗi khỏi khung chat (để hỏi lại). False nếu nó không còn là mục cuối cùng."""
        if ask is not self._failed or self._ask is not None:  # ◄ không phải câu lỗi cuối cùng
            return False
        self._failed = None  # ◄ xóa tham chiếu
        if self._closed:  # ◄ cuộc đã lưu trữ thì mở cuộc mới
            self.new_conversation()
        else:
            self._write(lambda: self.md.truncate(QUESTION_MARK), scroll="end")  # ◄ xóa từ mốc câu hỏi
        return True

    def _retry(self, ask: _Ask) -> None:  # ◄ nút "Thử lại"
        if self.composer.mode == "disabled" and not self._closed:  # ◄ ô nhập bị khóa thì chưa gửi lại
            self._flash("Chưa gửi lại được: hãy xử lý thông báo ở phía trên trước.")
            return
        if self._drop_failed(ask):  # ◄ gỡ rồi hỏi lại câu cũ
            self._start(ask.question)

    def _edit(self, ask: _Ask) -> None:  # ◄ nút "Sửa câu hỏi"
        if self._drop_failed(ask):
            self.composer.set_text(ask.question)  # ◄ đưa câu hỏi về ô nhập
            if self._is_blank():  # ◄ nếu thành màn trống
                self._show_welcome()  # ◄ vẽ lại màn chào
```

### Dòng 918–946 — Đổi tên: `_editable`, `rename_current`, `_ask_title`

```python
    # ------------------------------------------------------------ đổi tên / lưu trữ
    def _editable(self) -> bool:  # ◄ có được đổi tên/lưu trữ ngay lúc này không
        return self.current_id is not None and self._ask is None and not self._read_only and self.client is not None

    def rename_current(self) -> None:  # ◄ nút "Đổi tên"
        if not self._editable():
            return
        conversation_id, old = self.current_id, self.title_label.cget("text")  # ◄ id và tên cũ
        title = self._ask_title("" if old == NO_TITLE else old)  # ◄ hộp nhập; tên rỗng khi chưa có tiêu đề
        if not title or title == old:  # ◄ rỗng hoặc không đổi thì thôi
            return

        def renamed(conv: Dict[str, Any]) -> None:  # ◄ callback thành công
            name = conv.get("title") or title  # ◄ tên server trả
            item = self._find(conversation_id)  # ◄ tìm trong danh sách
            if item is not None:
                item["title"] = name  # ◄ cập nhật
                self._redraw_list()
            if self.current_id == conversation_id:          # có thể đã chuyển sang cuộc khác  # ◄ chỉ đổi tiêu đề nếu còn đang xem cuộc đó
                self.title_label.configure(text=name)

        self._call(self.client.rename, conversation_id, title[:200], on_success=renamed,  # ◄ chạy nền, tên tối đa 200 ký tự
                   on_error=self._handle_error, name="ChatRename")

    def _ask_title(self, current: str) -> str:  # ◄ hộp nhập tiêu đề
        """Hộp nhập tiêu đề, điền sẵn tiêu đề hiện tại."""
        # ◄ `self` (trang) làm mốc: hộp thoại hiện phía trên cửa sổ chính và giữ quyền nhập liệu
        dialog = AppInputDialog(self, title="Đổi tên cuộc trò chuyện", text="Tiêu đề mới:",
                                initial_value=current)  # ◄ tiêu đề hiện tại được điền sẵn và bôi đen
        return " ".join((dialog.get_input() or "").split())  # ◄ `get_input()` chặn tới khi đóng hộp thoại; gộp khoảng trắng
```

`AppInputDialog` là hộp thoại hỏi một dòng chữ của ứng dụng, giải thích ở mục `src/gui/app_toplevel.py` của [04_gui_ha_tang.md](04_gui_ha_tang.md). Nó thay cho `ctk.CTkInputDialog` của thư viện: hộp thoại đó hiện ra hai lần với hai kích thước, mang icon CustomTkinter thay vì icon của ứng dụng, và tạo ô nhập trễ 10 ms nên trước đây hàm này phải hẹn 120 ms mới điền sẵn được tiêu đề cũ.

`get_input()` trả `None` khi người dùng hủy. Biểu thức `(... or "")` đổi `None` thành chuỗi rỗng, `split()` rồi `" ".join()` bỏ khoảng trắng thừa ở hai đầu và giữa các từ. `rename_current` coi chuỗi rỗng là "không đổi tên".

### Dòng 948–965 — `archive_current`: lưu trữ

```python
    def archive_current(self) -> None:
        if not self._editable():  # ◄ kiểm tra được phép
            return
        # ◄ hỏi xác nhận (`BasePage.ask_yes_no`)
        if not self.ask_yes_no("Lưu trữ", "Lưu trữ cuộc trò chuyện này? Bạn sẽ không hỏi tiếp được trong đó."):
            return
        conversation_id = self.current_id  # ◄ nhớ id

        def archived(_conv: Dict[str, Any]) -> None:  # ◄ callback thành công
            if self.current_id == conversation_id and self._ask is None:  # ◄ vẫn đang xem cuộc đó
                self.new_conversation()  # ◄ chuyển sang cuộc mới
            if self.admin_mode:  # ◄ admin vẫn thấy cuộc lưu trữ
                self.load_conversations()                   # admin vẫn thấy cuộc đã lưu trữ  # ◄ tải lại
            else:
                self._forget(conversation_id)  # ◄ người dùng thường: bỏ khỏi danh sách
            self._flash("Đã lưu trữ cuộc trò chuyện.")  # ◄ báo thành công

        # ◄ chạy nền `client.disable`
        self._call(self.client.disable, conversation_id, on_success=archived, on_error=self._handle_error,
                   name="ChatArchive")
```

**Tóm tắt luồng chạy**
- Người dùng bấm mục Trò chuyện: `navigation.py` gọi `_load_chat_page`, tạo `ChatPage`; `on_show` gọi `connect`.
- `connect` tạo `ChatbotClient.from_env`, chạy `client.connect` nền; thành công thì `_on_connected` rồi `load_conversations`.
- Mở cuộc: `open_conversation` tải 30 lượt gần nhất, `_show_conversation` vẽ.
- Gửi: `send` kiểm tra, `_start` vẽ câu hỏi, `_ask_worker` (nền) tạo cuộc nếu cần rồi `ask_stream`; mỗi sự kiện qua `self.ui` tới `_on_stream_event`, `_redraw_stream` vẽ giãn nhịp.
- Xong: `_on_answer_done` vẽ bản cuối kèm nguồn, đưa cuộc lên đầu danh sách. Lỗi/Dừng: `_fail` giữ phần đã nhận và nút Thử lại.
- Rời trang: `on_hide` dừng tự kết nối lại; đóng trang: `cleanup` dừng câu đang hỏi.

**Lưu ý khi sửa tệp này**
- Mọi thao tác ghi vào ô Text phải qua `_write` (mở khóa/khóa lại); ghi trực tiếp sẽ không có tác dụng vì ô ở trạng thái `disabled`.
- Mọi callback từ luồng nền phải so `view`/`request`/`ask` với bản hiện tại; bỏ kiểm tra này sẽ làm kết quả cũ đè lên nội dung mới.
- Thêm trạng thái kết nối phải thêm vào `CONNECTION` và vào các điều kiện của `_refresh_controls`.
- `_load_user_labels` chạy ở luồng nền và gọi `self.db.get_information_all_user()` (dịch vụ CSDL dùng chung, có `DatabaseConcurrencyMixin` điều phối truy cập); không đưa lệnh CSDL nặng khác vào luồng giao diện.


## `src/gui/chat_widgets.py`

**Vai trò.** Chứa các khối giao diện nhỏ của trang Trò chuyện và vài hàm định dạng thuần túy. Chỉ [`src/gui/chat_window.py`](../../src/gui/chat_window.py) import tệp này. Tệp không gọi mạng và không biết gì về Chatbot: nó nhận hàm gọi lại (`on_open`, `on_send`, `on_stop`, `describe`) rồi báo sự kiện qua các hàm đó. Nó dựa vào `get_scaling` ([`src/gui/dpi.py`](../../src/gui/dpi.py)) để đổi pixel theo tỉ lệ DPI và `COLOR` ([`src/utils/constants.py`](../../src/utils/constants.py)) cho màu.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Hằng số màu, giới hạn | 22–31 | Màu chung, `MAX_QUESTION`, `INPUT_MAX_LINES`... |
| `parse_time`, `format_time`, `day_group` | 37–69 | Đổi chuỗi ISO của server sang giờ máy này, nhóm theo ngày |
| `fold`, `elide`, `format_sources` | 72–104 | Bỏ dấu để tìm kiếm, cắt chữ theo pixel, định dạng nguồn trích |
| `NoticeBar` | 110–167 | Thanh thông báo có nút xử lý |
| `ConversationList` | 173–275 | Ô tìm kiếm và danh sách nhóm theo ngày, tái dùng widget |
| `Composer` | 281–389 | Ô nhập tự giãn, nút Gửi/Dừng, bộ đếm ký tự |

### Dòng 1–9 — Docstring đầu tệp

```python
# ◄ mô tả ba khối giao diện: NoticeBar, ConversationList, Composer
"""
Các khối giao diện của trang "Trò chuyện" (gui/chat_window.py):

- NoticeBar        : thanh thông báo có nút xử lý ("Thử lại"...), thay cho hộp thoại bật lên.
- ConversationList : danh sách cuộc trò chuyện, tìm theo tiêu đề, nhóm theo ngày.
- Composer         : ô nhập câu hỏi tự giãn theo nội dung + nút Gửi/Dừng.

Các khối này không gọi mạng và không biết gì về Chatbot: chỉ hiển thị và báo sự kiện qua hàm được truyền vào.
"""
```

### Dòng 10–32 — Import và hằng số

```python
from __future__ import annotations  # ◄ cho phép gợi ý kiểu dùng tên lớp khai báo sau

import math  # ◄ `math.ceil` làm tròn lên khi đổi pixel
import unicodedata  # ◄ `unicodedata` tách dấu tiếng Việt để tìm kiếm không dấu
from datetime import datetime, timedelta  # ◄ `datetime`, `timedelta` để nhóm theo ngày
from typing import Any, Callable, Dict, List, Optional, Tuple

import customtkinter as ctk  # ◄ CustomTkinter

from gui.dpi import get_scaling  # ◄ tỉ lệ DPI của cửa sổ chứa widget
from utils.constants import COLOR  # ◄ bảng màu chung

NO_TITLE = "(Chưa có tiêu đề)"  # ◄ tiêu đề hiện thay cho cuộc trò chuyện chưa có tiêu đề
TEXT_COLOR = ("gray10", "gray90")  # ◄ cặp màu (sáng, tối): CustomTkinter tự chọn theo chế độ giao diện
MUTED_COLOR = ("gray40", "gray65")  # ◄ màu chữ mờ
HOVER_COLOR = ("gray80", "gray30")  # ◄ màu khi rê chuột
SELECTED_COLOR = ("#cfe4f7", "#27435a")  # ◄ màu mục đang chọn

MAX_QUESTION = 10_000               # ký tự; dài hơn thì nên đưa vào tài liệu thay vì dán vào ô chat  # ◄ giới hạn 10 000 ký tự; `10_000` dấu gạch dưới chỉ để dễ đọc
COUNTER_FROM = 8_000                # từ bấy nhiêu ký tự thì hiện bộ đếm  # ◄ từ 8 000 ký tự thì hiện bộ đếm
INPUT_MAX_LINES = 7                 # ô nhập cao tối đa bấy nhiêu dòng, dài hơn thì cuộn  # ◄ ô nhập cao tối đa 7 dòng
TITLE_PIXELS = 208                  # bề rộng chữ tối đa của một dòng trong danh sách (tỉ lệ 100%)  # ◄ bề rộng chữ tối đa của tiêu đề trong danh sách ở tỉ lệ 100%

```

`MAX_QUESTION` được `ChatPage.send` ([`src/gui/chat_window.py`](../../src/gui/chat_window.py) dòng 703) dùng để từ chối câu hỏi quá dài; con số này nên khớp giới hạn của máy chủ Chatbot, nhưng tệp này không tự kiểm tra điều đó.

### Dòng 34–56 — `parse_time` và `format_time`

```python
# ◄ ba dòng chú thích phân vùng "Hàm phụ"
# --------------------------------------------------------------------------- #
# Hàm phụ
# --------------------------------------------------------------------------- #
def parse_time(value: Any) -> Optional[datetime]:  # ◄ đọc chuỗi giờ ISO 8601 từ server
    """Chuỗi ISO 8601 của server -> datetime giờ máy này (None nếu không đọc được)."""
    if not isinstance(value, str) or not value:  # ◄ không phải chuỗi hoặc rỗng
        return None
    try:  # ◄ thử đọc
        moment = datetime.fromisoformat(value)  # ◄ `fromisoformat` hiểu cả "2026-12-25T09:30:00+00:00"
    except ValueError:  # ◄ chuỗi sai định dạng
        return None
    return moment.astimezone().replace(tzinfo=None) if moment.tzinfo else moment  # ◄ có múi giờ thì đổi sang giờ máy này (`astimezone()`) rồi bỏ thông tin múi giờ để so sánh với `datetime.now()`


def format_time(value: Any, now: Optional[datetime] = None) -> str:  # ◄ định dạng giờ hiển thị
    """Hôm nay: '09:30'; trong năm: '17/12 09:30'; năm khác: '17/12/2025'."""  # ◄ ba kiểu: hôm nay "09:30", cùng năm "17/12 09:30", năm khác "17/12/2025"
    moment = parse_time(value)  # ◄ đọc giờ
    if moment is None:  # ◄ không đọc được thì chuỗi rỗng
        return ""
    now = now or datetime.now()  # ◄ `now` tham số để dễ kiểm thử
    if moment.date() == now.date():  # ◄ cùng ngày
        return moment.strftime("%H:%M")
    return moment.strftime("%d/%m %H:%M" if moment.year == now.year else "%d/%m/%Y")  # ◄ cùng năm thì có giờ phút, khác năm chỉ có ngày
```

**Vì sao viết như vậy.** Server có thể trả giờ UTC có múi giờ, còn giao diện cần giờ địa phương Windows. Chuỗi không có múi giờ (naive) được coi là đã ở giờ máy này, không đổi.

### Dòng 59–90 — `day_group`, `fold`, `elide`

```python
def day_group(value: Any, now: Optional[datetime] = None) -> str:  # ◄ nhóm ngày cho danh sách
    """Nhóm hiển thị trong danh sách: Hôm nay / Hôm qua / 7 ngày qua / Cũ hơn."""
    moment = parse_time(value)  # ◄ đọc giờ
    if moment is None:
        return "Cũ hơn"  # ◄ không đọc được thì vào nhóm "Cũ hơn"
    today = (now or datetime.now()).date()  # ◄ ngày hôm nay theo máy
    if moment.date() >= today:  # ◄ hôm nay hoặc tương lai (đồng hồ lệch) đều coi là "Hôm nay"
        return "Hôm nay"
    if moment.date() == today - timedelta(days=1):  # ◄ đúng hôm qua
        return "Hôm qua"
    return "7 ngày qua" if moment.date() > today - timedelta(days=7) else "Cũ hơn"  # ◄ trong 7 ngày gần đây


def fold(text: str) -> str:  # ◄ chuẩn hóa chuỗi để so khớp không dấu
    """Bỏ dấu + chữ thường để tìm kiếm: gõ "loi tem" vẫn ra "Lỗi tem"."""
    decomposed = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))  # ◄ `NFD` tách chữ có dấu thành chữ gốc cộng dấu rời; "đ" không tách được nên đổi tay thành "d"
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))  # ◄ bỏ các ký tự là dấu rời


def elide(text: str, font: ctk.CTkFont, pixels: int) -> str:  # ◄ cắt chữ vừa chiều rộng
    """Cắt chữ cho vừa `pixels` (đo bằng phông thật, tỉ lệ 100%), thêm dấu … nếu bị cắt."""
    text = " ".join(text.split())  # ◄ gộp khoảng trắng và xuống dòng
    if font.measure(text) <= pixels:  # ◄ `font.measure` đo chiều rộng thật bằng pixel
        return text
    low, high = 0, len(text)  # ◄ tìm nhị phân độ dài lớn nhất còn vừa
    while low < high:                                   # tìm nhị phân độ dài lớn nhất còn vừa
        middle = (low + high + 1) // 2  # ◄ lấy điểm giữa, làm tròn lên
        if font.measure(text[:middle].rstrip() + "…") <= pixels:  # ◄ thử độ dài `middle` kèm dấu "…"
            low = middle
        else:
            high = middle - 1
    return text[:low].rstrip() + "…"  # ◄ chốt kết quả
```

### Dòng 93–104 — `format_sources`

```python
def format_sources(sources: Optional[List[Dict[str, Any]]]) -> str:
    """Danh sách nguồn (chỉ nguồn được trích) -> vài dòng chữ dưới câu trả lời."""  # ◄ tạo chuỗi các nguồn
    lines = []  # ◄ danh sách dòng
    for src in sources or []:  # ◄ `sources or []` chịu được `None`
        if not isinstance(src, dict) or not src.get("cited"):  # ◄ bỏ phần tử sai kiểu và nguồn không được trích (`cited` sai)
            continue
        if src.get("type") == "database":  # ◄ nguồn là CSDL
            # ◄ "[1] CSDL tên (12 dòng)"
            lines.append(f"[{src.get('n')}] CSDL {src.get('database', '')} ({src.get('rows', 0)} dòng)")
        else:
            where = f" – {src['location']}" if src.get("location") else ""  # ◄ nguồn là tài liệu, kèm vị trí (trang) nếu có
            lines.append(f"[{src.get('n')}] {src.get('file_name') or src.get('file', '')}{where}")  # ◄ "[2] tên_tệp – vị trí"
    return "\n".join(lines)  # ◄ ghép các dòng
```

### Dòng 107–132 — `NoticeBar`: khai báo và dựng

```python
# ◄ ba dòng chú thích phân vùng "Thanh thông báo"
# --------------------------------------------------------------------------- #
# Thanh thông báo
# --------------------------------------------------------------------------- #
class NoticeBar(ctk.CTkFrame):  # ◄ khung thông báo
    """Thông báo nằm ngay trong trang, không chặn thao tác. Ẩn cho tới khi gọi show()."""

    COLORS = {  # ◄ ba kiểu thông báo: màu nền (sáng, tối) và màu chữ (sáng, tối)
        "error": (("#fdecea", "#4a2323"), ("#8c1d18", "#f8c9c4")),
        "warning": (("#fff4d6", "#463a18"), ("#6b4e00", "#f5dd9d")),
        "info": (("#e3effb", "#20364a"), ("#1b4f7a", "#bcdcf5")),
    }

    def __init__(self, parent, **grid_options):  # ◄ `grid_options` là vị trí đặt khung khi hiện
        super().__init__(parent, corner_radius=8)  # ◄ bo góc 8
        self._grid_options = grid_options  # ◄ lưu vị trí để `show` đặt lại
        self._command: Optional[Callable[[], None]] = None  # ◄ hàm chạy khi bấm nút xử lý
        self._font = ctk.CTkFont(size=13)  # ◄ phông chữ nút
        self.message = ""                               # nội dung đang hiện ("" = đang ẩn)  # ◄ nội dung đang hiện; rỗng nghĩa là đang ẩn
        self.grid_columnconfigure(0, weight=1)  # ◄ cột 0 giãn
        self.label = ctk.CTkLabel(self, text="", anchor="w", justify="left")  # ◄ nhãn nội dung
        self.label.grid(row=0, column=0, sticky="ew", padx=(12, 8), pady=8)  # ◄ lề trái 12, phải 8
        # ◄ nút xử lý (chưa `grid`; chỉ hiện khi có hành động)
        self.button = ctk.CTkButton(self, text="", width=60, height=28, font=self._font, command=self._run)
        # ◄ nút đóng "✕"
        self.close_button = ctk.CTkButton(self, text="✕", width=28, height=28, fg_color="transparent",
                                          hover_color=HOVER_COLOR, text_color=TEXT_COLOR, command=self.hide)
        self.close_button.grid(row=0, column=2, padx=(0, 6), pady=6)  # ◄ cột 2 là nút đóng
        self.bind("<Configure>", lambda _event: self._wrap())  # ◄ đổi kích thước thì tính lại độ rộng xuống dòng
```

### Dòng 134–167 — `NoticeBar`: xuống dòng, `show`, `hide`, `_run`

```python
    def _wrap(self) -> None:  # ◄ tính độ rộng xuống dòng
        """
        Xuống dòng theo bề rộng của CẢ THANH trừ các nút. Không đo bề rộng của nhãn: bề rộng nhãn thay đổi
        theo chính wraplength vừa đặt, nên thanh sẽ nhảy 1 dòng <-> 2 dòng không dừng và làm treo giao diện.
        """
        buttons = [self.close_button] + ([self.button] if self.button.winfo_manager() else [])  # ◄ các nút đang chiếm chỗ (nút xử lý chỉ tính khi đã `grid`)
        used = sum(int(button.cget("width")) for button in buttons) + 48    # 48: tổng các khoảng lề  # ◄ tổng bề rộng nút cộng khoảng lề
        width = int(self.winfo_width() / get_scaling(self)) - used  # ◄ bề rộng thanh trừ phần nút, đổi về đơn vị gốc (chia cho tỉ lệ DPI)
        if width > 50 and width != self.label.cget("wraplength"):  # ◄ chỉ đổi khi đủ rộng và khác giá trị hiện có, để không gây vòng lặp cấu hình lại
            self.label.configure(wraplength=width)  # ◄ đặt `wraplength` của nhãn

    def show(self, message: str, kind: str = "error", action: str = "",  # ◄ hiện thông báo
             command: Optional[Callable[[], None]] = None) -> None:
        background, foreground = self.COLORS.get(kind, self.COLORS["info"])  # ◄ chọn màu theo loại; loại lạ dùng "info"
        self.message, self._command = message, command  # ◄ lưu nội dung và hành động
        self.configure(fg_color=background)  # ◄ màu nền
        self.label.configure(text=message, text_color=foreground)  # ◄ chữ và màu chữ
        if action and command is not None:  # ◄ có hành động
            self.button.configure(text=action, width=self._font.measure(action) + 24)  # ◄ đặt chữ và độ rộng nút theo chữ
            self.button.grid(row=0, column=1, padx=(0, 4), pady=6)  # ◄ đặt nút vào cột 1
        else:
            self.button.grid_forget()  # ◄ không có hành động thì gỡ nút
        self.grid(**self._grid_options)  # ◄ đặt cả thanh vào trang
        self._wrap()  # ◄ tính lại xuống dòng

    def hide(self) -> None:  # ◄ ẩn thông báo
        self.message, self._command = "", None  # ◄ xóa trạng thái
        self.grid_forget()  # ◄ gỡ khỏi `grid` (ẩn)

    def _run(self) -> None:  # ◄ bấm nút xử lý
        command = self._command  # ◄ lấy hàm trước khi ẩn
        self.hide()  # ◄ ẩn thanh trước khi chạy hàm (hàm có thể hiện thông báo mới)
        if command is not None:
            command()  # ◄ chạy hành động
```

**Vì sao viết như vậy.** Docstring của `_wrap` nêu một lỗi thật đã từng gặp: nếu đo bề rộng của chính nhãn thì khi đổi `wraplength` bề rộng nhãn đổi theo, thanh liên tục nhảy giữa 1 và 2 dòng và treo giao diện. Vì vậy mọi phép tính đều dựa trên bề rộng của cả thanh.

### Dòng 170–202 — `ConversationList`: khai báo và dựng

```python
# ◄ ba dòng chú thích phân vùng "Danh sách cuộc trò chuyện"
# --------------------------------------------------------------------------- #
# Danh sách cuộc trò chuyện
# --------------------------------------------------------------------------- #
class ConversationList(ctk.CTkFrame):  # ◄ khung chứa ô tìm kiếm và danh sách cuộn
    """
    Ô tìm kiếm + danh sách nhóm theo ngày.

    Widget được DÙNG LẠI giữa các lần vẽ (chỉ đổi chữ/màu khi khác trước): tạo mới hàng trăm CTkButton mỗi
    lần làm mới khiến giao diện khựng và nháy.
    """

    # ◄ `on_open(id)` gọi khi bấm một mục; `describe(conv)` cho chữ dòng 2
    def __init__(self, parent, on_open: Callable[[str], None], describe: Callable[[Dict[str, Any]], str]):
        super().__init__(parent, fg_color="transparent")  # ◄ nền trong suốt
        self._on_open = on_open  # ◄ nhớ hàm mở
        self._describe = describe                       # conv -> chữ ở dòng thứ hai  # ◄ nhớ hàm mô tả
        self._items: List[Dict[str, Any]] = []  # ◄ các cuộc đang có
        self._selected: Optional[str] = None  # ◄ mã cuộc đang chọn
        self.buttons: Dict[str, ctk.CTkButton] = {}     # mã cuộc trò chuyện -> nút đang hiện  # ◄ mã cuộc -> nút đang hiện
        self._button_pool: List[ctk.CTkButton] = []  # ◄ kho nút đã tạo để dùng lại
        self._header_pool: List[ctk.CTkLabel] = []  # ◄ kho nhãn tiêu đề nhóm đã tạo
        self._shown: Dict[Any, Tuple] = {}              # widget -> trạng thái đã vẽ  # ◄ widget -> (hàng, nội dung) đã vẽ, để chỉ vẽ lại phần thay đổi
        self._font = ctk.CTkFont(size=13)  # ◄ phông cho nút
        self.grid_columnconfigure(0, weight=1)  # ◄ cột 0 giãn
        self.grid_rowconfigure(1, weight=1)  # ◄ hàng 1 (danh sách) giãn

        self.search = ctk.CTkEntry(self, placeholder_text="Tìm theo tiêu đề...")  # ◄ ô tìm kiếm
        self.search.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 4))
        self.search.bind("<KeyRelease>", lambda _event: self._render())  # ◄ gõ phím nào cũng lọc lại
        self.search.bind("<Escape>", lambda _event: self._clear_search())  # ◄ Esc xóa tìm kiếm
        self.frame = ctk.CTkScrollableFrame(self, label_text="Cuộc trò chuyện của bạn")  # ◄ khung cuộn của CustomTkinter, có nhãn tiêu đề trên cùng
        self.frame.grid(row=1, column=0, sticky="nsew", padx=4, pady=(4, 0))
        self.frame.grid_columnconfigure(0, weight=1)  # ◄ cột 0 của khung giãn
        # ◄ nhãn thông báo "chưa có cuộc nào" (chưa `grid`)
        self.empty_label = ctk.CTkLabel(self.frame, text="", text_color=MUTED_COLOR, wraplength=210, justify="left")
```

### Dòng 204–223 — `set_title`, `set_items`, `select`, `_paint`

```python
    def set_title(self, text: str) -> None:  # ◄ đổi nhãn tiêu đề (admin hay thường)
        self.frame.configure(label_text=text)

    def set_items(self, items: List[Dict[str, Any]]) -> None:  # ◄ nạp danh sách mới
        self._items = items  # ◄ lưu
        self._render()  # ◄ vẽ

    def select(self, conversation_id: Optional[str]) -> None:  # ◄ chọn mục
        self._selected = conversation_id  # ◄ lưu mã
        for cid, button in self.buttons.items():  # ◄ tô lại mọi nút hiện có
            self._paint(button, cid)

    def _clear_search(self) -> None:  # ◄ xóa ô tìm kiếm
        self.search.delete(0, "end")
        self._render()  # ◄ vẽ lại

    def _paint(self, button: ctk.CTkButton, cid: str) -> None:  # ◄ tô một nút
        color = SELECTED_COLOR if cid == self._selected else "transparent"  # ◄ mục chọn có màu riêng, còn lại trong suốt
        if button.cget("fg_color") != color:  # ◄ chỉ cấu hình khi màu khác để khỏi vẽ lại thừa
            button.configure(fg_color=color)
```

### Dòng 225–247 — `_render`: vẽ danh sách có lọc và nhóm

```python
    def _render(self) -> None:
        keyword = fold(self.search.get().strip())  # ◄ từ khóa đã bỏ dấu
        # ◄ lọc tiêu đề theo từ khóa, nếu có
        items = [c for c in self._items if keyword in fold(c.get("title") or NO_TITLE)] if keyword else self._items
        self.buttons.clear()  # ◄ xóa bảng mã -> nút (sẽ dựng lại)
        row = headers = 0  # ◄ `row` hàng hiện tại, `headers` số tiêu đề nhóm đã đặt
        group = None  # ◄ nhóm đang xét
        for index, conv in enumerate(items):  # ◄ duyệt từng cuộc
            name = day_group(conv.get("last_activity_at"))  # ◄ tên nhóm theo ngày
            if name != group:  # ◄ sang nhóm mới
                group = name
                self._place_header(headers, row, name)  # ◄ đặt nhãn nhóm
                headers, row = headers + 1, row + 1  # ◄ tăng chỉ số nhãn và hàng
            self._place_button(index, row, conv)  # ◄ đặt nút của cuộc
            row += 1  # ◄ sang hàng kế
        for widget in self._button_pool[len(items):] + self._header_pool[headers:]:  # ◄ các nút/nhãn thừa trong kho
            if self._shown.pop(widget, None) is not None:  # ◄ chỉ gỡ cái đang hiện (`pop` trả `None` nếu chưa từng hiện)
                widget.grid_forget()  # ◄ gỡ khỏi `grid` (không hủy, để tái dùng)
        if items:  # ◄ có mục nào
            self.empty_label.grid_forget()  # ◄ ẩn nhãn "chưa có"
        else:
            self.empty_label.configure(text="Không có tiêu đề nào khớp." if keyword else  # ◄ không có mục: chọn câu thông báo
                                       "Chưa có cuộc trò chuyện nào.")
            self.empty_label.grid(row=0, column=0, sticky="w", padx=8, pady=8)  # ◄ hiện nhãn
```

**Vì sao viết như vậy.** Nút và nhãn được tạo một lần rồi tái dùng (kho `_button_pool`, `_header_pool`). Với vài trăm cuộc trò chuyện, tạo mới `CTkButton` mỗi lần làm mới sẽ làm giao diện khựng và nháy.

### Dòng 249–275 — `_place_header`, `_place_button`

```python
    def _place_header(self, index: int, row: int, text: str) -> None:  # ◄ đặt nhãn nhóm ở chỉ số `index`
        if index == len(self._header_pool):  # ◄ chưa có nhãn thứ này thì tạo
            self._header_pool.append(ctk.CTkLabel(self.frame, text="", anchor="w", height=22,  # ◄ nhãn mới
                                                  font=ctk.CTkFont(size=11, weight="bold"), text_color=MUTED_COLOR))
        label = self._header_pool[index]  # ◄ lấy nhãn trong kho
        if self._shown.get(label) != (row, text):  # ◄ chỉ cập nhật nếu (hàng, chữ) khác lần trước
            label.configure(text=text)  # ◄ đổi chữ
            label.grid(row=row, column=0, sticky="ew", padx=8, pady=(6, 0))  # ◄ đặt vào hàng
            self._shown[label] = (row, text)  # ◄ ghi nhận đã vẽ

    def _place_button(self, index: int, row: int, conv: Dict[str, Any]) -> None:  # ◄ đặt nút của một cuộc
        if index == len(self._button_pool):  # ◄ chưa có nút thứ này thì tạo
            # ◄ nút mới
            self._button_pool.append(ctk.CTkButton(self.frame, text="", anchor="w", height=44, font=self._font,
                                                   fg_color="transparent", text_color=TEXT_COLOR,
                                                   hover_color=HOVER_COLOR))
        button = self._button_pool[index]  # ◄ lấy nút trong kho
        cid = conv["id"]  # ◄ mã cuộc
        # ◄ chữ hai dòng: tiêu đề đã cắt vừa bề rộng, xuống dòng, rồi dòng mô tả
        text = f"{elide(conv.get('title') or NO_TITLE, self._font, TITLE_PIXELS)}\n{self._describe(conv)}"
        if self._shown.get(button) != (row, cid, text):  # ◄ chỉ cập nhật nếu (hàng, mã, chữ) đổi
            button.configure(text=text, command=lambda: self._on_open(cid))  # ◄ `command=lambda: self._on_open(cid)`: `cid` là biến cục bộ của lần gọi này nên mỗi nút nhớ đúng mã của nó
            # ◄ `_text_label` là nhãn nội bộ của CTkButton (thuộc tính không công khai)
            label = getattr(button, "_text_label", None)    # nhãn bên trong nút, chỉ có sau khi đặt chữ
            if label is not None:
                # ◄ canh trái hai dòng chữ
                label.configure(justify="left")             # 2 dòng canh trái (CTkButton không có tùy chọn này)
            button.grid(row=row, column=0, sticky="ew", padx=2, pady=1)  # ◄ đặt nút vào hàng
            self._shown[button] = (row, cid, text)  # ◄ ghi nhận
        self.buttons[cid] = button  # ◄ ghi bảng mã -> nút
        self._paint(button, cid)  # ◄ tô theo trạng thái chọn
```

### Dòng 278–307 — `Composer`: khai báo và dựng ô nhập

```python
# ◄ ba dòng chú thích phân vùng "Ô nhập câu hỏi"
# --------------------------------------------------------------------------- #
# Ô nhập câu hỏi
# --------------------------------------------------------------------------- #
class Composer(ctk.CTkFrame):  # ◄ khung ô nhập
    """
    Ô nhập + nút Gửi. Khi Chatbot đang trả lời, nút đổi thành "Dừng" nhưng vẫn gõ sẵn được câu kế tiếp.
    Enter: gửi · Shift+Enter: xuống dòng · Esc: dừng.
    """

    HINT = "Enter: gửi  ·  Shift+Enter: xuống dòng  ·  Ctrl+N: cuộc trò chuyện mới"  # ◄ dòng gợi ý phím tắt

    def __init__(self, parent, on_send: Callable[[], None], on_stop: Callable[[], None]):  # ◄ `on_send`, `on_stop` do trang truyền vào
        super().__init__(parent, fg_color="transparent")
        self._on_send, self._on_stop = on_send, on_stop  # ◄ lưu hai hàm
        self.mode = "ready"  # ◄ chế độ: `ready`, `answering` hoặc `disabled`
        self.grid_columnconfigure(0, weight=1)  # ◄ cột 0 giãn
        box = ctk.CTkFrame(self, corner_radius=12, border_width=1)  # ◄ khung viền bo tròn
        box.grid(row=0, column=0, sticky="ew")
        box.grid_columnconfigure(0, weight=1)  # ◄ cột 0 của khung giãn
        self._font = ctk.CTkFont(size=14)  # ◄ phông ô nhập
        self._line = max(14, self._font.metrics("linespace"))  # ◄ chiều cao một dòng chữ, tối thiểu 14 pixel
        # ◄ ô nhập; `undo=True` cho Ctrl+Z, `maxundo=200` số bước hoàn tác
        self.textbox = ctk.CTkTextbox(box, height=self._height(1), wrap="word", font=self._font, border_width=0,
                                      fg_color="transparent", undo=True, maxundo=200)
        self.textbox.grid(row=0, column=0, sticky="ew", padx=(8, 4), pady=6)
        # ◄ chữ mờ "Nhập câu hỏi..." (nhãn nổi, không phải thuộc tính của ô Text)
        self.placeholder = ctk.CTkLabel(box, text="Nhập câu hỏi cho Chatbot...", font=self._font, height=20,
                                        text_color=MUTED_COLOR)
        self.placeholder.bind("<Button-1>", lambda _event: self.focus_input())  # ◄ bấm vào chữ mờ thì đưa con trỏ vào ô nhập
        self.button = ctk.CTkButton(box, text="Gửi", width=84, height=34, command=self._press)  # ◄ nút Gửi
        self.button.grid(row=0, column=1, sticky="se", padx=(4, 8), pady=8)
        self._send_colors = (self.button.cget("fg_color"), self.button.cget("hover_color"))  # ◄ nhớ màu gốc của nút Gửi để khôi phục sau khi nút từng thành "Dừng"
```

### Dòng 309–324 — `Composer`: chân ô, gắn phím

```python
        footer = ctk.CTkFrame(self, fg_color="transparent")  # ◄ chân ô nhập
        footer.grid(row=1, column=0, sticky="ew", padx=6)
        footer.grid_columnconfigure(0, weight=1)
        small = ctk.CTkFont(size=11)  # ◄ phông nhỏ
        # ◄ dòng gợi ý phím tắt
        ctk.CTkLabel(footer, text=self.HINT, anchor="w", height=18, text_color=MUTED_COLOR, font=small).grid(
            row=0, column=0, sticky="w")
        # ◄ bộ đếm ký tự
        self.counter = ctk.CTkLabel(footer, text="", anchor="e", height=18, text_color=MUTED_COLOR, font=small)
        self.counter.grid(row=0, column=1, sticky="e")

        self._inner = self.textbox._textbox             # pylint: disable=protected-access  # ◄ `_textbox` là ô `tk.Text` bên trong CustomTkinter
        self.textbox.bind("<Return>", self._on_enter)  # ◄ Enter
        self.textbox.bind("<KP_Enter>", self._on_enter)  # ◄ Enter ở bàn phím số
        self.textbox.bind("<Escape>", lambda _event: self._on_stop())  # ◄ Esc dừng
        self.textbox.bind("<<Modified>>", self._on_modified)  # ◄ `<<Modified>>` sự kiện ảo của Text khi nội dung đổi
        self.textbox.bind("<Configure>", lambda _event: self._resize())  # ◄ cỡ ô đổi thì tính lại chiều cao
        self._refresh()  # ◄ vẽ trạng thái ban đầu
```

### Dòng 326–361 — `Composer`: nội dung, chế độ, phím Enter

```python
    # ◄ nhóm phương thức về nội dung
    # ----- nội dung
    def text(self) -> str:  # ◄ lấy chữ đã `strip`
        return self.textbox.get("1.0", "end-1c").strip()  # ◄ `end-1c` bỏ ký tự xuống dòng Tk luôn thêm cuối

    def set_text(self, text: str) -> None:  # ◄ điền chữ
        """Điền sẵn chữ (câu gợi ý, câu hỏi gửi lỗi) và đặt con trỏ ở cuối."""
        self.textbox.delete("1.0", "end")  # ◄ xóa hết
        self.textbox.insert("1.0", text)  # ◄ chèn mới
        self.textbox.see("end")  # ◄ đưa con trỏ cuối
        self.focus_input()  # ◄ focus

    def clear(self) -> None:  # ◄ xóa ô
        self.textbox.delete("1.0", "end")

    def focus_input(self) -> None:  # ◄ đưa con trỏ vào ô
        self.textbox.focus_set()  # ◄ `focus_set`

    # ----- trạng thái
    def set_mode(self, mode: str) -> None:  # ◄ đổi chế độ
        """ready: gửi được · answering: nút thành "Dừng" · disabled: chưa dùng được / chỉ xem."""  # ◄ ba chế độ
        self.mode = mode  # ◄ lưu chế độ
        if mode == "answering":  # ◄ đang trả lời
            # ◄ nút "■ Dừng" đỏ
            self.button.configure(text="■ Dừng", state="normal", fg_color=COLOR["DANGER_BUTTON_COLOR"],
                                  hover_color="#c0392b")
        else:
            self.button.configure(text="Gửi", state="normal" if mode == "ready" else "disabled",  # ◄ còn lại: nút "Gửi", bật chỉ khi `ready`
                                  fg_color=self._send_colors[0], hover_color=self._send_colors[1])  # ◄ khôi phục màu gốc

    def _press(self) -> None:  # ◄ bấm nút
        (self._on_stop if self.mode == "answering" else self._on_send)()  # ◄ đang trả lời thì Dừng, ngược lại Gửi; `(...)()` chọn hàm rồi gọi

    def _on_enter(self, event) -> Optional[str]:  # ◄ Enter
        if event.state & 0x0001:                        # Shift đang giữ -> xuống dòng bình thường  # ◄ `event.state & 0x0001` là bit Shift của Tk
            return None  # ◄ trả `None` để Tk xử lý bình thường (xuống dòng)
        self._on_send()  # ◄ gửi
        return "break"                                  # không chèn ký tự xuống dòng  # ◄ `"break"` chặn Tk chèn ký tự xuống dòng
```

### Dòng 363–389 — `Composer`: tự giãn chiều cao, chữ mờ, bộ đếm

```python
    # ◄ nhóm phương thức tự giãn
    # ----- tự giãn, chữ mờ, bộ đếm
    def _height(self, lines: int) -> int:  # ◄ chiều cao ô nhập cho `lines` dòng
        return lines * self._line + 16  # ◄ cộng 16 pixel lề

    def _on_modified(self, _event=None) -> None:  # ◄ `<<Modified>>` đã nổ
        if self._inner.edit_modified():  # ◄ cờ `edit_modified` bật khi nội dung đổi
            self._inner.edit_modified(False)            # Tk chỉ báo lại sau khi cờ được hạ  # ◄ hạ cờ, vì Tk chỉ báo sự kiện tiếp theo sau khi cờ được hạ
            self._refresh()  # ◄ cập nhật các thành phần phụ

    def _refresh(self) -> None:  # ◄ cập nhật theo nội dung
        content = self.textbox.get("1.0", "end-1c")  # ◄ lấy chữ
        if content:  # ◄ có chữ
            self.placeholder.place_forget()  # ◄ ẩn chữ mờ
        else:
            self.placeholder.place(x=16, y=12)  # ◄ rỗng thì hiện chữ mờ
        size = len(content)  # ◄ số ký tự
        # ◄ từ 8 000 ký tự trở lên hiện "9.500/10.000 ký tự" (kiểu số Việt: dấu chấm)
        self.counter.configure(text=f"{size:,}/{MAX_QUESTION:,} ký tự".replace(",", ".") if size >= COUNTER_FROM else "",
                               # ◄ quá giới hạn thì chữ đỏ
                               text_color=COLOR["ERROR_COLOR"] if size > MAX_QUESTION else MUTED_COLOR)
        self._resize()  # ◄ chỉnh chiều cao

    def _resize(self) -> None:  # ◄ chỉnh chiều cao ô nhập
        """Cao theo nội dung. Đo bằng pixel thật vì dòng có dấu tiếng Việt có thể cao hơn dòng thường."""
        pixels = self._inner.count("1.0", "end", "ypixels")  # ◄ `count(..., "ypixels")` đếm chiều cao pixel thật của nội dung
        pixels = (pixels[0] if isinstance(pixels, tuple) else pixels) or 0  # ◄ kết quả có thể là tuple hoặc số
        # ◄ giới hạn từ 1 dòng tới 7 dòng, tính cả DPI
        height = min(max(math.ceil(pixels / get_scaling(self)) + 16, self._height(1)), self._height(INPUT_MAX_LINES))
        if height != self.textbox.cget("height"):  # ◄ chỉ cấu hình khi đổi
            self.textbox.configure(height=height)  # ◄ đặt chiều cao mới
```

**Tóm tắt luồng chạy**
- `ChatPage` tạo `NoticeBar`, `ConversationList`, `Composer` khi dựng giao diện.
- Người gõ chữ: Tk phát `<<Modified>>`, `Composer._on_modified` cập nhật chữ mờ, bộ đếm, chiều cao.
- Enter: `Composer._on_enter` gọi `on_send` (là `ChatPage.send`); Esc gọi `on_stop`.
- Trang gọi `ConversationList.set_items` mỗi khi có danh sách mới; widget cũ được dùng lại.
- Lỗi hay cảnh báo: `ChatPage._notify` gọi `NoticeBar.show` kèm nút xử lý.

**Lưu ý khi sửa tệp này**
- `ConversationList` truy cập `button._text_label` (thuộc tính không công khai của CustomTkinter); đổi phiên bản CustomTkinter có thể làm dòng này mất tác dụng (đã có `getattr` nên không gây lỗi, chỉ mất canh trái).
- `Composer` dùng `self.textbox._textbox`; cũng là chi tiết nội bộ.
- Số "10.000" được tạo bằng `f"{n:,}".replace(",", ".")`, đừng thay bằng `locale` vì nó phụ thuộc cài đặt máy.
