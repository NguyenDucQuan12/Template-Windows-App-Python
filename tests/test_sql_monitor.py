"""
Kiểm thử lớp giám sát SQL Server (services/sql_server_monitor.py) với dữ liệu dựng sẵn và một
phiên kết nối GIẢ LẬP - không cần SQL Server.

Chạy:  python -m unittest tests.test_sql_monitor -v
"""
import datetime as dt
import json
import os
import sys
import unittest
from contextlib import contextmanager

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from services import sql_server_monitor as monitor
from services.sql_server_monitor import (
    BackupPattern,
    DatabaseBackupStatus,
    DatabaseHealth,
    agent_datetime,
    agent_duration,
    assess_backup_status,
    assess_database_health,
    classify_log_line,
    describe_schedule,
    describe_task_result,
    detect_backup_command,
    mask_secrets,
    parse_windows_tasks,
)

NOW = dt.datetime(2026, 12, 4, 12, 0, 0)


class FormattingTests(unittest.TestCase):
    def test_agent_date_time_and_duration(self):
        self.assertEqual(agent_datetime(20261204, 13005), dt.datetime(2026, 12, 4, 1, 30, 5))
        self.assertEqual(agent_datetime(20261204, 233000), dt.datetime(2026, 12, 4, 23, 30, 0))
        self.assertIsNone(agent_datetime(0, 0))
        self.assertIsNone(agent_datetime(None, None))
        self.assertIsNone(agent_datetime(20261340, 0))          # ngày không hợp lệ
        self.assertEqual(agent_duration(13005), "1:30:05")
        self.assertEqual(agent_duration(1234530), "123:45:30")  # giờ có thể vượt 99
        self.assertEqual(agent_duration(None), "0:00:00")

    def test_schedule_descriptions(self):
        self.assertEqual(describe_schedule(4, 1, 1, 0, 0, 0, 10000), "Hằng ngày lúc 01:00")
        self.assertEqual(describe_schedule(4, 3, 1, 0, 0, 0, 233000), "Mỗi 3 ngày lúc 23:30")
        self.assertEqual(describe_schedule(4, 1, 4, 15, 0, 0, 0), "Hằng ngày, mỗi 15 phút từ 00:00")
        self.assertEqual(describe_schedule(4, 1, 8, 2, 0, 0, 80000), "Hằng ngày, mỗi 2 giờ từ 08:00")
        self.assertEqual(describe_schedule(8, 1, 1, 0, 0, 1, 0), "Hằng tuần vào Chủ nhật lúc 00:00")
        self.assertEqual(describe_schedule(8, 2 | 32, 1, 0, 0, 2, 190000),
                         "Mỗi 2 tuần vào Thứ 2, Thứ 6 lúc 19:00")
        self.assertEqual(describe_schedule(16, 15, 1, 0, 0, 1, 30000), "Hằng tháng vào ngày 15 lúc 03:00")
        self.assertEqual(describe_schedule(32, 1, 1, 0, 16, 1, 20000),
                         "Hằng tháng vào Chủ nhật cuối cùng lúc 02:00")
        self.assertEqual(describe_schedule(64), "Khi SQL Server Agent khởi động")
        self.assertEqual(describe_schedule(128), "Khi máy chủ rảnh (CPU nhàn rỗi)")
        self.assertIn("không xác định", describe_schedule(999))
        self.assertEqual(describe_schedule(None, None, None, None, None, None, None)[:4], "Lịch")

    def test_spans_intervals_and_sizes(self):
        self.assertEqual(monitor.format_span(45), "45 giây")
        self.assertEqual(monitor.format_span(15 * 60), "15 phút")
        self.assertEqual(monitor.format_span(3 * 3600 + 20 * 60), "3 giờ 20 phút")
        self.assertEqual(monitor.format_span(2 * 86400 + 5 * 3600), "2 ngày 5 giờ")
        self.assertEqual(monitor.format_interval(900), "~15 phút/lần")
        self.assertEqual(monitor.format_interval(86400), "~24 giờ/lần")
        self.assertEqual(monitor.format_interval(7 * 86400), "~7 ngày/lần")
        self.assertEqual(monitor.format_interval(None), "")
        self.assertEqual(monitor.format_size(900), "900 B")
        self.assertEqual(monitor.format_size(5 * 1024 ** 2), "5.0 MB")
        self.assertEqual(monitor.format_size(3 * 1024 ** 4), "3.00 TB")
        self.assertEqual(monitor.format_age(NOW - dt.timedelta(hours=5), NOW), "5 giờ")
        self.assertEqual(monitor.format_moment(None), "")

    def test_passwords_are_masked(self):
        command = ('powershell.exe -File C:\\Scripts\\Backup-Db.ps1 -Database Docker -SqlUser sa '
                   '-SqlPass "S3cret Pass!" -Type Log')
        masked = mask_secrets(command)
        self.assertNotIn("S3cret", masked)
        self.assertIn("-SqlPass ***", masked)
        self.assertIn("-Database Docker", masked)               # phần còn lại giữ nguyên
        self.assertNotIn("abc123", mask_secrets("sqlcmd -S . -U sa -P abc123 -Q \"BACKUP DATABASE x\""))
        self.assertNotIn("hunter2", mask_secrets("schtasks /Create /RU admin /RP hunter2 /TN x"))
        self.assertEqual(mask_secrets("CREATE LOGIN a WITH PASSWORD = N'p''w'"),
                         "CREATE LOGIN a WITH PASSWORD = '***'")
        self.assertEqual(mask_secrets("-Path C:\\data -Pattern *.bak"), "-Path C:\\data -Pattern *.bak")
        self.assertEqual(mask_secrets(None), "")

    def test_log_lines_are_classified(self):
        self.assertEqual(classify_log_line("Error: 823, Severity: 24, State: 2."), "critical")
        self.assertEqual(classify_log_line("BACKUP failed to complete the command BACKUP LOG Docker."),
                         "critical")
        self.assertEqual(classify_log_line("Login failed for user 'sa'. Reason: ..."), "warning")
        self.assertEqual(classify_log_line("Error: 18456, Severity: 14, State: 8."), "warning")
        self.assertEqual(classify_log_line("Log was backed up. Database: Docker"), "info")

    def test_task_scheduler_results(self):
        self.assertEqual(describe_task_result(0), "Thành công")
        self.assertEqual(describe_task_result(0x41301), "Đang chạy")
        self.assertIn("0x800710E0", describe_task_result(-2147020576))      # số âm 32 bit từ PowerShell
        self.assertEqual(describe_task_result(0x12345), "Lỗi (mã 0x12345)")
        self.assertEqual(describe_task_result(None), "")


