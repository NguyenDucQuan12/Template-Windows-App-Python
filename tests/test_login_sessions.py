"""
Kiểm thử phần "phiên đăng nhập" KHÔNG cần giao diện và KHÔNG cần SQL Server:

- utils/device_info.py      : mô tả thiết bị ghi vào cột DeviceInfo, và việc tách lại chuỗi đó;
- services/database_service : check_session, touch_session, list_login_sessions, nối địa chỉ IP lúc tạo phiên;
- services/session_watcher  : phát hiện phiên hết hiệu lực, ghi nhịp hoạt động, thưa dần khi mất kết nối;
- gui/home_sessions         : các hàm thuần (dựng dòng của bảng, chữ ở cột trạng thái).

Chạy:  python -m unittest tests.test_login_sessions -v
"""
import os
import sys
import threading
import time
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position,protected-access
from gui import home_sessions
from services import database_service, session_watcher
from services.database_service import MyDatabase
from services.session_watcher import SessionWatcher, session_end_message
from utils import device_info
from utils.device_info import describe_device, parse_device_info

NOW = datetime(2026, 12, 26, 3, 0, 0, tzinfo=timezone.utc)


def ok(records=None, columns=None, **extra):
    """Kết quả thành công theo đúng dạng dict chuẩn của MyDatabase."""
    records = list(records or [])
    columns = list(columns or (records[0].keys() if records else []))
    data = [tuple(record[column] for column in columns) for record in records]
    result = {"success": True, "code": "OK", "message": "Thành công.", "data": data, "columns": columns,
              "records": records, "result_sets": [{"columns": columns, "data": data, "records": records}]}
    result.update(extra)
    return result


def failed(code="DATABASE_ERROR", message="Không thể xử lý cơ sở dữ liệu."):
    return {"success": False, "code": code, "message": message, "data": [], "columns": [], "records": [],
            "result_sets": []}


def make_database(*responses):
    """
    MyDatabase không mở kết nối (không gọi __init__); _execute_query được thay bằng hàm ghi lại câu lệnh
    và trả lần lượt các kết quả trong `responses` (hết thì trả kết quả thành công rỗng).
    """
    database = MyDatabase.__new__(MyDatabase)
    pending = list(responses)
    calls = []

    def execute(query, params=None, *, transactional=True):
        calls.append((query, tuple(params or ()), transactional))
        return pending.pop(0) if pending else ok()

    database._execute_query = execute
    return database, calls


