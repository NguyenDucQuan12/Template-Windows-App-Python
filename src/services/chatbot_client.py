"""
Client gọi REST API của Chatbot (dự án AI_chatbot, endpoint /api/v1).

XÁC THỰC
    Mọi lệnh gọi gửi kèm header "Authorization: Bearer <token>", trong đó token là
    token phiên đăng nhập của CHÍNH app này (AuthSession.token). Server Chatbot băm
    token bằng SHA-256 rồi tra trong bảng dbo.AuthSessions của CSDL app để biết người
    dùng là ai -> mỗi người chỉ thấy cuộc trò chuyện của mình. App KHÔNG gửi user_id:
    server bỏ qua user_id do client gửi.

CẤU HÌNH (.env của app)
    CHATBOT_API_URL=http://172.16.34.250:8090     (không có /api/v1 ở cuối)
    CHATBOT_TIMEOUT=300                            (giây chờ tối đa một câu trả lời)

LỖI
    ChatbotAuthError   : 401 – token sai/hết hạn/đã đăng xuất -> người dùng cần đăng nhập lại
    ChatbotUnavailable : không kết nối được / server báo 503
    ChatbotError       : các lỗi khác (404 không có cuộc trò chuyện, 410 đã vô hiệu hóa...)
    Thông báo lỗi bằng tiếng Việt, hiển thị thẳng cho người dùng được. KHÔNG ghi token vào log.

Mọi hàm ở đây GỌI MẠNG -> chỉ gọi trong luồng nền (BasePage.run_async).
"""
from __future__ import annotations

import json
import logging
from typing import Any, Callable, Dict, List, Optional

import requests

from core.env import env_text

logger = logging.getLogger(__name__)

API_PREFIX = "/api/v1"
CONNECT_TIMEOUT = 5          # giây chờ kết nối tới server
DEFAULT_READ_TIMEOUT = 300   # giây chờ dữ liệu (một câu trả lời của LLM có thể khá lâu)
LOG_HINT = "Chi tiết lỗi xem trong logs\\api.log trên máy chạy Chatbot."


class ChatbotError(RuntimeError):
    """Lỗi khi gọi Chatbot; `status` là mã HTTP (0 = không kết nối được)."""

    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


class ChatbotAuthError(ChatbotError):
    """Token không hợp lệ / hết hạn: người dùng cần đăng nhập lại."""


class ChatbotUnavailable(ChatbotError):
    """Server Chatbot không trả lời hoặc tạm thời không xác thực được."""


def chatbot_url() -> Optional[str]:
    """Địa chỉ Chatbot trong .env (None nếu chưa cấu hình)."""
    url = env_text("CHATBOT_API_URL")
    return url.rstrip("/") if url else None


