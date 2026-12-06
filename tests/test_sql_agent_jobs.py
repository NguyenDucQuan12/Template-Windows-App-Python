"""
Kiểm thử tạo job sao lưu SQL Server Agent (services/sql_agent_jobs.py) với phiên kết nối GIẢ LẬP -
không cần SQL Server, không tạo job thật.

Chạy:  python -m unittest tests.test_sql_agent_jobs -v
"""
import os
import sys
import unittest
from contextlib import contextmanager

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from services import sql_agent_jobs
from services.sql_agent_jobs import (
    AgentSchedule,
    backup_step_command,
    create_backup_jobs,
    cron_to_agent_schedule,
    delete_backup_jobs,
    job_names,
)


class ScheduleTranslationTests(unittest.TestCase):
    def test_default_schedules_of_the_backup_page(self):
        full = cron_to_agent_schedule("0 0 * * 0")          # Chủ nhật 00:00
        self.assertEqual((full.freq_type, full.freq_interval, full.start_time), (8, 1, 0))
        self.assertEqual(full.description, "Hằng tuần vào Chủ nhật lúc 00:00")

        diff = cron_to_agent_schedule("30 0 * * 1-6")       # Thứ 2..Thứ 7 00:30
        self.assertEqual((diff.freq_type, diff.freq_interval, diff.start_time), (8, 126, 3000))

        log = cron_to_agent_schedule("*/15 * * * *")        # mỗi 15 phút
        self.assertEqual((log.freq_type, log.subday_type, log.subday_interval), (4, 4, 15))
        self.assertEqual(log.description, "Hằng ngày, mỗi 15 phút từ 00:00")

    def test_daily_monthly_and_invalid(self):
        daily = cron_to_agent_schedule("45 23 * * *")
        self.assertEqual((daily.freq_type, daily.start_time), (4, 234500))
        monthly = cron_to_agent_schedule("0 2 15 * *")
        self.assertEqual((monthly.freq_type, monthly.freq_interval, monthly.start_time), (16, 15, 20000))
        for expression in ("", "0 */2 * * *", "0 2 1,15 * *"):
            with self.assertRaises(ValueError):
                cron_to_agent_schedule(expression)

    def test_job_names_and_step_command(self):
        self.assertEqual(job_names("Docker"),
                         {"FULL": "BK_FULL_Docker", "DIFF": "BK_DIFF_Docker", "LOG": "BK_LOG_Docker"})
        command = backup_step_command("O'Brien", "D:\\Backup", "FULL", 99)
        self.assertIn("@Database = N'O''Brien'", command)       # dấu nháy được thoát
        self.assertIn("@Stripes = 64", command)                 # bị giới hạn 1..64
        self.assertIn("@Verify = 1", command)                   # chỉ FULL được kiểm tra lại
        self.assertIn("@Verify = 0", backup_step_command("x", "D:\\B", "LOG", 1))
        with self.assertRaises(ValueError):
            backup_step_command("x", "D:\\B", "XYZ", 1)


class FakeCursor:
    """Ghi lại mọi lệnh; trả kết quả cho vài câu SELECT mà create_backup_jobs cần."""

    def __init__(self, session):
        self.session = session
        self.description = None
        self._row = None

    def execute(self, statement, params=()):
        self.session.statements.append((statement, tuple(params)))
        if self.session.fail_on and self.session.fail_on in statement:
            raise RuntimeError("lỗi giả lập")
        if "SUSER_SNAME(0x01)" in statement:
            self._row = ("sa",)
        elif "FROM msdb.dbo.sysjobs WHERE name" in statement:
            self._row = (1 if params[0] in self.session.existing else 0,)
        else:
            self._row = None
        self.description = [("c",)] if self._row else None

    def fetchone(self):
        return self._row

    def fetchall(self):
        return [self._row] if self._row else []

    def nextset(self):
        return False

    def close(self):
        pass


class FakeSession:
    """Thay SqlServerSession: không kết nối thật."""

    def __init__(self, recovery="FULL", existing=(), fail_on=None):
        self.recovery = recovery
        self.existing = set(existing)
        self.fail_on = fail_on
        self.statements = []
        self.executed = []          # sql.execute(...) ngoài giao dịch
        self.committed = self.rolled_back = False

    def query(self, statement, params=(), **_options):
        self.statements.append((statement, tuple(params)))
        if "DATABASEPROPERTYEX" in statement:
            return [(self.recovery,)]
        if "FROM msdb.dbo.sysjobs WHERE name" in statement:
            return [(1 if params[0] in self.existing else 0,)]
        return []

    def execute(self, statement, params=(), **options):
        self.executed.append((statement, tuple(params), options.get("database")))

    @contextmanager
    def connect(self, **_options):
        session = self

        class Connection:
            def cursor(self):
                return FakeCursor(session)

            def commit(self):
                session.committed = True

            def rollback(self):
                session.rolled_back = True

        yield Connection()