# ----------------------------------------------------------------------------------------------------------
# utils/device_info.py
# ----------------------------------------------------------------------------------------------------------
class DeviceInfoTests(unittest.TestCase):
    def describe(self, machine="KETOAN-01", user="binh.tt", domain="CONGTY", provider="local", kind="Remember"):
        environment = {"COMPUTERNAME": machine, "USERDOMAIN": domain}
        with mock.patch.dict(device_info.os.environ, environment), \
                mock.patch.object(device_info.getpass, "getuser", return_value=user), \
                mock.patch.object(device_info.platform, "system", return_value="Windows"), \
                mock.patch.object(device_info.platform, "release", return_value="11"):
            return describe_device(provider, kind)

    def test_description_has_machine_user_system_and_app(self):
        text = self.describe()
        parts = text.split(" | ")
        self.assertEqual(parts[:3], ["KETOAN-01", "CONGTY\\binh.tt", "Windows 11"])
        self.assertTrue(parts[3].endswith("(local, Remember)"), parts[3])
        self.assertEqual(len(parts), 4, "địa chỉ IP do máy chủ CSDL nối thêm, không do máy người dùng khai")

    def test_domain_is_left_out_when_it_is_just_the_machine_name(self):
        """Máy không vào miền: USERDOMAIN trùng tên máy, ghi thêm chỉ làm rối."""
        self.assertEqual(self.describe(domain="ketoan-01").split(" | ")[1], "binh.tt")

    def test_separator_and_control_characters_cannot_break_the_format(self):
        text = self.describe(machine="MAY | LA\n\tTEN", user="a|b")
        parts = text.split(" | ")
        self.assertEqual(len(parts), 4)
        self.assertEqual(parts[0], "MAY LA TEN")
        self.assertEqual(parts[1], "CONGTY\\a b")

    def test_description_always_leaves_room_for_the_address(self):
        """Cột DeviceInfo dài 256: mô tả dài nhất + " | " + địa chỉ dài nhất (48) vẫn phải vừa."""
        text = self.describe(machine="M" * 300, user="U" * 300, domain="D" * 300)
        self.assertLessEqual(len(text) + len(" | ") + 48, 256)

    def test_unknown_windows_user_does_not_fail(self):
        with mock.patch.object(device_info.getpass, "getuser", side_effect=OSError("không xác định được")):
            parts = describe_device("google", "Session").split(" | ")
        self.assertEqual(len(parts), 4)
        self.assertEqual(parts[1], "")

    def test_parse_reads_back_every_part(self):
        info = parse_device_info(self.describe() + " | 10.0.0.31")
        self.assertEqual((info.machine, info.windows_user, info.system, info.address),
                         ("KETOAN-01", "CONGTY\\binh.tt", "Windows 11", "10.0.0.31"))
        self.assertEqual(info.address_text, "10.0.0.31")

    def test_parse_without_address(self):
        info = parse_device_info(self.describe())
        self.assertEqual(info.machine, "KETOAN-01")
        self.assertEqual(info.address, "")

    def test_old_format_is_kept_as_the_app_part(self):
        """Phiên do bản phần mềm cũ tạo chỉ ghi "Quan Desktop (local, Remember)"."""
        info = parse_device_info("Quan Desktop (local, Remember)")
        self.assertEqual((info.machine, info.windows_user, info.address), ("", "", ""))
        self.assertEqual(info.app, "Quan Desktop (local, Remember)")

    def test_empty_value(self):
        self.assertEqual(parse_device_info(None), device_info.DeviceInfo())
        self.assertEqual(parse_device_info("   "), device_info.DeviceInfo())

    def test_software_running_on_the_database_server_has_no_address(self):
        info = parse_device_info("MAYCHU | sa | Windows 11 | App (local, Session) | <local machine>")
        self.assertEqual(info.address_text, "Máy chủ CSDL")


# ----------------------------------------------------------------------------------------------------------
# services/database_service.py
# ----------------------------------------------------------------------------------------------------------
class CheckSessionTests(unittest.TestCase):
    def test_state_comes_from_the_database_row(self):
        for state in ("ACTIVE", "REVOKED", "LOCKED", "CHANGED", "EXPIRED"):
            with self.subTest(state=state):
                database, calls = make_database(ok([{"SessionId": 7, "State": state}]))
                result = database.check_session("token-a")
                self.assertTrue(result["success"])
                self.assertEqual((result["state"], result["session_id"]), (state, 7))
                query, params, transactional = calls[0]
                self.assertEqual(params, (database_service._token_hash("token-a"),),
                                 "chỉ gửi mã băm của token, không gửi token")
                self.assertFalse(transactional, "câu lệnh chỉ đọc, không cần transaction")
                self.assertIn("WHERE s.TokenHash = ?", query)

    def test_no_row_means_the_session_is_gone(self):
        database, _calls = make_database(ok([]))
        result = database.check_session("token-a")
        self.assertEqual((result["success"], result["state"], result["session_id"]), (True, "MISSING", None))

    def test_failure_to_ask_is_not_a_state(self):
        """Mất kết nối: không được có khóa 'state' để nơi gọi khỏi nhầm thành phiên hết hiệu lực."""
        database, _calls = make_database(failed())
        result = database.check_session("token-a")
        self.assertFalse(result["success"])
        self.assertNotIn("state", result)

    def test_locked_account_wins_over_other_reasons(self):
        """Thứ tự trong CASE quyết định lời báo cho người dùng: khóa tài khoản > thu hồi > đổi thông tin > hết hạn."""
        database, calls = make_database(ok([]))
        database.check_session("token-a")
        query = calls[0][0]
        order = [query.index(text) for text in ("'LOCKED'", "'REVOKED'", "'CHANGED'", "'EXPIRED'", "'ACTIVE'")]
        self.assertEqual(order, sorted(order))