class ChatbotClient:
    """
    Gọi REST API của Chatbot thay mặt người dùng đang đăng nhập.

    token_provider: hàm trả token hiện tại (thường là lambda: context.session.token). Đọc lại mỗi lần
    gọi để khi người dùng đăng nhập lại thì client dùng ngay token mới.
    """

    def __init__(self, base_url: str, token_provider: Callable[[], Optional[str]],
                 read_timeout: float = DEFAULT_READ_TIMEOUT, http: Optional[requests.Session] = None):
        if not base_url:
            raise ChatbotError("Chưa cấu hình CHATBOT_API_URL trong tệp .env của app.")
        self.base_url = base_url.rstrip("/")
        self.token_provider = token_provider
        self.timeout = (CONNECT_TIMEOUT, read_timeout)
        self.http = http or requests.Session()

    @classmethod
    def from_env(cls, token_provider: Callable[[], Optional[str]]) -> "ChatbotClient":
        try:
            read_timeout = float(env_text("CHATBOT_TIMEOUT", str(DEFAULT_READ_TIMEOUT)))
        except ValueError:
            read_timeout = DEFAULT_READ_TIMEOUT
        return cls(chatbot_url() or "", token_provider, read_timeout)

    # ------------------------------------------------------------------ nội bộ
    def _headers(self) -> Dict[str, str]:
        token = self.token_provider()
        if not token:
            raise ChatbotAuthError("Phiên đăng nhập hiện tại không có token. Hãy đăng xuất và đăng nhập lại.", 401)
        return {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    @staticmethod
    def _detail(response: requests.Response) -> str:
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        return detail if isinstance(detail, str) and detail else f"HTTP {response.status_code}"

    def _raise_for(self, response: requests.Response) -> None:
        """Đổi mã HTTP lỗi thành ngoại lệ có thông báo tiếng Việt."""
        status = response.status_code
        if status < 400:
            return
        detail = self._detail(response)
        if status == 401:
            raise ChatbotAuthError("Phiên đăng nhập đã hết hạn hoặc bị thu hồi. Hãy đăng xuất và đăng nhập lại.",
                                   status)
        if status == 404:
            raise ChatbotError("Không tìm thấy cuộc trò chuyện (có thể đã bị xóa).", status)
        if status == 410:
            raise ChatbotError(detail, status)          # đã vô hiệu hóa: server giải thích lý do
        if status == 503:
            raise ChatbotUnavailable(f"Chatbot tạm thời không phục vụ được: {detail}", status)
        if status >= 500:
            raise ChatbotError(f"Chatbot gặp lỗi nội bộ ({detail}). {LOG_HINT}", status)
        raise ChatbotError(f"Chatbot báo lỗi: {detail}", status)

    def _request(self, method: str, path: str, *, stream: bool = False, **kwargs) -> requests.Response:
        url = f"{self.base_url}{API_PREFIX}{path}"
        try:
            response = self.http.request(method, url, headers=self._headers(), timeout=self.timeout,
                                         stream=stream, **kwargs)
        except requests.Timeout as exc:
            raise ChatbotUnavailable("Chatbot trả lời quá lâu (hết thời gian chờ).") from exc
        except requests.RequestException as exc:
            # Không ghi chi tiết exc: có thể chứa URL nội bộ; chỉ ghi loại lỗi
            logger.warning("Không kết nối được Chatbot (%s)", type(exc).__name__)
            raise ChatbotUnavailable(f"Không kết nối được Chatbot tại {self.base_url}. "
                                     "Kiểm tra máy chủ Chatbot đã chạy và mạng.") from exc
        if response.status_code >= 400:
            try:
                self._raise_for(response)
            finally:
                response.close()
        return response

    def _json(self, method: str, path: str, **kwargs) -> Any:
        response = self._request(method, path, **kwargs)
        try:
            return response.json()
        except ValueError as exc:
            raise ChatbotError("Chatbot trả dữ liệu không đúng định dạng.") from exc
        finally:
            response.close()

    # ------------------------------------------------------------------ API
    def me(self) -> Dict[str, Any]:
        """Kiểm tra token: server trả {mode, user: {user_id, email, name, privilege, owner}}."""
        return self._json("GET", "/me")

    def list_conversations(self, include_disabled: bool = False, limit: int = 100) -> List[Dict[str, Any]]:
        data = self._json("GET", "/conversations",
                          params={"include_disabled": str(include_disabled).lower(), "limit": limit})
        return list(data.get("items") or [])

    def create_conversation(self, title: Optional[str] = None) -> Dict[str, Any]:
        return self._json("POST", "/conversations", json={"title": title, "channel": "desktop"})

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
        return list(self._json("GET", "/admin/conversations", params=params).get("items") or [])

    def admin_get_conversation(self, conversation_id: str) -> Dict[str, Any]:
        """Xem (chỉ đọc) cuộc trò chuyện của bất kỳ ai."""
        return self._json("GET", f"/admin/conversations/{conversation_id}")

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
        should_stop(): trả True để ngừng đọc (ví dụ trang đã đóng).
        Trả về dict của sự kiện "done" (None nếu bị dừng giữa chừng).
        """
        response = self._request("POST", f"/conversations/{conversation_id}/messages", stream=True,
                                 json={"question": question, "stream": True})
        final = None
        try:
            response.encoding = "utf-8"
            event, data_lines = "message", []
            for line in response.iter_lines(decode_unicode=True):
                if should_stop():
                    return None
                if line is None:
                    continue
                if line == "":                                  # dòng trống = hết một sự kiện
                    if data_lines:
                        final = self._dispatch(event, "\n".join(data_lines), on_event) or final
                    event, data_lines = "message", []
                elif line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:"):
                    data_lines.append(line[5:].lstrip())
            if data_lines:
                final = self._dispatch(event, "\n".join(data_lines), on_event) or final
        except requests.RequestException as exc:
            raise ChatbotUnavailable("Mất kết nối với Chatbot khi đang nhận câu trả lời.") from exc
        finally:
            response.close()
        return final

    @staticmethod
    def _dispatch(event: str, raw: str, on_event) -> Optional[Dict[str, Any]]:
        try:
            data = json.loads(raw)
        except ValueError:
            logger.warning("Bỏ qua sự kiện stream sai định dạng (%s)", event)
            return None
        if event == "error":
            raise ChatbotError(f"Chatbot báo lỗi khi trả lời: {data.get('detail', 'không rõ')}. {LOG_HINT}",
                               int(data.get("status") or 500))
        on_event(event, data)
        return data if event == "done" else None