def schedules():
    return {"FULL": cron_to_agent_schedule("0 0 * * 0"), "DIFF": cron_to_agent_schedule("30 0 * * 1-6"),
            "LOG": cron_to_agent_schedule("*/15 * * * *")}


class JobCreationTests(unittest.TestCase):
    def test_creates_three_jobs_in_one_transaction(self):
        session = FakeSession(existing={"BK_FULL_Docker"})
        result = create_backup_jobs(session, "Docker", "D:\\Backup", 2, schedules())
        self.assertEqual(result.created, ["BK_FULL_Docker", "BK_DIFF_Docker", "BK_LOG_Docker"])
        self.assertEqual(result.skipped, {})
        self.assertTrue(session.committed)
        self.assertFalse(session.rolled_back)
        # Thủ tục sao lưu được tạo trong master trước
        self.assertIn("CREATE OR ALTER PROCEDURE dbo.usp_BackupDatabase", session.executed[0][0])
        self.assertEqual(session.executed[0][2], "master")

        statements = [statement for statement, _params in session.statements]
        # Job cũ cùng tên bị xóa trước khi tạo lại; 3 job x (job + bước + lịch + máy chủ)
        self.assertEqual(sum("sp_delete_job" in s for s in statements), 1)
        for procedure in ("sp_add_job ", "sp_add_jobstep", "sp_add_jobschedule", "sp_add_jobserver"):
            self.assertEqual(sum(procedure in s for s in statements), 3, procedure)
        # Tham số lịch đúng với CRON
        schedule_params = [params for statement, params in session.statements if "sp_add_jobschedule" in statement]
        self.assertEqual(schedule_params[2][2:], (4, 1, 4, 15, 0, 0))     # LOG: hằng ngày, mỗi 15 phút
        # Lệnh của bước job dùng đúng CSDL, thư mục, số tệp
        step_params = [params for statement, params in session.statements if "sp_add_jobstep" in statement]
        self.assertIn("@BasePath = N'D:\\Backup'", step_params[0][1])
        self.assertIn("@Stripes = 2", step_params[0][1])

    def test_log_job_is_skipped_for_simple_recovery(self):
        session = FakeSession(recovery="SIMPLE", existing={"BK_LOG_Docker"})
        result = create_backup_jobs(session, "Docker", "D:\\Backup", 1, schedules())
        self.assertEqual(result.created, ["BK_FULL_Docker", "BK_DIFF_Docker"])
        self.assertIn("BK_LOG_Docker", result.skipped)
        # Job LOG cũ (không còn chạy được) bị xóa
        deletes = [params for statement, params in session.statements if "sp_delete_job" in statement]
        self.assertEqual(deletes, [("BK_LOG_Docker",)])

    def test_error_rolls_back_everything(self):
        session = FakeSession(fail_on="sp_add_jobschedule")
        with self.assertRaises(RuntimeError):
            create_backup_jobs(session, "Docker", "D:\\Backup", 1, schedules())
        self.assertTrue(session.rolled_back)
        self.assertFalse(session.committed)

    def test_missing_database(self):
        session = FakeSession(recovery=None)
        with self.assertRaises(ValueError):
            create_backup_jobs(session, "KhongCo", "D:\\Backup", 1, schedules())
        self.assertEqual(session.executed, [])      # chưa tạo gì

    def test_delete_only_existing_jobs(self):
        session = FakeSession(existing={"BK_FULL_Docker", "BK_LOG_Docker"})
        self.assertEqual(delete_backup_jobs(session, "Docker"), ["BK_FULL_Docker", "BK_LOG_Docker"])
        self.assertEqual(len(session.executed), 2)

    def test_schedule_dataclass_defaults(self):
        self.assertEqual(AgentSchedule(4, 1).description, "Hằng ngày lúc 00:00")
        self.assertTrue(sql_agent_jobs.BACKUP_PROCEDURE_SQL.strip().startswith("CREATE OR ALTER PROCEDURE"))


if __name__ == "__main__":
    unittest.main()