class TouchSessionTests(unittest.TestCase):
    def test_only_a_valid_session_is_recorded(self):
        database, calls = make_database(ok())
        result = database.touch_session("token-a")
        self.assertTrue(result["success"])
        query, params, transactional = calls[0]
        self.assertEqual(params, (database_service._token_hash("token-a"),))
        self.assertTrue(transactional)
        for condition in ("s.RevokedAt IS NULL", "s.ExpiresAt > SYSUTCDATETIME()", "u.IsActivate = 1",
                          "s.AuthVersion = u.AuthVersion"):
            self.assertIn(condition, query)
        self.assertIn("MERGE dbo.AuthSessionActivity WITH (HOLDLOCK)", query)

    def test_missing_table_is_remembered_instead_of_asked_again(self):
        """CSDL chưa chạy script 07: chỉ thử một lần rồi nghỉ, không ghi lỗi vào log mỗi 30 giây."""
        for code in ("MISSING_SCHEMA", "PERMISSION_DENIED"):
            with self.subTest(code=code):
                database, calls = make_database(failed(code))
                with self.assertLogs("services.database_service", level="WARNING") as logs:
                    first = database.touch_session("token-a")
                self.assertEqual(first["code"], "ACTIVITY_UNAVAILABLE")
                self.assertIn("07_table_auth_session_activity.sql", logs.output[0])
                for _ in range(3):
                    self.assertEqual(database.touch_session("token-a")["code"], "ACTIVITY_UNAVAILABLE")
                self.assertEqual(len(calls), 1, "đã biết bảng chưa dùng được thì không hỏi CSDL nữa")

    def test_table_is_tried_again_later(self):
        """Quản trị viên chạy script xong thì tính năng tự bật lại, không phải mở lại phần mềm."""
        database, calls = make_database(failed("MISSING_SCHEMA"), ok())
        with self.assertLogs("services.database_service", level="WARNING"):
            database.touch_session("token-a")
        later = time.monotonic() + database_service._ACTIVITY_RETRY_SECONDS + 1
        with mock.patch.object(database_service.time, "monotonic", return_value=later):
            self.assertTrue(database.touch_session("token-a")["success"])
        self.assertEqual(len(calls), 2)

    def test_other_errors_are_returned_as_they_are(self):
        database, calls = make_database(failed("TIMEOUT"), ok())
        self.assertEqual(database.touch_session("token-a")["code"], "TIMEOUT")
        self.assertTrue(database.touch_session("token-a")["success"], "lỗi tạm thời không được tắt tính năng")
        self.assertEqual(len(calls), 2)

    def test_each_database_object_keeps_its_own_memo(self):
        first, _calls = make_database(failed("MISSING_SCHEMA"))
        with self.assertLogs("services.database_service", level="WARNING"):
            first.touch_session("token-a")
        second, calls = make_database(ok())
        self.assertTrue(second.touch_session("token-a")["success"])
        self.assertEqual(len(calls), 1)


def session_record(session_id=1, state="ACTIVE", seen=None, **changes):
    record = {"SessionId": session_id, "UserId": "U002", "UserName": "Trần Thị Bình",
              "UserEmail": "binh@example.com",
              "DeviceInfo": "KETOAN-01 | CONGTY\\binh.tt | Windows 10 | DucQuan (local, Session) | 10.0.0.31",
              "CreatedAt": datetime(2026, 12, 26, 1, 0, 0), "ExpiresAt": datetime(2026, 12, 27, 1, 0, 0),
              "RevokedAt": None, "LastSeenAt": seen, "State": state, "IsCurrent": 0,
              "NowUtc": datetime(2026, 12, 26, 3, 0, 0)}
    record.update(changes)
    return record