class BackupCommandDetectionTests(unittest.TestCase):
    def test_tsql_backup(self):
        found, kind, targets, known = detect_backup_command(
            "BACKUP DATABASE [Sales] TO DISK = N'E:\\b\\s.bak' WITH INIT;\nBACKUP LOG Sales TO DISK='x'")
        self.assertEqual((found, kind, targets, known), (True, "Lệnh T-SQL BACKUP", ["Sales"], True))

    def test_backup_with_variable_target_is_unknown(self):
        found, _kind, targets, known = detect_backup_command(
            "DECLARE @n sysname; ... BACKUP DATABASE @n TO DISK = @p")
        self.assertTrue(found)
        self.assertEqual(targets, [])
        self.assertFalse(known)

    def test_ola_hallengren(self):
        found, kind, targets, known = detect_backup_command(
            "EXECUTE dbo.DatabaseBackup @Databases = 'USER_DATABASES, master', @BackupType = 'FULL'")
        self.assertTrue(found and known)
        self.assertIn("Ola Hallengren", kind)
        self.assertEqual(targets, ["USER_DATABASES", "master"])

    def test_agent_job_script_from_assets(self):
        found, kind, targets, known = detect_backup_command(
            "EXEC master.dbo.usp_BackupDatabase @Database = N'O''Brien DB', @BasePath = N'D:\\Backup', "
            "@Type = 'LOG', @Stripes = 2, @Verify = 0;")
        self.assertEqual((found, kind, targets, known), (True, "usp_BackupDatabase", ["O'Brien DB"], True))

    def test_powershell_and_scripts(self):
        self.assertEqual(detect_backup_command("Backup-SqlDatabase -ServerInstance . -Database 'HR'")[2],
                         ["HR"])
        found, _kind, _targets, known = detect_backup_command(
            "sqlcmd -S . -i C:\\jobs\\nightly_backup.sql", "CmdExec")
        self.assertTrue(found)
        self.assertFalse(known)

    def test_non_backup_commands(self):
        for command in ("EXEC msdb.dbo.sp_syspolicy_purge_history", "DBCC CHECKDB ('Sales')",
                        "SELECT * FROM msdb.dbo.backupset", "", None):
            self.assertFalse(detect_backup_command(command)[0], command)

    def test_job_coverage(self):
        job = monitor.AgentJob("1", "Nightly", True, is_backup=True, targets=["USER_DATABASES"])
        self.assertTrue(job.covers("Sales"))
        self.assertFalse(job.covers("master"))
        self.assertTrue(monitor.AgentJob("2", "All", True, is_backup=True, targets=["*"]).covers("msdb"))
        self.assertIsNone(monitor.AgentJob("3", "Plan", True, is_backup=True, targets_known=False)
                          .covers("Sales"))
        self.assertFalse(monitor.AgentJob("4", "Cleanup", True).covers("Sales"))


