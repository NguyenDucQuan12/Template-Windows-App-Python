"""
Các thông báo do CHÍNH PHẦN MỀM tạo ra và hiện ở chuông (ngoài thông báo mà các trang tự báo và thông báo lấy
từ Notification Server).

Danh sách cố ý ngắn. Mỗi thông báo phải cho người nhận biết một việc họ cần biết hoặc cần làm, và có mã cố
định để một sự việc không bị báo lặp:

    Thông báo                              Ai nhận                               Báo lặp tối đa
    -------------------------------------  ------------------------------------  -------------------------------
    Đã cập nhật lên phiên bản mới          người đăng nhập trên máy vừa cập nhật  1 lần / tài khoản / máy / bản
    Có bản cập nhật đang chờ cài           người đang đăng nhập                   1 lần / bản (không lưu vào CSDL)
    Tài khoản mới chờ kích hoạt            mọi quản trị viên                      1 lần / tài khoản đăng ký
    Đăng nhập trên thiết bị mới            chủ tài khoản                          1 lần / thiết bị
    Tác vụ tự động lỗi hoặc lỡ giờ chạy    người quản lý lịch đang đăng nhập      1 lần / tác vụ / ngày

Các hàm `*_notice()` chỉ DỰNG nội dung (trả về Notice hoặc None), không đụng tới giao diện, kho thông báo hay
CSDL, nên kiểm thử được mà không phải mở phần mềm. Nơi gọi:
- main.py: sau khi đăng nhập, khi có bản cập nhật đã tải, khi bộ lập lịch báo lỗi -> Notice.add_to(kho).
- gui/login_gui.py, services/auth_adapter.py: có người vừa đăng ký -> notify_new_account().
- gui/home_window.py: kích hoạt tài khoản xong -> resolve_new_account().

Thêm một thông báo của riêng ứng dụng: viết thêm một hàm `ten_viec_notice()` ở đây rồi gọi ở nơi sự việc xảy
ra. Trước khi thêm, tự hỏi: người nhận có làm gì khác đi sau khi đọc nó không? Nếu không thì đừng thêm.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Optional

from packaging.version import InvalidVersion, Version

from utils.constants import HOME_NAV, PERMISSION, SCHEDULE_NAV, UPDATE_NOTICE_DAYS
from utils.device_info import LOCAL_MACHINE_ADDRESS, parse_device_info
from utils.secure_session_store import atomic_write

logger = logging.getLogger(__name__)

_MAX_ID = 128               # Độ dài cột SourceId của dbo.UserNotifications
_MAX_NOTES = 1000           # Ghi chú phát hành dài hơn thế này thì cắt bớt khi hiển thị


@dataclass(frozen=True)
class Notice:
    """Nội dung một thông báo sắp gửi. notification_id cố định = một sự việc chỉ sinh một thông báo."""
    title: str
    body: str = ""
    severity: str = "info"
    kind: str = ""
    notification_id: Optional[str] = None
    persist: bool = True            # False = chỉ hiện trong lần chạy này, không ghi vào CSDL

    def add_to(self, center: Any) -> Any:
        """Ghi vào kho thông báo của người đang đăng nhập (NotificationCenter). Gọi được từ mọi luồng."""
        return center.add(self.title, self.body, severity=self.severity, kind=self.kind,
                          notification_id=self.notification_id, persist=self.persist)

    def send(self, database: Any, **recipients: Any) -> Any:
        """
        Gửi cho tài khoản khác qua CSDL: recipients là email=..., permission=... hoặc everyone=True
        (xem MyDatabase.send_notification).
        """
        return database.send_notification(self.title, self.body, severity=self.severity, kind=self.kind,
                                          source_id=self.notification_id, **recipients)


def _identifier(*parts: Any) -> str:
    """Ghép mã thông báo, cắt cho vừa cột SourceId."""
    return ".".join(str(part) for part in parts)[:_MAX_ID]


# ---------------------------------------------------------------------------
# Cập nhật phần mềm
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AppliedUpdate:
    """Máy này vừa được cập nhật từ `previous` lên `version`."""
    version: str
    previous: str
    notes: str = ""
    updated_at: Optional[datetime] = None


def _parse_version(text: Any) -> Optional[Version]:
    try:
        return Version(str(text))
    except InvalidVersion:
        return None


def _account_mark(email: str) -> str:
    """Dấu nhận biết một tài khoản trong tệp nhật ký (không ghi nguyên email ra đĩa)."""
    return hashlib.sha256(str(email or "").strip().lower().encode("utf-8")).hexdigest()[:16]


class UpdateJournal:
    """
    Nhớ phiên bản phần mềm đã chạy trên máy này, để biết phần mềm VỪA ĐƯỢC CẬP NHẬT và báo cho người dùng.

    Updater thay tệp xong là xóa gói chờ cài, không để lại dấu vết nào cho phần mềm đọc. Vì vậy mỗi lần khởi
    động phần mềm tự so phiên bản đang chạy với phiên bản ở lần chạy trước, ghi trong một tệp JSON nhỏ thuộc
    thư mục dữ liệu của người dùng Windows:

        {"version": "1.0.5", "previous": "1.0.4", "updated_at": "2026-12-26T08:00:00",
         "notes": "Sửa lỗi ...", "told": ["<dấu của tài khoản đã được báo>"],
         "pending_notes": {"1.0.6": "ghi chú của bản đang chờ cài"}}

    Tệp hỏng hoặc không ghi được thì coi như chưa có nhật ký: không báo gì, phần mềm vẫn chạy.
    """

    def __init__(self, path: Any, current_version: str, *, now: Callable[[], datetime] = datetime.now) -> None:
        self._path = Path(path)
        self._version = str(current_version or "").strip()
        self._now = now
        self._state: Dict[str, Any] = self._read()
        self._advance()

    def _read(self) -> Dict[str, Any]:
        try:
            with open(self._path, encoding="utf-8-sig") as stream:
                state = json.load(stream)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            logger.warning("Không đọc được nhật ký phiên bản %s; coi như chưa có", self._path.name)
            return {}
        return state if isinstance(state, dict) else {}

    def _write(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(self._path, json.dumps(self._state, ensure_ascii=False, indent=2).encode("utf-8"))
        except Exception:  # pylint: disable=broad-except
            # Nhật ký chỉ phục vụ một thông báo: không ghi được thì bỏ qua, không làm hỏng việc khởi động
            logger.warning("Không ghi được nhật ký phiên bản %s", self._path.name, exc_info=True)

    def _advance(self) -> None:
        """So phiên bản đang chạy với lần chạy trước; khác thì ghi lại (và nhớ là vừa cập nhật nếu bản mới hơn)."""
        if not self._version:
            return                  # Không biết phiên bản đang chạy (thiếu tệp cấu hình cập nhật)
        last = str(self._state.get("version") or "")
        if last == self._version:
            return
        current, before = _parse_version(self._version), _parse_version(last)
        pending = self._state.get("pending_notes")
        state: Dict[str, Any] = {"version": self._version}
        if current is not None and before is not None and current > before:
            notes = pending.get(self._version, "") if isinstance(pending, dict) else ""
            state.update(previous=last, updated_at=self._now().isoformat(timespec="seconds"),
                         notes=str(notes or ""), told=[])
        # Lần chạy đầu tiên trên máy, hoặc quay về bản cũ hơn: chỉ ghi phiên bản, không có gì để báo
        self._state = state
        self._write()

    def remember_notes(self, version: str, notes: str) -> None:
        """
        Ghi lại ghi chú phát hành của bản ĐANG CHỜ CÀI (đọc từ gói đã tải), để sau khi cài xong còn có nội
        dung mà báo cho người dùng. Chỉ giữ ghi chú của một bản mới nhất.
        """
        version, notes = str(version or "").strip(), str(notes or "").strip()[:_MAX_NOTES]
        if not version or self._state.get("pending_notes") == {version: notes}:
            return
        self._state["pending_notes"] = {version: notes}
        self._write()

    def applied_update(self, email: str, *, within_days: float = UPDATE_NOTICE_DAYS) -> Optional[AppliedUpdate]:
        """
        Bản cập nhật mà tài khoản `email` CHƯA được báo, hoặc None: máy không vừa cập nhật, đã cập nhật quá
        `within_days` ngày, hoặc tài khoản này đã được báo rồi.
        """
        previous = self._state.get("previous")
        if not previous or not email:
            return None
        try:
            updated_at = datetime.fromisoformat(str(self._state.get("updated_at")))
        except ValueError:
            return None
        if self._now() - updated_at > timedelta(days=within_days):
            return None
        told = self._state.get("told")
        if isinstance(told, list) and _account_mark(email) in told:
            return None
        return AppliedUpdate(version=self._version, previous=str(previous),
                             notes=str(self._state.get("notes") or ""), updated_at=updated_at)

    def mark_told(self, email: str) -> None:
        """Ghi nhớ: tài khoản này đã được báo về bản cập nhật hiện tại."""
        if not self._state.get("previous") or not email:
            return
        told = self._state.get("told")
        told = list(told) if isinstance(told, list) else []
        mark = _account_mark(email)
        if mark not in told:
            told.append(mark)
            self._state["told"] = told
            self._write()


def updated_notice(update: AppliedUpdate, machine: str = "") -> Notice:
    """Phần mềm trên máy này vừa được cập nhật: cho người dùng biết đang dùng bản nào và bản đó có gì mới."""
    where = f"Máy {machine}" if machine else "Phần mềm trên máy này"
    body = f"{where} đã được cập nhật từ phiên bản {update.previous} lên {update.version}."
    if update.notes:
        body += f"\n\nNội dung thay đổi:\n{update.notes}"
    return Notice(f"Phần mềm đã cập nhật lên phiên bản {update.version}", body, "success", "update",
                  _identifier("app.updated", update.version, machine or "local"))


def pending_update_notice(version: str) -> Notice:
    """
    Bản mới đã tải từ lâu mà chưa được cài vì phần mềm chưa thoát (nằm dưới khay hệ thống nhiều ngày). Chỉ
    có nghĩa với lần chạy này của máy này nên không lưu vào CSDL.
    """
    return Notice(
        "Có bản cập nhật đang chờ cài",
        f"Phiên bản {version} đã tải xong nhưng chưa được cài vì phần mềm chưa thoát. Hãy lưu công việc, thoát "
        "hẳn phần mềm (bấm chuột phải vào biểu tượng ở khay hệ thống, chọn \"Đóng chương trình\") rồi mở lại "
        "để dùng bản mới.",
        "info", "update", _identifier("app.update.pending", version), persist=False)


# ---------------------------------------------------------------------------
# Tài khoản
# ---------------------------------------------------------------------------

def pending_account_id(user_id: Any) -> str:
    """Mã của thông báo "tài khoản mới chờ kích hoạt" ứng với một tài khoản."""
    return _identifier("account.pending", user_id)


def new_account_notice(user_name: str, email: str, user_id: Any = None) -> Notice:
    """Có người vừa tự đăng ký: tài khoản chưa dùng được cho tới khi một quản trị viên kích hoạt."""
    name, address = str(user_name or "").strip(), str(email or "").strip()
    who = f"{name} ({address})" if name and address else (name or address or "Một người dùng")
    return Notice(
        "Tài khoản mới chờ kích hoạt",
        f"{who} vừa đăng ký tài khoản và chưa đăng nhập được. Mở trang \"{HOME_NAV}\", chọn tài khoản này "
        "rồi bấm \"Kích hoạt tài khoản\".",
        "info", "account", pending_account_id(user_id or address.lower() or name))


def notify_new_account(database: Any, user_name: str, email: str, user_id: Any = None) -> bool:
    """
    Báo cho mọi quản trị viên rằng có tài khoản mới chờ kích hoạt. Gọi ngay sau khi đăng ký thành công (ở luồng
    nền). Không bao giờ ném lỗi: việc đăng ký đã xong, báo không được thì chỉ ghi log.
    """
    if not callable(getattr(database, "send_notification", None)):
        return False
    try:
        result = new_account_notice(user_name, email, user_id).send(database, permission=PERMISSION["ADMIN"])
        return bool(isinstance(result, dict) and result.get("success"))
    except Exception:  # pylint: disable=broad-except
        logger.warning("Không báo được cho quản trị viên về tài khoản mới chờ kích hoạt", exc_info=True)
        return False


def resolve_new_account(database: Any, user_id: Any) -> bool:
    """
    Tài khoản đã được kích hoạt: đánh dấu đã đọc thông báo "chờ kích hoạt" của tài khoản đó cho MỌI quản trị
    viên, để người khác không phải mở ra xem một việc đã xong. Không bao giờ ném lỗi.
    """
    if not user_id or not callable(getattr(database, "resolve_notifications", None)):
        return False
    try:
        result = database.resolve_notifications(pending_account_id(user_id))
        return bool(isinstance(result, dict) and result.get("success"))
    except Exception:  # pylint: disable=broad-except
        logger.warning("Không đánh dấu được thông báo tài khoản chờ kích hoạt là đã xử lý", exc_info=True)
        return False


# ---------------------------------------------------------------------------
# Bảo mật: đăng nhập trên thiết bị mới
# ---------------------------------------------------------------------------

def new_device_notice(rows: Iterable[Dict[str, Any]]) -> Optional[Notice]:
    """
    Tài khoản vừa đăng nhập trên một máy chưa từng dùng trong lịch sử đăng nhập còn giữ: báo cho chủ tài
    khoản, vì nếu không phải họ thì mật khẩu đã lộ.
    - rows: kết quả của MyDatabase.list_own_login_devices() (cột DeviceInfo, CreatedAt, IsCurrent).

    Trả None khi không có gì để báo: máy này đã từng dùng; đây là lần đăng nhập đầu tiên của tài khoản; hoặc
    lịch sử chỉ gồm phiên kiểu cũ không ghi tên máy (không đủ căn cứ để nói là "mới").
    """
    rows = list(rows or [])
    current = next((row for row in rows if row.get("IsCurrent")), None)
    if current is None:
        return None
    device = parse_device_info(current.get("DeviceInfo"))
    if not device.machine:
        return None
    known = {parse_device_info(row.get("DeviceInfo")).machine.casefold()
             for row in rows if not row.get("IsCurrent")}
    known.discard("")
    if not known or device.machine.casefold() in known:
        return None

    details = []
    if device.windows_user:
        details.append(f"người dùng Windows {device.windows_user}")
    if device.address == LOCAL_MACHINE_ADDRESS:
        details.append("chạy ngay trên máy chủ CSDL")
    elif device.address:
        details.append(f"địa chỉ {device.address}")
    moment = current.get("CreatedAt")
    when = ""
    if isinstance(moment, datetime):
        try:
            moment = moment.astimezone() if moment.tzinfo is not None else moment
        except (OSError, OverflowError, ValueError):
            pass
        when = f" lúc {moment:%H:%M ngày %d/%m/%Y}"
    body = (f"Tài khoản của bạn vừa đăng nhập trên máy {device.machine}"
            + (f" ({', '.join(details)})" if details else "") + f"{when}.\n\n"
            "Nếu không phải bạn: đổi mật khẩu ngay (\"Quên mật khẩu?\" ở màn hình đăng nhập) và báo quản trị "
            "viên để đăng xuất thiết bị đó.")
    return Notice("Đăng nhập trên thiết bị mới", body, "warning", "security",
                  _identifier("auth.new_device", device.machine))


# ---------------------------------------------------------------------------
# Tác vụ tự động
# ---------------------------------------------------------------------------

def scheduler_notice(event: Any, today: Optional[date] = None) -> Optional[Notice]:
    """
    Bộ lập lịch báo một công việc lỗi hoặc bị lỡ giờ chạy. Chạy thành công thì không báo (trả None).
    Mã thông báo gồm tên công việc và NGÀY: một tác vụ chạy mỗi giờ mà lỗi suốt cũng chỉ sinh một thông báo
    mỗi ngày (các lần sau cập nhật nội dung của chính thông báo đó).
    """
    day = (today or date.today()).strftime("%Y%m%d")
    kind = getattr(event, "kind", "")
    name, job_id = getattr(event, "name", ""), getattr(event, "job_id", "")
    if kind == "error":
        return Notice(f"Tác vụ tự động lỗi: {name}", str(getattr(event, "error", "") or "")[:300],
                      "error", "scheduler", _identifier("scheduler.error", day, job_id))
    if kind == "missed":
        return Notice(f"Tác vụ tự động bị lỡ giờ chạy: {name}",
                      f"Phần mềm không chạy vào giờ đã hẹn. Xem trang {SCHEDULE_NAV}.",
                      "warning", "scheduler", _identifier("scheduler.missed", day, job_id))
    return None