class ListLoginSessionsTests(unittest.TestCase):
    def test_all_accounts_with_history(self):
        database, calls = make_database(ok([session_record(seen=datetime(2026, 12, 26, 2, 59, 50))]))
        result = database.list_login_sessions(current_token="token-a")
        self.assertTrue(result["success"])
        self.assertTrue(result["activity_available"])
        query, params, transactional = calls[0]
        self.assertEqual(params, (300, database_service._token_hash("token-a")))
        self.assertFalse(transactional)
        self.assertNotIn("WHERE", query, "không lọc gì: mọi tài khoản, cả phiên đã kết thúc")
        self.assertIn("LEFT JOIN dbo.AuthSessionActivity", query)
        self.assertIn("ORDER BY s.SessionId DESC", query)

    def test_times_come_back_as_utc(self):
        """Giờ trong CSDL không kèm múi giờ; trả ra phải là UTC để giao diện đổi đúng sang giờ của máy."""
        database, _calls = make_database(ok([session_record(seen=datetime(2026, 12, 26, 2, 59, 50))]))
        result = database.list_login_sessions()
        row = result["records"][0]
        for column in ("CreatedAt", "ExpiresAt", "LastSeenAt", "NowUtc"):
            self.assertEqual(row[column].tzinfo, timezone.utc, column)
        self.assertIsNone(row["RevokedAt"])
        self.assertEqual(result["data"][0][result["columns"].index("NowUtc")], NOW)
        self.assertIs(result["result_sets"][0]["data"], result["data"])

    def test_one_account_and_only_valid_sessions(self):
        database, calls = make_database(ok([]))
        database.list_login_sessions("U002", include_ended=False, limit=50)
        query, params, _transactional = calls[0]
        self.assertEqual(params[0], 50)
        self.assertEqual(params[1], bytes(32), "không có token: so với 32 byte 0, không trùng mã băm nào")
        self.assertEqual(params[2:], ("U002",))
        where = query[query.index("WHERE"):]
        for condition in ("s.UserId = ?", "s.RevokedAt IS NULL", "s.ExpiresAt > SYSUTCDATETIME()",
                          "u.IsActivate = 1", "s.AuthVersion = u.AuthVersion"):
            self.assertIn(condition, where)

    def test_values_never_enter_the_statement_text(self):
        database, calls = make_database(ok([]))
        database.list_login_sessions("U002", current_token="token-bi-mat")
        query = calls[0][0]
        self.assertNotIn("U002", query)
        self.assertNotIn("token-bi-mat", query)

    def test_invalid_input_is_rejected_before_the_database(self):
        database, calls = make_database()
        for arguments in ({"limit": 0}, {"limit": 5000}, {"limit": "10"}, {"user_id": "U002'; DROP TABLE x"}):
            with self.subTest(arguments=arguments):
                with self.assertRaises(ValueError):
                    database.list_login_sessions(**arguments)
        self.assertEqual(calls, [])

    def test_missing_activity_table_falls_back_to_plain_sessions(self):
        """CSDL chưa chạy script 07: vẫn xem được phiên, chỉ thiếu lần hoạt động cuối."""
        database, calls = make_database(failed("MISSING_SCHEMA"), ok([session_record()]), ok([session_record()]))
        with self.assertLogs("services.database_service", level="WARNING"):
            result = database.list_login_sessions("U002")
        self.assertTrue(result["success"])
        self.assertFalse(result["activity_available"])
        self.assertIsNone(result["records"][0]["LastSeenAt"])
        self.assertIn("LEFT JOIN dbo.AuthSessionActivity", calls[0][0])
        self.assertNotIn("AuthSessionActivity", calls[1][0])
        self.assertEqual(calls[0][1], calls[1][1], "câu lệnh thay thế dùng đúng các tham số cũ")

        again = database.list_login_sessions("U002")
        self.assertFalse(again["activity_available"])
        self.assertEqual(len(calls), 3, "lần sau đi thẳng vào câu lệnh không có bảng hoạt động")
        self.assertNotIn("AuthSessionActivity", calls[2][0])

    def test_other_failures_are_not_retried(self):
        database, calls = make_database(failed("TIMEOUT", "Database quá thời gian xử lý."))
        result = database.list_login_sessions()
        self.assertFalse(result["success"])
        self.assertNotIn("activity_available", result)
        self.assertEqual(len(calls), 1)