def pattern(kind, count, last, interval_seconds, spread_seconds=5.0, users=("DOMAIN\\svc",)):
    first = last - dt.timedelta(seconds=interval_seconds * (count - 1)) if count > 1 else last
    return BackupPattern(kind, count=count, first=first, last=last, users=list(users),
                         devices=["đĩa"], total_bytes=1e6, time_spread_seconds=spread_seconds,
                         median_interval_seconds=interval_seconds if count > 1 else None)


def database(**overrides):
    values = {"name": "Sales", "state": "ONLINE", "recovery_model": "SIMPLE",
              "created": NOW - dt.timedelta(days=400)}
    values.update(overrides)
    return DatabaseBackupStatus(**values)


class BackupAssessmentTests(unittest.TestCase):
    def test_never_backed_up(self):
        item = assess_backup_status(database(), now=NOW)
        self.assertEqual((item.automatic, item.severity), ("none", "critical"))
        self.assertIn("CHƯA TỪNG", item.verdict)
        # CSDL hệ thống: chỉ cảnh báo; CSDL vừa tạo: chỉ là thông tin
        self.assertEqual(assess_backup_status(database(name="msdb", is_system=True), now=NOW).severity,
                         "warning")
        fresh = assess_backup_status(database(created=NOW - dt.timedelta(hours=2)), now=NOW)
        self.assertEqual(fresh.severity, "info")

    def test_regular_backups_outside_agent(self):
        last_full = NOW - dt.timedelta(hours=12)
        item = database(last_full=last_full,
                        patterns={"FULL": pattern("FULL", 30, last_full, 86400)})
        assess_backup_status(item, now=NOW)
        self.assertEqual((item.automatic, item.severity), ("scheduled", "ok"))
        self.assertIn("~24 giờ/lần", item.automatic_text)
        self.assertIn("DOMAIN\\svc", item.automatic_text)
        self.assertEqual(item.verdict, "Đạt")

    def test_agent_job_is_reported_first(self):
        last_full = NOW - dt.timedelta(hours=3)
        item = database(last_full=last_full, agent_jobs=["Nightly backup"],
                        patterns={"FULL": pattern("FULL", 30, last_full, 86400,
                                                  users=("NT SERVICE\\SQLSERVERAGENT",))})
        assess_backup_status(item, now=NOW)
        self.assertEqual(item.automatic, "agent")
        self.assertIn("Nightly backup", item.automatic_text)

    def test_schedule_that_stopped_is_flagged(self):
        last_full = NOW - dt.timedelta(days=2)
        last_log = NOW - dt.timedelta(days=3)
        item = database(recovery_model="FULL", last_full=last_full, last_log=last_log, patterns={
            "FULL": pattern("FULL", 4, last_full, 7 * 86400),
            "LOG": pattern("LOG", 500, last_log, 900, spread_seconds=80000)})
        assess_backup_status(item, now=NOW)
        self.assertEqual(item.automatic, "scheduled")           # FULL vẫn chạy đúng chu kỳ
        self.assertIn("riêng LOG ĐÃ NGỪNG", item.automatic_text)
        self.assertEqual(item.severity, "warning")
        self.assertIn("ĐÃ DỪNG", item.verdict)
        self.assertIn("~15 phút/lần", item.verdict)

        # Mọi loại đều im lặng quá lâu -> coi như lịch đã dừng hẳn
        old = NOW - dt.timedelta(days=40)
        stopped = database(last_full=old, patterns={"FULL": pattern("FULL", 10, old, 86400)})
        assess_backup_status(stopped, now=NOW)
        self.assertEqual((stopped.automatic, stopped.severity), ("stopped", "critical"))

    def test_manual_backups_are_not_called_automatic(self):
        last_full = NOW - dt.timedelta(days=3)
        item = database(last_full=last_full, patterns={
            # 3 bản trong kỳ nhưng vào các giờ rất khác nhau trong ngày: bấm tay
            "FULL": pattern("FULL", 3, last_full, 5 * 86400, spread_seconds=6 * 3600)})
        assess_backup_status(item, now=NOW)
        self.assertEqual(item.automatic, "manual")
        self.assertEqual(item.severity, "warning")
        self.assertIn("Không có sao lưu tự động", item.verdict)

    def test_full_recovery_without_log_backups(self):
        last_full = NOW - dt.timedelta(hours=6)
        item = database(recovery_model="FULL", last_full=last_full,
                        patterns={"FULL": pattern("FULL", 30, last_full, 86400)})
        assess_backup_status(item, now=NOW)
        self.assertEqual(item.severity, "warning")
        self.assertIn("chưa từng sao lưu LOG", item.verdict)

    def test_old_full_backup_and_offline_database(self):
        stale = assess_backup_status(database(last_full=NOW - dt.timedelta(days=20)), now=NOW)
        self.assertIn("FULL/DIFF gần nhất", stale.verdict)
        # Có DIFF mới thì bản FULL cũ không còn là vấn đề
        with_diff = assess_backup_status(
            database(last_full=NOW - dt.timedelta(days=20), last_diff=NOW - dt.timedelta(hours=5),
                     patterns={"DIFF": pattern("DIFF", 25, NOW - dt.timedelta(hours=5), 86400)}), now=NOW)
        self.assertNotIn("FULL/DIFF gần nhất", with_diff.verdict)
        offline = assess_backup_status(database(state="OFFLINE"), now=NOW)
        self.assertEqual(offline.severity, "info")
        self.assertIn("OFFLINE", offline.verdict)


