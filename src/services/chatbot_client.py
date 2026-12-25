"""
Client gọi REST API của Chatbot (dự án AI_chatbot, endpoint /api/v1).

ĐỔI MÁY CHỦ CHATBOT: chỉ sửa MỘT dòng trong .env của app rồi mở lại app
    CHATBOT_API_URL=http://<máy chủ>:<cổng>
    Hướng dẫn đầy đủ: docs/HUONG_DAN_CHATBOT.md. Thử nhanh địa chỉ đang cấu hình (không cần đăng nhập):
        cd src && python -m services.chatbot_client

XÁC THỰC
    Mọi lệnh gọi gửi kèm header "Authorization: Bearer <token>", trong đó token là
    token phiên đăng nhập của CHÍNH app này (AuthSession.token). Server Chatbot băm
    token bằng SHA-256 rồi tra trong CSDL của app (procedure dbo.usp_Chatbot_ResolveSession)
    để biết người dùng là ai -> mỗi người chỉ thấy cuộc trò chuyện của mình. App KHÔNG gửi
    user_id: server bỏ qua user_id do client gửi.

CẤU HÌNH (.env của app)
    CHATBOT_API_URL=http://172.16.34.250:8090     (thiếu http:// hay thừa /api/v1 đều tự sửa)
    CHATBOT_TIMEOUT=300                            (tùy chọn: giây chờ tối đa giữa hai lần nhận dữ liệu)

LỖI (đều là ChatbotError, thông báo tiếng Việt hiển thị thẳng cho người dùng được)
    ChatbotConfigError   : địa chỉ sai / không phải máy chủ Chatbot / server chưa bật chế độ cần thiết
    ChatbotAuthError     : 401 – token sai/hết hạn/đã đăng xuất -> người dùng cần đăng nhập lại
    ChatbotUnavailable   : không kết nối được / quá thời gian chờ / server báo 502, 503, 504 -> thử lại được
    ChatbotInterrupted   : (là ChatbotUnavailable) mất kết nối khi câu trả lời mới về một phần
    ChatbotNotFound      : 404 – cuộc trò chuyện không còn
    ChatbotClosed        : 410 – cuộc trò chuyện đã lưu trữ/hết hạn, cần tạo cuộc mới
    KHÔNG ghi token hay nội dung hội thoại vào log.

Mọi hàm ở đây GỌI MẠNG -> chỉ gọi trong luồng nền (BasePage.run_async). Riêng cancel() gọi được từ mọi luồng.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import re
import socket
import threading
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple
from urllib.parse import urlsplit

import requests

from core.env import env_text

logger = logging.getLogger(__name__)

API_PREFIX = "/api/v1"
CONNECT_TIMEOUT = 5          # giây chờ kết nối tới server
HEALTH_READ_TIMEOUT = 10     # giây chờ /health (không đụng tới CSDL nên phải nhanh)
SHORT_READ_TIMEOUT = 30      # giây chờ các lệnh thường (danh sách, đổi tên...)
DEFAULT_READ_TIMEOUT = 300   # giây chờ dữ liệu khi hỏi (một câu trả lời của LLM có thể khá lâu)
MAX_DETAIL = 300             # cắt bớt thông báo lỗi dài của server
LOG_HINT = "Chi tiết lỗi xem trong logs\\<ngày>\\api.log trên máy chạy Chatbot."


# --------------------------------------------------------------------------- #
# Lỗi
# --------------------------------------------------------------------------- #
class ChatbotError(RuntimeError):
    """Lỗi khi gọi Chatbot; `status` là mã HTTP (0 = không có phản hồi HTTP)."""

    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


class ChatbotConfigError(ChatbotError):
    """Cấu hình sai (địa chỉ hoặc server): thử lại không giúp được, phải sửa cấu hình."""


class ChatbotAuthError(ChatbotError):
    """Token không hợp lệ / hết hạn: người dùng cần đăng nhập lại."""


class ChatbotUnavailable(ChatbotError):
    """Server Chatbot không trả lời hoặc tạm thời không phục vụ được: thử lại sau."""


class ChatbotInterrupted(ChatbotUnavailable):
    """Kết nối đứt khi câu trả lời mới về một phần."""


class ChatbotNotFound(ChatbotError):
    """Cuộc trò chuyện không tồn tại (đã xóa hoặc của người khác)."""


class ChatbotClosed(ChatbotError):
    """Cuộc trò chuyện đã lưu trữ / hết hạn: phải hỏi trong cuộc mới."""


# --------------------------------------------------------------------------- #
# Địa chỉ máy chủ
# --------------------------------------------------------------------------- #
def normalize_url(raw: Optional[str]) -> Optional[str]:
    """
    Chuẩn hóa giá trị CHATBOT_API_URL do người dùng điền. None nếu để trống.

    Chấp nhận các cách ghi hay gặp: thiếu "http://", thừa "/" hoặc "/api/v1" ở cuối, dán cả địa chỉ
    "/docs", bọc trong dấu nháy. Sai hẳn (cổng không phải số, giao thức lạ...) -> ChatbotConfigError.
    """
    text = (raw or "").strip().strip("\"'").strip()
    if not text:
        return None
    if "://" not in text:
        text = f"http://{text}"
    try:
        parts = urlsplit(text)
        host, port = parts.hostname, parts.port            # .port ném ValueError nếu cổng không hợp lệ
    except ValueError:
        host, port, parts = None, None, None
    if parts is None or parts.scheme.lower() not in ("http", "https") or not host or re.search(r"\s", text):
        raise ChatbotConfigError(f"CHATBOT_API_URL không hợp lệ: {raw!r}. Ví dụ đúng: http://172.16.34.250:8090. "
                                 "Sửa trong tệp .env của app rồi mở lại app.")
    path = re.sub(r"(?:/api/v1(?:/.*)?|/docs|/redoc)/*$", "", parts.path.rstrip("/"), flags=re.I).rstrip("/")
    shown_host = f"[{host}]" if ":" in host else host      # IPv6
    return f"{parts.scheme.lower()}://{shown_host}{f':{port}' if port else ''}{path}"


def chatbot_url() -> Optional[str]:
    """Địa chỉ Chatbot trong .env, đã chuẩn hóa. None nếu chưa điền; ChatbotConfigError nếu điền sai."""
    return normalize_url(env_text("CHATBOT_API_URL"))


def is_internal_host(url: str) -> bool:
    """Máy trong mạng nội bộ (IP riêng, localhost, tên máy không có dấu chấm)?"""
    host = urlsplit(url).hostname or ""
    try:
        address = ipaddress.ip_address(host)
        return address.is_private or address.is_loopback or address.is_link_local
    except ValueError:
        return "." not in host or host.endswith((".local", ".lan", ".internal"))


def _read_timeout() -> float:
    """CHATBOT_TIMEOUT (giây); giá trị sai hoặc <= 0 thì dùng mặc định."""
    raw = env_text("CHATBOT_TIMEOUT")
    try:
        value = float(raw) if raw else DEFAULT_READ_TIMEOUT
    except ValueError:
        value = 0
    if not 0 < value < 24 * 3600:                          # loại cả nan/inf
        logger.warning("CHATBOT_TIMEOUT không hợp lệ; dùng mặc định %s giây", DEFAULT_READ_TIMEOUT)
        return DEFAULT_READ_TIMEOUT
    return value


# --------------------------------------------------------------------------- #
# Client
# --------------------------------------------------------------------------- #
class ChatbotClient:
    """
    Gọi REST API của Chatbot thay mặt người dùng đang đăng nhập.

    token_provider: hàm trả token hiện tại (thường là lambda: context.session.token). Đọc lại mỗi lần
    gọi để khi người dùng đăng nhập lại thì client dùng ngay token mới.
    """

    def __init__(self, base_url: str, token_provider: Callable[[], Optional[str]],
                 read_timeout: float = DEFAULT_READ_TIMEOUT, http: Optional[requests.Session] = None):
        url = normalize_url(base_url)
        if not url:
            raise ChatbotConfigError("Chưa cấu hình địa chỉ máy chủ Chatbot. Điền CHATBOT_API_URL trong tệp .env của "
                                     "app rồi mở lại app.")
        self.base_url = url
        self.token_provider = token_provider
        self.read_timeout = read_timeout
        if http is None:
            http = requests.Session()
            # Máy nội bộ: không đi qua proxy của Windows (proxy công ty thường không tới được IP nội bộ)
            http.trust_env = not is_internal_host(url)
        self.http = http
        self._active_lock = threading.Lock()
        self._active: Optional[requests.Response] = None    # phản hồi đang stream (để cancel())

    @classmethod
    def from_env(cls, token_provider: Callable[[], Optional[str]]) -> "ChatbotClient":
        return cls(chatbot_url() or "", token_provider, _read_timeout())

    # ------------------------------------------------------------------ nội bộ
    def _headers(self, stream: bool = False) -> Dict[str, str]:
        token = self.token_provider()
        if not token:
            raise ChatbotAuthError("Phiên đăng nhập hiện tại không có token. Hãy đăng xuất và đăng nhập lại.", 401)
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        if stream:                                          # không nén: nén làm chữ bị gom lại, hết hiện dần
            headers.update({"Accept": "text/event-stream, application/json", "Accept-Encoding": "identity"})
        return headers

    @staticmethod
    def _detail(response: requests.Response) -> str:
        """Nội dung lỗi server gửi về: {"detail": "..."} hoặc danh sách lỗi kiểm tra dữ liệu của FastAPI."""
        try:
            body = response.json()
        except ValueError:
            body = None
        detail = body.get("detail") if isinstance(body, dict) else None
        if isinstance(detail, list):                        # 422: [{"loc": [...], "msg": "..."}]
            detail = "; ".join(str(item.get("msg") if isinstance(item, dict) else item) for item in detail[:3])
        text = detail.strip() if isinstance(detail, str) else ""
        return _shorten(text) if text else f"HTTP {response.status_code}"

    def _raise_for(self, response: requests.Response) -> None:
        """Đổi mã HTTP lỗi thành ngoại lệ có thông báo tiếng Việt."""
        status = response.status_code
        if status < 300:
            return
        if status < 400:                                    # không tự đi theo: tránh gửi token sang nơi khác
            target = (getattr(response, "headers", None) or {}).get("Location", "địa chỉ khác")
            raise ChatbotConfigError(f"Máy chủ Chatbot chuyển hướng sang {_shorten(str(target))}. "
                                     "Hãy điền thẳng địa chỉ mới vào CHATBOT_API_URL.", status)
        detail = self._detail(response)
        if status == 401:
            if "api key" in detail.lower():                 # server chạy chế độ api_key, không nhận token của app
                raise ChatbotConfigError(WRONG_AUTH_MODE, status)
            raise ChatbotAuthError("Phiên đăng nhập đã hết hạn hoặc bị thu hồi. Hãy đăng xuất và đăng nhập lại.",
                                   status)
        if status == 403:
            raise ChatbotError(f"Bạn không có quyền thực hiện thao tác này trên Chatbot ({detail}).", status)
        if status == 404:
            raise ChatbotNotFound("Không tìm thấy cuộc trò chuyện (có thể đã bị xóa).", status)
        if status == 410:
            raise ChatbotClosed(detail, status)             # đã vô hiệu hóa: server giải thích lý do
        if status == 413:
            raise ChatbotError("Câu hỏi quá dài so với giới hạn của máy chủ. Hãy rút gọn rồi gửi lại.", status)
        if status == 429:
            raise ChatbotUnavailable("Chatbot đang nhận quá nhiều yêu cầu. Hãy đợi một lát rồi thử lại.", status)
        if status in (502, 503, 504):
            raise ChatbotUnavailable(f"Chatbot tạm thời không phục vụ được: {detail}", status)
        if status >= 500:
            raise ChatbotError(f"Chatbot gặp lỗi nội bộ ({detail}). {LOG_HINT}", status)
        raise ChatbotError(f"Chatbot báo lỗi: {detail}", status)

    def _send(self, method: str, url: str, **kwargs) -> requests.Response:
        """Gửi yêu cầu và đổi lỗi mạng thành ngoại lệ tiếng Việt (chưa xét mã HTTP)."""
        # GET không đổi dữ liệu nên được thử lại một lần: kết nối giữ sẵn (keep-alive) có thể đã bị server
        # đóng khi khởi động lại. POST/PATCH thì KHÔNG: có thể hỏi hai lần cùng một câu.
        attempts = 2 if method == "GET" else 1
        for attempt in range(1, attempts + 1):
            try:
                return self.http.request(method, url, allow_redirects=False, **kwargs)
            except requests.exceptions.SSLError as exc:
                raise ChatbotConfigError(f"Chứng chỉ HTTPS của {self.base_url} không hợp lệ. "
                                         "Kiểm tra chứng chỉ, hoặc dùng http:// nếu máy chủ không bật HTTPS.") from exc
            except requests.ConnectTimeout as exc:
                raise ChatbotUnavailable(self._unreachable()) from exc
            except requests.Timeout as exc:
                raise ChatbotUnavailable("Chatbot trả lời quá lâu (hết thời gian chờ). Hãy thử lại.") from exc
            except requests.ConnectionError as exc:
                if attempt < attempts:
                    continue
                # Không ghi chi tiết exc: có thể chứa URL nội bộ; chỉ ghi loại lỗi
                logger.warning("Không kết nối được Chatbot (%s)", type(exc).__name__)
                raise ChatbotUnavailable(self._unreachable()) from exc
            except (requests.RequestException, UnicodeError) as exc:       # URL/tên máy không hợp lệ...
                logger.warning("Không gửi được yêu cầu tới Chatbot (%s)", type(exc).__name__)
                raise ChatbotConfigError(f"Không gửi được yêu cầu tới {self.base_url}. "
                                         "Kiểm tra CHATBOT_API_URL trong tệp .env.") from exc
        raise ChatbotUnavailable(self._unreachable())        # không tới được đây; giữ cho rõ ràng

    def _unreachable(self) -> str:
        return (f"Không kết nối được máy chủ Chatbot tại {self.base_url}. "
                "Kiểm tra mạng, máy chủ Chatbot đã chạy và địa chỉ trong CHATBOT_API_URL.")

    def _request(self, method: str, path: str, *, stream: bool = False, **kwargs) -> requests.Response:
        timeout = (CONNECT_TIMEOUT, self.read_timeout if stream else min(SHORT_READ_TIMEOUT, self.read_timeout))
        response = self._send(method, f"{self.base_url}{API_PREFIX}{path}", headers=self._headers(stream),
                              timeout=timeout, stream=stream, **kwargs)
        if response.status_code >= 300:
            try:
                self._raise_for(response)
            finally:
                response.close()
        return response

    @staticmethod
    def _body(response: requests.Response) -> Dict[str, Any]:
        """JSON dạng {...}; khác đi nghĩa là không phải API Chatbot."""
        try:
            data = response.json()
        except (ValueError, requests.RequestException) as exc:
            raise ChatbotError("Chatbot trả dữ liệu không đúng định dạng.") from exc
        finally:
            response.close()
        if not isinstance(data, dict):
            raise ChatbotError("Chatbot trả dữ liệu không đúng định dạng.")
        return data

    def _json(self, method: str, path: str, **kwargs) -> Dict[str, Any]:
        return self._body(self._request(method, path, **kwargs))

    @staticmethod
    def _items(data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Danh sách cuộc trò chuyện hợp lệ (bỏ mục thiếu mã để giao diện không vỡ)."""
        items = data.get("items")
        return [item for item in items if isinstance(item, dict) and item.get("id")] if isinstance(items, list) else []

    # ------------------------------------------------------------------ kiểm tra máy chủ
    def health(self) -> Dict[str, Any]:
        """
        GET /health (không cần token): địa chỉ này có đúng là máy chủ Chatbot và đã sẵn sàng lưu hội thoại không.
        """
        response = self._send("GET", f"{self.base_url}{API_PREFIX}/health", headers={"Accept": "application/json"},
                              timeout=(CONNECT_TIMEOUT, HEALTH_READ_TIMEOUT))
        if response.status_code in (404, 405):
            response.close()
            raise ChatbotConfigError(self._not_chatbot(), response.status_code)
        if response.status_code >= 300:
            try:
                self._raise_for(response)
            finally:
                response.close()
        try:
            data = self._body(response)
        except ChatbotError as exc:
            raise ChatbotConfigError(self._not_chatbot()) from exc
        if "ok" not in data:
            raise ChatbotConfigError(self._not_chatbot())
        if data.get("chat_store") is False:
            raise ChatbotConfigError("Máy chủ Chatbot chưa bật lưu hội thoại. "
                                     "Đặt CHAT_STORE_ENABLED=true trong .env của Chatbot rồi khởi động lại API.")
        return data

    def _not_chatbot(self) -> str:
        return (f"Địa chỉ {self.base_url} có phản hồi nhưng không phải API Chatbot. "
                "Kiểm tra lại máy chủ và cổng trong CHATBOT_API_URL.")

    def connect(self) -> Dict[str, Any]:
        """
        Kiểm tra trọn đường kết nối: đúng máy chủ -> đúng chế độ xác thực -> token còn hiệu lực.
        Trả về kết quả /me. Mỗi bước sai cho một thông báo riêng, dễ biết phải sửa ở đâu.
        """
        self.health()
        info = self.me()
        if info.get("mode") == "api_key" or not isinstance(info.get("user"), dict):
            raise ChatbotConfigError(WRONG_AUTH_MODE)
        return info

    # ------------------------------------------------------------------ API
    def me(self) -> Dict[str, Any]:
        """Kiểm tra token: server trả {mode, admin_view, user: {user_id, email, name, privilege, owner}}."""
        return self._json("GET", "/me")

    def list_conversations(self, include_disabled: bool = False, limit: int = 100) -> List[Dict[str, Any]]:
        return self._items(self._json("GET", "/conversations",
                                      params={"include_disabled": str(include_disabled).lower(), "limit": limit}))

    def create_conversation(self, title: Optional[str] = None) -> Dict[str, Any]:
        conv = self._json("POST", "/conversations", json={"title": title, "channel": "desktop"})
        if not conv.get("id"):
            raise ChatbotError("Chatbot không trả về mã cuộc trò chuyện mới.")
        return conv

    def get_conversation(self, conversation_id: str, last_turns: Optional[int] = None) -> Dict[str, Any]:
        params = {"last_turns": last_turns} if last_turns else None
        return self._json("GET", f"/conversations/{conversation_id}", params=params)

    def rename(self, conversation_id: str, title: str) -> Dict[str, Any]:
        return self._json("PATCH", f"/conversations/{conversation_id}", json={"title": title})

    def disable(self, conversation_id: str, reason: str = "Người dùng lưu trữ") -> Dict[str, Any]:
        return self._json("POST", f"/conversations/{conversation_id}/disable", json={"reason": reason})

    # ----- chế độ admin xem toàn bộ (server chỉ cho khi CHAT_ADMIN_VIEW=true và tài khoản là Admin)
    def admin_list_conversations(self, include_disabled: bool = True, limit: int = 300,
                                 owner: Optional[str] = None) -> List[Dict[str, Any]]:
        params: Dict[str, Any] = {"include_disabled": str(include_disabled).lower(), "limit": limit}
        if owner:
            params["owner"] = owner
        return self._items(self._json("GET", "/admin/conversations", params=params))

    def admin_get_conversation(self, conversation_id: str, last_turns: Optional[int] = None) -> Dict[str, Any]:
        """Xem (chỉ đọc) cuộc trò chuyện của bất kỳ ai."""
        params = {"last_turns": last_turns} if last_turns else None
        return self._json("GET", f"/admin/conversations/{conversation_id}", params=params)

    # ------------------------------------------------------------------ hỏi (stream)
    def ask_stream(self, conversation_id: str, question: str,
                   on_event: Callable[[str, Dict[str, Any]], None],
                   should_stop: Callable[[], bool] = lambda: False) -> Optional[Dict[str, Any]]:
        """
        Hỏi tiếp trong cuộc trò chuyện, nhận câu trả lời dạng stream (Server-Sent Events).

        on_event(kind, data) được gọi (TỪ LUỒNG NỀN) cho mỗi sự kiện:
            status : {"text": "Đang tìm trong tài liệu..."}
            delta  : {"text": "mẩu chữ mới"}  -> nối vào câu trả lời
            reset  : {"text": "toàn bộ chữ"}  -> thay toàn bộ câu trả lời
            done   : kết quả cuối {"answer", "sources", "warnings", "turn", ...}
        should_stop(): trả True để ngừng đọc (người dùng bấm Dừng, trang đã đóng). Kèm cancel() để ngắt ngay.
        Trả về dict của sự kiện "done"; None nếu bị dừng theo should_stop().
        Luồng kết thúc mà KHÔNG có "done" (server tắt, mạng đứt) -> ChatbotInterrupted, để không nhầm câu
        trả lời dở với câu trả lời hoàn chỉnh.
        """
        response = self._request("POST", f"/conversations/{conversation_id}/messages", stream=True,
                                 json={"question": question, "stream": True})
        with self._active_lock:
            self._active = response
        try:
            if should_stop():
                return None
            content_type = str((getattr(response, "headers", None) or {}).get("Content-Type", "")).lower()
            if "application/json" in content_type:          # server không hỗ trợ stream: trả một lần
                final = self._body(response)
                on_event("done", final)
                return final
            for event, raw in _sse_events(response):
                if should_stop():
                    return None
                final = self._dispatch(event, raw, on_event)
                if final is not None:
                    return final
        except requests.Timeout as exc:
            if should_stop():
                return None
            raise ChatbotInterrupted(STREAM_TIMEOUT) from exc
        except (requests.RequestException, OSError, AttributeError, ValueError) as exc:
            # OSError/AttributeError/ValueError: socket bị đóng từ luồng khác khi người dùng bấm Dừng
            if should_stop():
                return None
            if "timed out" in str(exc).lower():             # requests báo hết giờ giữa luồng là ConnectionError
                raise ChatbotInterrupted(STREAM_TIMEOUT) from exc
            logger.warning("Mất kết nối khi đang nhận câu trả lời (%s)", type(exc).__name__)
            raise ChatbotInterrupted("Mất kết nối với Chatbot khi đang nhận câu trả lời.") from exc
        finally:
            with self._active_lock:
                if self._active is response:                # có thể đã hỏi câu mới (bấm Dừng rồi gửi ngay)
                    self._active = None
            response.close()
        if should_stop():
            return None
        logger.warning("Luồng trả lời kết thúc mà không có sự kiện 'done'")
        raise ChatbotInterrupted("Chatbot ngắt kết nối trước khi trả lời xong.")

    def cancel(self) -> None:
        """
        Ngắt câu trả lời đang nhận (gọi được từ luồng giao diện, không chờ). Đọc đang bị chặn (Chatbot còn
        đang nghĩ, chưa gửi gì) cũng kết thúc ngay. Không có gì đang chạy thì bỏ qua.
        """
        with self._active_lock:
            sock = _socket_of(self._active)
        if sock is None:
            return                                          # không có: luồng nền tự dừng ở sự kiện kế tiếp
        # Phải ĐÓNG hẳn socket. Trên Windows chỉ shutdown() (kể cả HTTPResponse.shutdown của urllib3) không đánh
        # thức lần đọc đang chờ; còn response.close() thì chính nó lại chờ lần đọc đó.
        try:
            sock.shutdown(socket.SHUT_RDWR)                 # báo cho server biết để ngừng sinh câu trả lời
        except OSError:                                     # server đã đóng trước
            pass
        try:
            handle = sock.detach()
            if handle >= 0:
                socket.close(handle)
        except OSError:
            pass

    @staticmethod
    def _dispatch(event: str, raw: str, on_event) -> Optional[Dict[str, Any]]:
        """Chuyển một sự kiện cho giao diện. Trả dict nếu là "done"; sự kiện "error" -> ngoại lệ."""
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            logger.warning("Bỏ qua sự kiện stream sai định dạng (%s)", event)
            return None
        if event == "error":
            status = data.get("status") if isinstance(data.get("status"), int) else 500
            detail = _shorten(str(data.get("detail") or "không rõ"))
            if status in (502, 503, 504):
                raise ChatbotUnavailable(f"Chatbot tạm thời không phục vụ được: {detail}", status)
            raise ChatbotError(f"Chatbot gặp lỗi khi trả lời: {detail}. {LOG_HINT}", status)
        on_event(event, data)
        return data if event == "done" else None