class CreateSessionDeviceTests(unittest.TestCase):
    """create_session_by_email: máy chủ CSDL nối địa chỉ IP của kết nối vào mô tả thiết bị."""

    def setUp(self):
        self.executed = []
        database = MyDatabase.__new__(MyDatabase)
        cursor = mock.Mock()
        cursor.execute.side_effect = lambda sql, params: self.executed.append((sql, params))

        @contextmanager
        def transaction():
            yield cursor

        row = {"SessionId": 9, "ExpiresAt": datetime(2027, 1, 25, 3, 0, 0)}
        database._transaction = transaction
        database._lock_user = lambda _cursor, _email, _user_id=None: {"UserId": "U002", "IsActivate": True,
                                                                     "AuthVersion": 4}
        database._read_sets = lambda _cursor: [{"columns": list(row), "data": [tuple(row.values())],
                                                "records": [row]}]
        self.database = database

    def create(self, device):
        result = self.database.create_session_by_email("binh@example.com", days=30, device_info=device,
                                                       expected_auth_version=4)
        self.assertTrue(result["success"], result)
        return self.executed[-1]

    def test_address_is_appended_by_the_server(self):
        sql, params = self.create("KETOAN-01 | binh | Windows 11 | DucQuan (local, Remember)")
        self.assertIn("CONNECTIONPROPERTY('client_net_address')", sql)
        self.assertIn("LEFT(CONCAT(CAST(? AS NVARCHAR(256)), N' | ',", sql)
        self.assertEqual(params[-1], "KETOAN-01 | binh | Windows 11 | DucQuan (local, Remember)")
        self.assertEqual(sql.count("?"), len(params))
        self.assertNotIn("KETOAN-01", sql, "mô tả thiết bị đi qua tham số, không ghép vào câu lệnh")

    def test_no_description_stays_null(self):
        sql, params = self.create(None)
        self.assertNotIn("CONNECTIONPROPERTY", sql)
        self.assertIsNone(params[-1])
        self.assertEqual(sql.count("?"), len(params))


# ----------------------------------------------------------------------------------------------------------
# services/session_watcher.py
# ----------------------------------------------------------------------------------------------------------
class WatchedDatabase:
    """Dịch vụ CSDL giả lập cho SessionWatcher: trả lần lượt các kết quả trong `script`, hết thì lặp lại cái cuối."""

    def __init__(self, *script):
        self.script = list(script) or ["ACTIVE"]
        self.checks = []
        self.beats = []
        self.lock = threading.Lock()

    def check_session(self, token):
        with self.lock:
            self.checks.append((token, time.monotonic()))
            step = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(step, BaseException):
            raise step
        if step is None:
            return failed()
        return ok(state=step)

    def touch_session(self, token):
        with self.lock:
            self.beats.append(token)
        return ok()