class HealthAssessmentTests(unittest.TestCase):
    @staticmethod
    def healthy(**overrides):
        values = {"name": "Sales", "state": "ONLINE", "user_access": "MULTI_USER",
                  "recovery_model": "SIMPLE", "page_verify": "CHECKSUM", "data_mb": 500.0, "log_mb": 100.0,
                  "log_used_percent": 12.0, "log_reuse_wait": "NOTHING", "checkdb_known": True,
                  "last_checkdb": NOW - dt.timedelta(days=3)}
        values.update(overrides)
        return DatabaseHealth(**values)

    def test_healthy_database(self):
        item = assess_database_health(self.healthy(), now=NOW)
        self.assertEqual((item.severity, item.issues), ("ok", []))

    def test_each_problem_is_reported(self):
        cases = {
            "SUSPECT": self.healthy(state="SUSPECT"),
            "trang dữ liệu hỏng": self.healthy(suspect_pages=2),
            "PAGE_VERIFY": self.healthy(page_verify="NONE"),
            "AUTO_CLOSE": self.healthy(auto_close=True),
            "AUTO_SHRINK": self.healthy(auto_shrink=True),
            "Tệp log đã dùng 92%": self.healthy(log_used_percent=92.0, log_reuse_wait="LOG_BACKUP"),
            "Chưa từng chạy DBCC CHECKDB": self.healthy(last_checkdb=None),
            "ngày trước": self.healthy(last_checkdb=NOW - dt.timedelta(days=90)),
            "SINGLE_USER": self.healthy(user_access="SINGLE_USER"),
            "lớn hơn nhiều so với dữ liệu": self.healthy(data_mb=900.0, log_mb=18000.0),
        }
        for expected, item in cases.items():
            assess_database_health(item, now=NOW)
            self.assertIn(expected, "; ".join(item.issues), expected)
            self.assertNotEqual(item.severity, "ok", expected)
        self.assertEqual(cases["SUSPECT"].severity, "critical")
        self.assertEqual(cases["trang dữ liệu hỏng"].severity, "critical")
        self.assertEqual(cases["AUTO_CLOSE"].severity, "warning")

    def test_unknown_checkdb_and_tempdb_are_not_flagged(self):
        unknown = assess_database_health(self.healthy(checkdb_known=False, last_checkdb=None), now=NOW)
        self.assertEqual(unknown.severity, "ok")
        self.assertEqual(unknown.checkdb_text, "(không rõ)")
        tempdb = assess_database_health(
            self.healthy(name="tempdb", page_verify="NONE", last_checkdb=None), now=NOW)
        self.assertEqual(tempdb.severity, "ok")