WRONG_AUTH_MODE = ("Máy chủ Chatbot chưa bật đăng nhập bằng tài khoản của app. "
                   "Đặt API_AUTH_MODE=app_session trong .env của Chatbot rồi khởi động lại API.")

STREAM_TIMEOUT = "Chatbot ngừng gửi dữ liệu quá lâu (hết thời gian chờ)."


def _socket_of(response: Optional[requests.Response]) -> Optional[socket.socket]:
    """Socket của phản hồi đang stream; None nếu đã đọc xong (hoặc thư viện đổi cấu trúc bên trong)."""
    found: Any = response
    for name in ("raw", "_fp", "fp", "raw", "_sock"):       # requests -> urllib3 -> http.client -> SocketIO
        found = getattr(found, name, None)
    return found if isinstance(found, socket.socket) else None


def _shorten(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_DETAIL else text[:MAX_DETAIL - 1] + "…"


def _sse_events(response) -> Iterator[Tuple[str, str]]:
    """
    Tách luồng Server-Sent Events thành (loại, dữ liệu).
    Đọc theo BYTE rồi mới giải mã từng dòng: nếu để requests giải mã trước, nó cắt dòng cả ở các ký tự
    Unicode như U+2028, U+0085 nằm TRONG câu trả lời -> JSON bị xé đôi và mất chữ.
    """
    # Phản hồi "chunked" (uvicorn): mỗi mẩu về tới đâu đọc tới đó. Không chunked (qua một số proxy): đọc 512 byte
    # sẽ CHỜ cho đủ 512 rồi mới trả, câu trả lời không hiện dần được -> phải đọc từng byte.
    encoding = str((getattr(response, "headers", None) or {}).get("Transfer-Encoding", "")).lower()
    event, data_lines = "message", []
    for raw in response.iter_lines(chunk_size=512 if "chunked" in encoding else 1):
        line = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else (raw or "")
        if not line:                                        # dòng trống = hết một sự kiện
            if data_lines:
                yield event, "\n".join(data_lines)
            event, data_lines = "message", []
        elif line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
        # dòng bắt đầu bằng ":" là giữ kết nối (keep-alive) -> bỏ qua
    if data_lines:
        yield event, "\n".join(data_lines)


def main() -> int:
    """Thử địa chỉ Chatbot đang cấu hình (không cần đăng nhập): python -m services.chatbot_client"""
    try:
        client = ChatbotClient.from_env(lambda: None)
        print(f"Địa chỉ : {client.base_url}")
        info = client.health()
    except ChatbotError as exc:
        print(f"[LỖI] {exc}")
        return 1
    print(f"[ OK ] Máy chủ Chatbot trả lời (tài liệu: {info.get('collection', '?')}, "
          f"lưu hội thoại: {'có' if info.get('chat_store') else 'không rõ'}).")
    print("Bước tiếp theo: mở app, đăng nhập và vào trang Trò chuyện để kiểm tra đăng nhập.")
    return 0


if __name__ == "__main__":
    import sys
    for _stream in (sys.stdout, sys.stderr):                # cửa sổ lệnh Windows: in được tiếng Việt
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