class SessionWatcherTests(unittest.TestCase):
    def setUp(self):
        self.invalid = []
        self.posted = []

    def post(self, func, *args):
        """Thay UiDispatcher.post: chạy ngay (trong luồng của bộ theo dõi) và ghi lại."""
        self.posted.append(func)
        func(*args)

    def watcher(self, database, token="token-a", **options):
        options.setdefault("check_seconds", 0.02)
        options.setdefault("heartbeat_seconds", 0.05)
        options.setdefault("retry_seconds", 0.02)
        watcher = SessionWatcher(database, token, post=self.post, on_invalid=self.invalid.append, **options)
        self.addCleanup(watcher.stop)
        return watcher

    @staticmethod
    def wait(condition, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if condition():
                return True
            time.sleep(0.005)
        return condition()

    def test_valid_session_keeps_running_and_beats(self):
        database = WatchedDatabase("ACTIVE")
        watcher = self.watcher(database)
        self.assertTrue(watcher.start())
        self.assertTrue(self.wait(lambda: len(database.checks) >= 4 and len(database.beats) >= 2))
        self.assertTrue(watcher.running)
        self.assertEqual(self.invalid, [])
        self.assertEqual({token for token, _moment in database.checks}, {"token-a"})
        self.assertLess(len(database.beats), len(database.checks), "ghi nhịp thưa hơn kiểm tra phiên")

    def test_first_check_and_beat_happen_immediately(self):
        """Vừa đăng nhập xong là phiên đã hiện "đang mở phần mềm" ở trang chủ, không chờ hết một chu kỳ."""
        database = WatchedDatabase("ACTIVE")
        started = time.monotonic()
        self.watcher(database, check_seconds=30, heartbeat_seconds=30).start()
        self.assertTrue(self.wait(lambda: database.beats))
        self.assertLess(database.checks[0][1] - started, 1.0)

    def test_ended_session_is_reported_once_and_watching_stops(self):
        for state in ("REVOKED", "LOCKED", "CHANGED", "EXPIRED", "MISSING"):
            with self.subTest(state=state):
                self.invalid.clear()
                database = WatchedDatabase("ACTIVE", "ACTIVE", state)
                watcher = self.watcher(database)
                with self.assertLogs("services.session_watcher", level="WARNING") as logs:
                    watcher.start()
                    self.assertTrue(self.wait(lambda: self.invalid))
                self.assertIn(state, logs.output[0])
                checks = len(database.checks)
                time.sleep(0.15)
                self.assertEqual(self.invalid, [state])
                self.assertEqual(len(database.checks), checks, "đã báo rồi thì thôi hỏi CSDL")
                self.assertFalse(watcher.running)

    def test_database_failure_never_logs_the_user_out(self):
        """Mất mạng, máy chủ bận, lỗi lạ: không phải là "phiên hết hiệu lực"."""
        database = WatchedDatabase(None, RuntimeError("mất kết nối"), {"success": True}, "ACTIVE")
        with self.assertLogs("services.session_watcher", level="WARNING"):
            watcher = self.watcher(database)
            watcher.start()
            self.assertTrue(self.wait(lambda: database.beats))
        self.assertEqual(self.invalid, [])
        self.assertTrue(watcher.running)

    def test_retries_slow_down_while_the_database_is_unreachable(self):
        database = WatchedDatabase(None)
        with mock.patch.object(session_watcher, "MAX_RETRY_SECONDS", 0.2):
            self.watcher(database, retry_seconds=0.02).start()
            self.assertTrue(self.wait(lambda: len(database.checks) >= 6))
        moments = [moment for _token, moment in database.checks]
        gaps = [later - earlier for earlier, later in zip(moments, moments[1:])]
        self.assertLess(gaps[0], 0.1)
        self.assertGreater(gaps[3], gaps[0] * 2, f"khoảng chờ phải dài dần: {gaps}")
        self.assertLess(max(gaps), 0.6, "nhưng không vượt quá mức trần")
        self.assertEqual(database.beats, [], "không hỏi được phiên thì cũng không ghi nhịp")

    def test_recovery_returns_to_the_normal_pace(self):
        database = WatchedDatabase(None, None, None, "ACTIVE")
        self.watcher(database, retry_seconds=0.08, check_seconds=0.01).start()
        self.assertTrue(self.wait(lambda: len(database.checks) >= 8))
        moments = [moment for _token, moment in database.checks]
        # Lượt 0-2 thất bại (chờ 0,08 -> 0,16 -> 0,32 giây); từ lượt 3 thành công: ba chu kỳ bình thường
        # (0,01 giây mỗi chu kỳ) phải ngắn hơn hẳn MỘT lần chờ cuối cùng lúc đang lỗi
        self.assertLess(moments[7] - moments[4], moments[3] - moments[2],
                        "kết nối lại được thì trở về chu kỳ bình thường")

    def test_stop_before_the_answer_arrives_suppresses_the_report(self):
        """Người dùng tự đăng xuất đúng lúc CSDL đang trả lời "phiên đã bị thu hồi": không báo nữa."""
        release = threading.Event()
        database = WatchedDatabase("REVOKED")
        original = database.check_session

        def slow_check(token):
            release.wait(3)
            return original(token)

        database.check_session = slow_check
        watcher = self.watcher(database)
        watcher.start()
        watcher.stop()
        release.set()
        time.sleep(0.15)
        self.assertEqual(self.invalid, [])
        self.assertEqual(self.posted, [])

    def test_stop_between_post_and_delivery_suppresses_the_report(self):
        """Lời báo đã nằm trong hàng đợi giao diện nhưng người dùng đăng xuất trước khi tới lượt."""
        queued = []
        database = WatchedDatabase("REVOKED")
        watcher = SessionWatcher(database, "token-a", post=lambda func, *args: queued.append((func, args)),
                                 on_invalid=self.invalid.append, check_seconds=0.02)
        with self.assertLogs("services.session_watcher", level="WARNING"):
            watcher.start()
            self.assertTrue(self.wait(lambda: queued))
        watcher.stop()
        func, args = queued[0]
        func(*args)
        self.assertEqual(self.invalid, [])

    def test_nothing_to_watch(self):
        self.assertFalse(self.watcher(WatchedDatabase(), token="").start(), "chưa tạo được phiên: không có token")
        self.assertFalse(self.watcher(WatchedDatabase(), token=None).start())
        self.assertFalse(self.watcher(object()).start(), "dịch vụ CSDL không có check_session")
        self.assertFalse(SessionWatcher.supported(object()))
        self.assertTrue(SessionWatcher.supported(WatchedDatabase()))

    def test_database_without_heartbeat_is_still_watched(self):
        class CheckOnly:
            def __init__(self):
                self.answers = ["ACTIVE", "ACTIVE", "REVOKED"]

            def check_session(self, _token):
                return ok(state=self.answers.pop(0) if len(self.answers) > 1 else self.answers[0])

        with self.assertLogs("services.session_watcher", level="WARNING"):
            self.watcher(CheckOnly()).start()
            self.assertTrue(self.wait(lambda: self.invalid))
        self.assertEqual(self.invalid, ["REVOKED"])

    def test_heartbeat_failure_does_not_stop_the_checks(self):
        database = WatchedDatabase("ACTIVE", "ACTIVE", "ACTIVE", "REVOKED")
        database.touch_session = mock.Mock(side_effect=RuntimeError("lỗi ghi nhịp"))
        with self.assertLogs("services.session_watcher", level="WARNING"):
            self.watcher(database).start()
            self.assertTrue(self.wait(lambda: self.invalid))
        self.assertEqual(self.invalid, ["REVOKED"])

    def test_start_twice_runs_one_thread(self):
        database = WatchedDatabase("ACTIVE")
        watcher = self.watcher(database, check_seconds=30, heartbeat_seconds=30)
        self.assertTrue(watcher.start())
        self.assertFalse(watcher.start())
        self.assertTrue(self.wait(lambda: database.beats))
        time.sleep(0.1)
        self.assertEqual(len(database.checks), 1)

    def test_every_state_has_its_own_explanation(self):
        messages = {state: session_end_message(state) for state in
                    ("REVOKED", "LOCKED", "CHANGED", "EXPIRED", "MISSING")}
        self.assertEqual(len(set(messages.values())), 5)
        self.assertIn("từ xa", messages["REVOKED"])
        self.assertIn("bị khóa", messages["LOCKED"])
        self.assertIn("Mật khẩu", messages["CHANGED"])
        self.assertIn("hết hạn", messages["EXPIRED"])
        self.assertIn("đăng nhập lại", session_end_message("TRANG_THAI_LA").casefold())
        self.assertIn("đăng nhập lại", session_end_message(None).casefold())


# ----------------------------------------------------------------------------------------------------------
# gui/home_sessions.py (các hàm thuần)
# ----------------------------------------------------------------------------------------------------------
def moment_text(value):
    return value.strftime("%d/%m %H:%M") if value is not None else ""


class SessionRowTests(unittest.TestCase):
    def build(self, **changes):
        return home_sessions.build_sessions(ok([session_record(**changes)]))[0]

    def test_record_becomes_a_row(self):
        row = self.build(seen=datetime(2026, 12, 26, 2, 59, 40), IsCurrent=1)
        self.assertEqual((row.session_id, row.user_id, row.username, row.email),
                         (1, "U002", "Trần Thị Bình", "binh@example.com"))
        self.assertEqual((row.device.machine, row.device.address), ("KETOAN-01", "10.0.0.31"))
        self.assertTrue(row.is_current)
        self.assertEqual(row.idle_seconds, 20)
        self.assertTrue(row.active and row.online)

    def test_online_needs_a_recent_beat_and_a_valid_session(self):
        limit = home_sessions.SESSION_ONLINE_SECONDS
        at = lambda seconds: datetime(2026, 12, 26, 3, 0, 0) - timedelta(seconds=seconds)  # noqa: E731
        self.assertTrue(self.build(seen=at(limit)).online)
        self.assertFalse(self.build(seen=at(limit + 1)).online)
        self.assertFalse(self.build(seen=None).online, "chưa ghi nhịp lần nào")
        self.assertFalse(self.build(seen=at(1), state="REVOKED").online, "phiên đã thu hồi thì không còn 'đang mở'")

    def test_clock_of_this_computer_is_not_used(self):
        """Độ trễ tính bằng NowUtc của máy chủ CSDL: đồng hồ máy người dùng sai cũng không làm sai kết quả."""
        row = self.build(seen=datetime(2020, 1, 1, 0, 0, 30), NowUtc=datetime(2020, 1, 1, 0, 1, 0))
        self.assertEqual(row.idle_seconds, 30)
        self.assertTrue(row.online)

    def test_beat_ahead_of_the_server_clock_counts_as_now(self):
        row = self.build(seen=datetime(2026, 12, 26, 3, 0, 5))
        self.assertEqual(row.idle_seconds, 0)

    def test_mixed_timezone_values_do_not_crash(self):
        row = self.build(seen=datetime(2026, 12, 26, 2, 59, 0, tzinfo=timezone.utc))
        self.assertIsNone(row.idle_seconds)

    def test_missing_fields_do_not_crash(self):
        rows = home_sessions.build_sessions(ok([{"SessionId": 3}]))
        self.assertEqual((rows[0].session_id, rows[0].username, rows[0].state), (3, "", ""))
        self.assertEqual(home_sessions.build_sessions({"records": None}), [])

    def test_status_text(self):
        at = lambda seconds: datetime(2026, 12, 26, 3, 0, 0) - timedelta(seconds=seconds)  # noqa: E731
        cases = [
            (dict(seen=at(5)), "● Đang mở phần mềm"),
            (dict(seen=at(5), IsCurrent=1), "● Đang mở phần mềm (máy này)"),
            (dict(seen=None, IsCurrent=1), "Còn hiệu lực (máy này)"),
            (dict(seen=at(5 * 3600)), "Không mở phần mềm · 5 giờ trước"),
            (dict(seen=None), "Còn hiệu lực"),
            (dict(state="REVOKED", RevokedAt=datetime(2026, 12, 25, 7, 5)), "Đã đăng xuất lúc 25/12 07:05"),
            (dict(state="REVOKED", RevokedAt=None), "Đã đăng xuất lúc"),
            (dict(state="EXPIRED"), "Hết hạn lúc 27/12 01:00"),
            (dict(state="LOCKED"), "Tài khoản bị khóa"),
            (dict(state="CHANGED"), "Hết hiệu lực (đổi mật khẩu / quyền)"),
            (dict(state="KHAC"), "KHAC"),
        ]
        for changes, expected in cases:
            with self.subTest(changes=changes):
                self.assertEqual(home_sessions.status_text(self.build(**changes), moment_text), expected)

    def test_age_is_written_for_people(self):
        cases = [(0, "vừa xong"), (59, "vừa xong"), (60, "1 phút trước"), (3599, "59 phút trước"),
                 (3600, "1 giờ trước"), (86399, "23 giờ trước"), (86400, "1 ngày trước"), (10 * 86400, "10 ngày trước")]
        for seconds, expected in cases:
            with self.subTest(seconds=seconds):
                self.assertEqual(home_sessions.describe_age(seconds), expected)

    def test_login_method(self):
        cases = [("DucQuan (local, Remember)", "Mật khẩu (ghi nhớ)"), ("DucQuan (local, Session)", "Mật khẩu"),
                 ("DucQuan (google, Remember)", "Google (ghi nhớ)"), ("DucQuan (Google, session)", "Google"),
                 ("Quan Desktop (local, Remember)", "Mật khẩu (ghi nhớ)"), ("App (sso, Kiosk)", "sso (kiosk)"),
                 ("Tên ứng dụng lạ", "Tên ứng dụng lạ"), ("", ""), (None, "")]
        for app, expected in cases:
            with self.subTest(app=app):
                self.assertEqual(home_sessions.login_method(app), expected)


if __name__ == "__main__":
    unittest.main()