class WindowsTaskParsingTests(unittest.TestCase):
    PAYLOAD = json.dumps([
        {"name": "BK_LOG_Docker", "path": "\\", "state": "Ready", "run_as": "ADMIN",
         "actions": "powershell.exe -File C:\\Scripts\\Backup-Db.ps1 -Database Docker -SqlUser sa "
                    "-SqlPass Tr0ub4dor -Type Log",
         "last_run": "2026-12-04T22:55:35", "last_result": 2147946720, "next_run": "2026-12-04T23:01:00"},
        {"name": "BK_FULL_Docker", "path": "\\", "state": "Disabled", "run_as": "ADMIN",
         "actions": "powershell.exe -File C:\\Scripts\\Backup-Db.ps1 -Type Full",
         "last_run": "2026-11-29T00:00:00", "last_result": 0, "next_run": None},
        {"name": "GoogleUpdateTask", "path": "\\", "state": "Ready", "run_as": "SYSTEM",
         "actions": "C:\\Program Files\\Google\\Update\\GoogleUpdate.exe /c",
         "last_run": None, "last_result": 267011, "next_run": None},
    ])

    def test_only_backup_tasks_are_kept_and_secrets_masked(self):
        tasks = parse_windows_tasks(self.PAYLOAD)
        self.assertEqual([task.name for task in tasks], ["BK_FULL_Docker", "BK_LOG_Docker"])
        log_task = tasks[1]
        self.assertNotIn("Tr0ub4dor", log_task.command)
        self.assertIn("-SqlPass ***", log_task.command)
        self.assertTrue(log_task.enabled and log_task.failed)
        self.assertEqual(log_task.last_run, dt.datetime(2026, 12, 4, 22, 55, 35))
        self.assertIn("0x800710E0", log_task.result_text)
        full_task = tasks[0]
        self.assertFalse(full_task.enabled)
        self.assertFalse(full_task.failed)
        self.assertEqual(full_task.result_text, "Thành công")
        self.assertIsNone(full_task.next_run)

    def test_edge_cases(self):
        self.assertEqual(parse_windows_tasks(""), [])
        self.assertEqual(parse_windows_tasks("[]"), [])
        self.assertEqual(len(parse_windows_tasks(self.PAYLOAD, only_backup=False)), 3)
        single = json.dumps({"name": "Nightly backup", "actions": "x.exe", "state": "Ready"})
        self.assertEqual(parse_windows_tasks("\ufeff" + single)[0].name, "Nightly backup")
        with self.assertRaises(ValueError):
            parse_windows_tasks("không phải json")


# ---------------------------------------------------------------------------
# Phiên kết nối giả lập: trả kết quả theo đoạn chữ nhận diện trong câu truy vấn
# ---------------------------------------------------------------------------

class FakeCursor:
    def __init__(self, session):
        self._session = session
        self._rows = []
        self.description = None

    def execute(self, statement, params=()):
        self._rows = list(self._session.rows_for(statement, params))
        self.description = [("column",)]

    def fetchmany(self, size):
        rows, self._rows = self._rows[:size], self._rows[size:]
        return rows

    def fetchall(self):
        rows, self._rows = self._rows, []
        return rows

    def close(self):
        pass


class FakeSqlSession:
    """Thay SqlServerSession: `responses` là danh sách (đoạn chữ trong câu SQL, kết quả hoặc ngoại lệ)."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.statements = []
        self.is_configured = True
        self.info = None

    def rows_for(self, statement, params=()):
        self.statements.append((statement, tuple(params)))
        for marker, result in self.responses:
            if marker in statement:
                if isinstance(result, BaseException):
                    raise result
                return result(statement, params) if callable(result) else result
        raise AssertionError(f"Câu truy vấn chưa được giả lập: {statement[:120]}")

    def query(self, statement, params=(), **_options):
        return list(self.rows_for(statement, params))

    @contextmanager
    def connect(self, **_options):
        session = self

        class Connection:
            def cursor(self):
                return FakeCursor(session)

        yield Connection()


JOB_ID = "11111111-2222-3333-4444-555555555555"
OTHER_JOB_ID = "AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE"


def standard_edition_responses(agent_status="Running", now=None):
    """Máy chủ bản Standard có Agent, một job sao lưu hằng đêm và một job không liên quan."""
    now = now or dt.datetime.now()
    last_full = now - dt.timedelta(hours=10)
    last_log = now - dt.timedelta(minutes=10)
    return [
        ("SERVERPROPERTY('MachineName')", [("SRV01", "SRV01", "Standard Edition (64-bit)", "15.0.4300.1",
                                           "RTM", 2, "DOMAIN\\dba", 1)]),
        ("sqlserver_start_time", [(now - dt.timedelta(days=9),)]),
        ("sys.dm_server_services", [
            ("SQL Server (MSSQLSERVER)", "Automatic", "Running", "NT Service\\MSSQLSERVER", None),
            ("SQL Server Agent (MSSQLSERVER)", "Automatic", agent_status,
             "NT Service\\SQLSERVERAGENT", None)]),
        ("FROM msdb.dbo.sysjobs AS j", [
            (JOB_ID, "Nightly backup", 1, "", "sa", "Database Maintenance"),
            (OTHER_JOB_ID, "syspolicy_purge_history", 1, "", "sa", "[Uncategorized (Local)]")]),
        ("FROM msdb.dbo.sysjobsteps", [
            (JOB_ID, 1, "Full", "TSQL", "master",
             "BACKUP DATABASE [Sales] TO DISK = N'E:\\bk\\sales.bak' WITH PASSWORD = 'bimat'"),
            (OTHER_JOB_ID, 1, "Purge", "TSQL", "msdb", "EXEC msdb.dbo.sp_syspolicy_purge_history")]),
        ("FROM msdb.dbo.sysjobschedules", [
            (JOB_ID, "Mỗi đêm", 1, 4, 1, 1, 0, 0, 0, 10000, 20261205, 10000)]),
        ("FROM msdb.dbo.sysjobactivity", [(JOB_ID, now + dt.timedelta(hours=14), None, None)]),
        ("FROM msdb.dbo.sysjobservers", [
            (JOB_ID, 1, 20261204, 10000, 215, "The job succeeded."),
            (OTHER_JOB_ID, 5, 0, 0, 0, None)]),
        ("sysmaintplan_subplans", RuntimeError("Invalid object name 'msdb.dbo.sysmaintplan_subplans'")),
        ("FROM sys.databases\nWHERE name <> N'tempdb'", [
            ("Sales", "ONLINE", "FULL", now - dt.timedelta(days=500), 0),
            ("Archive", "ONLINE", "SIMPLE", now - dt.timedelta(days=500), 0),
            ("master", "ONLINE", "SIMPLE", now - dt.timedelta(days=900), 0)]),
        ("PERCENTILE_CONT", [("Sales", "D", 86400.0), ("Sales", "L", 900.0)]),
        ("COUNT(*) AS backup_count", [
            ("Sales", "D", "NT SERVICE\\SQLSERVERAGENT", 2, 30, last_full - dt.timedelta(days=29),
             last_full, 3.0e9, 3600, 3605),
            ("Sales", "L", "NT SERVICE\\SQLSERVERAGENT", 2, 2800, now - dt.timedelta(days=30),
             last_log, 5.0e8, 0, 86000)]),
        ("MAX(bs.backup_finish_date)", [("Sales", "D", last_full), ("Sales", "L", last_log),
                                        ("DaXoa", "D", now - dt.timedelta(days=300))]),
    ]


class BackupOverviewTests(unittest.TestCase):
    def test_agent_backup_is_detected(self):
        overview = monitor.load_backup_overview(FakeSqlSession(standard_edition_responses()), 30)
        self.assertTrue(overview.server.agent.available)
        self.assertTrue(overview.server.agent.running)
        self.assertEqual(overview.server.agent.severity, "ok")
        self.assertEqual([job.name for job in overview.jobs],
                         ["Nightly backup", "syspolicy_purge_history"])     # job sao lưu xếp trước

        backup_job = overview.backup_jobs[0]
        self.assertEqual(backup_job.targets, ["Sales"])
        self.assertTrue(backup_job.scheduled)
        self.assertEqual(backup_job.schedule_text, "Hằng ngày lúc 01:00")
        self.assertEqual((backup_job.last_outcome, backup_job.last_duration), ("Thành công", "0:02:15"))
        self.assertEqual(backup_job.last_run, dt.datetime(2026, 12, 4, 1, 0, 0))
        self.assertNotIn("bimat", backup_job.steps[0].command)              # mật khẩu trong lệnh bị che
        self.assertEqual(overview.jobs[1].last_outcome, "Chưa chạy")

        by_name = {item.name: item for item in overview.databases}
        self.assertEqual(set(by_name), {"Sales", "Archive", "master"})      # bỏ lịch sử của CSDL đã xóa
        self.assertEqual(by_name["Sales"].automatic, "agent")
        self.assertEqual(by_name["Sales"].severity, "ok")
        self.assertIn("LOG ~15 phút/lần", by_name["Sales"].automatic_text)
        self.assertEqual(by_name["Archive"].automatic, "none")
        self.assertEqual(by_name["Archive"].severity, "critical")
        self.assertEqual(by_name["master"].severity, "warning")

        summary = "\n".join(overview.summary_lines())
        self.assertIn("ĐANG CHẠY", summary)
        self.assertIn("1/3 CSDL đang được sao lưu tự động (qua Agent: 1", summary)
        self.assertIn("Archive", summary)

    def test_stopped_agent_means_jobs_do_not_protect_anything(self):
        overview = monitor.load_backup_overview(
            FakeSqlSession(standard_edition_responses(agent_status="Stopped")), 30)
        self.assertFalse(overview.server.agent.running)
        self.assertEqual(overview.server.agent.severity, "critical")
        sales = next(item for item in overview.databases if item.name == "Sales")
        self.assertEqual(sales.agent_jobs, [])                  # Agent dừng: job không được tính là đang bảo vệ
        self.assertEqual(sales.automatic, "scheduled")          # nhưng lịch sử vẫn cho thấy đang đều đặn
        self.assertIn("ĐANG DỪNG", "\n".join(overview.summary_lines()))

    def test_express_edition_has_no_agent(self):
        now = dt.datetime.now()
        responses = [
            ("SERVERPROPERTY('MachineName')", [("PC\\SQLEXPRESS", "PC", "Express Edition (64-bit)",
                                               "16.0.1000.6", "RTM", 4, "PC\\user", 1)]),
            ("sqlserver_start_time", RuntimeError("VIEW SERVER STATE permission was denied")),
            ("sys.dm_server_services", RuntimeError("VIEW SERVER STATE permission was denied")),
            ("FROM sys.databases\nWHERE name <> N'tempdb'", [("App", "ONLINE", "SIMPLE", now, 0)]),
            ("PERCENTILE_CONT", RuntimeError("Incorrect syntax near 'WITHIN'")),     # SQL Server cũ
            ("COUNT(*) AS backup_count", []),
            ("MAX(bs.backup_finish_date)", RuntimeError("SELECT permission was denied on backupset")),
        ]
        session = FakeSqlSession(responses)
        overview = monitor.load_backup_overview(session, 30)
        self.assertFalse(overview.server.agent.available)
        self.assertIn("Express", overview.server.agent.summary)
        self.assertEqual(overview.jobs, [])
        self.assertFalse(any("sysjobs" in statement for statement, _params in session.statements))
        # Thiếu quyền ở một phần không làm hỏng cả trang: có ghi chú thay vì ném lỗi
        self.assertTrue(any("lịch sử sao lưu" in note for note in overview.notes))
        self.assertTrue(any("thời điểm khởi động" in note for note in overview.server.notes))

    def test_job_history(self):
        rows = [("Nightly backup", 0, "(Job outcome)", 0, 20261204, 10000, 130,
                 "The job failed. sqlcmd -P matkhau123"),
                ("Nightly backup", 1, "Full", 1, 20261203, 10000, 215, "Executed as user: x")]
        session = FakeSqlSession([("FROM msdb.dbo.sysjobhistory", rows)])
        runs = monitor.load_job_history(session, days=7, limit=50, only_failed=True, job_name="Nightly backup")
        statement, params = session.statements[0]
        self.assertIn("TOP (50)", statement)
        self.assertIn("h.run_status IN (0, 3)", statement)
        self.assertEqual(params[1], "Nightly backup")           # tên job đi qua tham số, không ghép chuỗi
        self.assertTrue(runs[0].failed)
        self.assertEqual((runs[0].status, runs[0].duration), ("Thất bại", "0:01:30"))
        self.assertNotIn("matkhau123", runs[0].message)
        self.assertFalse(runs[1].failed)


class ErrorLogTests(unittest.TestCase):
    def test_statement_is_built_safely_and_results_merged(self):
        base = dt.datetime(2026, 12, 4, 10, 0, 0)

        def rows(statement, _params):
            if "N'Login failed'" in statement:
                return [(base, "Logon", "Login failed for user 'sa'. Reason: Password did not match")]
            return [(base + dt.timedelta(minutes=5), "Backup", "BACKUP failed to complete the command "
                                                             "BACKUP LOG Docker."),
                    (base, "Logon", "Login failed for user 'sa'. Reason: Password did not match")]

        session = FakeSqlSession([("xp_readerrorlog", rows)])
        entries, truncated = monitor.read_error_log(
            session, archive=2, any_of=["Login failed", "O'Brien"], contains="sa",
            since=dt.datetime(2026, 12, 1), limit=100)
        self.assertFalse(truncated)
        self.assertEqual(len(entries), 2)                       # dòng trùng giữa hai lượt tìm chỉ giữ một
        self.assertEqual([entry.level for entry in entries], ["critical", "warning"])     # mới nhất trước
        first_statement = session.statements[0][0]
        self.assertIn("EXEC sys.xp_readerrorlog 2, 1, N'Login failed', N'sa', N'2026-12-01T00:00:00', NULL",
                      first_statement)
        self.assertIn("N'O''Brien'", session.statements[1][0])  # dấu nháy được thoát, không chèn được SQL

    def test_limit_and_agent_log(self):
        many = [(dt.datetime(2026, 12, 4, 10, 0, 0), 1, f"dòng {index}") for index in range(30)]
        session = FakeSqlSession([("xp_readerrorlog", many)])
        entries, truncated = monitor.read_error_log(session, agent=True, limit=10)
        self.assertEqual(len(entries), 10)
        self.assertTrue(truncated)
        self.assertIn("xp_readerrorlog 0, 2,", session.statements[0][0])
        self.assertEqual((entries[0].source, entries[0].level), ("Lỗi", "critical"))

    def test_failed_backups_are_extracted(self):
        when = dt.datetime.now() - dt.timedelta(hours=3)
        rows = [(when, "Backup", "BACKUP failed to complete the command BACKUP LOG Docker. Check the "
                                 "backup application log for detailed messages."),
                (when, "Backup", "BACKUP failed to complete the command BACKUP DATABASE WITH DIFFERENTIAL "
                                 "[My DB]. Check the backup application log."),
                (when, "spid5", "Some other line mentioning BACKUP failed elsewhere")]
        calls = []

        def respond(statement, _params):
            calls.append(statement)
            if "xp_readerrorlog 0," in statement:
                return rows
            raise RuntimeError("xp_readerrorlog() returned error 2")

        failures = monitor.load_failed_backups(FakeSqlSession([("xp_readerrorlog", respond)]), days=7)
        self.assertEqual([(item.database, item.backup_type) for item in failures],
                         [("Docker", "LOG"), ("My DB", "DIFF")])
        self.assertEqual(len(calls), 2)                         # dừng ở tệp lưu trữ đầu tiên không đọc được


class DashboardDataTests(unittest.TestCase):
    def test_structure_matches_what_the_dashboard_draws(self):
        today = dt.date.today()
        daily = [(today, "L", 40, 4.0e6), (today, "D", 1, 2.0e9),
                 (today - dt.timedelta(days=1), "L", 96, 9.0e6),
                 (today - dt.timedelta(days=15), "D", 1, 2.0e9)]
        recent = [(dt.datetime.now() - dt.timedelta(minutes=5), "Sales", "L", 0, 87000.0),
                  (dt.datetime.now() - dt.timedelta(hours=9), "Sales", "D", 1, 2.0e9)]
        session = FakeSqlSession([
            ("GROUP BY CAST(bs.backup_finish_date AS date)", daily),
            ("DATEADD(HOUR, -24", [("L", 40), ("D", 1)]),
            ("SELECT TOP (?) bs.backup_finish_date", recent),
            ("xp_readerrorlog", RuntimeError("The EXECUTE permission was denied (229)")),
            ("SELECT COUNT(*) FROM sys.databases", [(7,)]),
        ])
        data = monitor.load_dashboard_data(session, days=12, recent=18)
        self.assertEqual(len(data["bar_series"]), 12)
        self.assertEqual(len(data["line_series"]), 12)
        self.assertEqual(len(data["x_labels"]), 12)
        self.assertEqual(data["bar_series"][-2:], [96, 41])
        self.assertEqual(data["x_labels"][-1], today.strftime("%d/%m"))
        self.assertEqual(dict(data["pie"]), {"FULL": 1, "DIFF": 0, "LOG": 40})
        self.assertEqual(data["cards"]["databases"], 7)
        self.assertEqual(data["cards"]["backups_24h"], 41)
        self.assertEqual(data["cards"]["failures_7d"], "?")     # không được đọc nhật ký lỗi -> không đoán bừa
        self.assertTrue(data["notes"])
        self.assertEqual(data["recent_jobs"][0]["type"], "LOG")
        self.assertEqual(data["recent_jobs"][1]["type"], "FULL (copy)")
        for key in ("cards", "bar_series", "line_series", "recent_jobs"):
            self.assertIn(key, data)


if __name__ == "__main__":
    unittest.main()
