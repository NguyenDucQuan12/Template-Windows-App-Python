"""
Kiểm thử services/auth_adapter.py - đăng nhập bằng Google/Facebook (không cần SQL Server: CSDL giả lập).

Chạy:  python -m unittest tests.test_auth_adapter -v
"""
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from services.auth_adapter import (AccountInactive, AccountLinkRequired, AccountPendingApproval,
                                   BackendUnavailable, DatabaseAuthAdapter, InvalidCredentials)

EMAIL = "lan@example.com"
GOOGLE_ID = "google-sub-0001"
FACEBOOK_ID = "facebook-id-0002"


def ok(data=None, **extra):
    result = {"success": True, "code": "OK", "message": "Thành công.", "data": data or [],
              "columns": [], "records": [], "result_sets": []}
    result.update(extra)
    return result


def link_row(provider, identifier, result_code="LOGIN_ALLOWED", active=True):
    """Một dòng kết quả của usp_User_LoginExternal (10 cột, đúng thứ tự procedure trả về)."""
    return (result_code, "U001", "lan", EMAIL, "Nguyễn Thị Lan", "User", active, provider, identifier, 3)


class FakeDatabase:
    """Giả lập các hàm của MyDatabase mà DatabaseAuthAdapter gọi khi đăng nhập ngoài."""

    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def resolve_or_register_external_user(self, **kwargs):
        self.calls.append(("resolve", kwargs))
        return ok(list(self.rows))

    def create_session_by_email(self, **kwargs):
        self.calls.append(("create_session", kwargs))
        return ok(token="token-moi")

    def get_user_by_session(self, token):
        self.calls.append(("get_user_by_session", token))
        expires = datetime.now(timezone.utc) + timedelta(days=1)
        return ok([("lan", EMAIL, True, "User", None, expires)])

    def revoke_session(self, token):
        self.calls.append(("revoke_session", token))
        return ok()

    def send_notification(self, title, body="", **options):
        self.calls.append(("send_notification", title, options))
        return ok([(1,)])


def google_info(**overrides):
    info = {"sub": GOOGLE_ID, "email": EMAIL, "email_verified": True, "name": "Nguyễn Thị Lan"}
    info.update(overrides)
    return info


class OAuthLoginTests(unittest.TestCase):
    def login(self, rows, provider="google", info=None):
        database = FakeDatabase(rows)
        adapter = DatabaseAuthAdapter(database)
        if info is None:
            info = google_info() if provider == "google" else {"id": FACEBOOK_ID, "email": EMAIL, "name": "Lan"}
        return adapter.oauth_login(provider, info, remember=False), database

    def test_linked_account_logs_in(self):
        session, database = self.login([link_row("google", GOOGLE_ID)])
        self.assertEqual((session.email, session.permission, session.provider, session.token),
                         (EMAIL, "User", "google", "token-moi"))
        create = next(kwargs for name, kwargs in database.calls if name == "create_session")
        self.assertEqual(create["expected_auth_version"], 3)

    def test_account_linked_to_google_and_facebook_can_use_either(self):
        """Bản cũ của procedure trả mỗi liên kết một dòng: phải chọn đúng dòng của nhà cung cấp đang đăng nhập."""
        rows = [link_row("facebook", FACEBOOK_ID), link_row("google", GOOGLE_ID)]
        session, _database = self.login(rows, "google")
        self.assertEqual((session.email, session.provider), (EMAIL, "google"))
        session, _database = self.login(rows, "facebook")
        self.assertEqual((session.email, session.provider), (EMAIL, "facebook"))

    def test_provider_name_from_database_is_compared_without_case(self):
        session, _database = self.login([link_row("Google", GOOGLE_ID)])
        self.assertEqual(session.email, EMAIL)

    def test_rows_of_other_links_only_are_rejected(self):
        with self.assertRaises(BackendUnavailable):
            self.login([link_row("facebook", FACEBOOK_ID), link_row("google", "google-sub-khac")])
        with self.assertRaises(InvalidCredentials):
            self.login([link_row("google", "google-sub-khac")])

    def test_empty_or_malformed_result_is_rejected(self):
        with self.assertRaises(BackendUnavailable):
            self.login([])
        with self.assertRaises(BackendUnavailable):
            self.login([("LOGIN_ALLOWED", "U001"), ("LOGIN_ALLOWED", "U001")])

    def test_states_decided_by_the_database(self):
        empty = (None,) * 9
        with self.assertRaises(AccountLinkRequired):
            self.login([("LINK_REQUIRED",) + empty])
        with self.assertRaises(AccountPendingApproval):
            self.login([link_row("google", GOOGLE_ID, "CREATED_PENDING", active=False)])
        with self.assertRaises(AccountInactive):
            self.login([("ACCOUNT_INACTIVE",) + empty])
        with self.assertRaises(AccountInactive):
            self.login([link_row("google", GOOGLE_ID, active=False)])
        with self.assertRaises(BackendUnavailable):
            self.login([("TRANG_THAI_LA",) + empty])

    def test_admins_are_notified_about_a_new_account_waiting_for_activation(self):
        database = FakeDatabase([link_row("google", GOOGLE_ID, "CREATED_PENDING", active=False)])
        with self.assertRaises(AccountPendingApproval):
            DatabaseAuthAdapter(database).oauth_login("google", google_info(), remember=False)
        sent = [call for call in database.calls if call[0] == "send_notification"]
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][1], "Tài khoản mới chờ kích hoạt")
        self.assertEqual((sent[0][2]["permission"], sent[0][2]["source_id"]), ("Admin", "account.pending.U001"))

    def test_other_login_results_notify_nobody(self):
        _session, database = self.login([link_row("google", GOOGLE_ID)])
        self.assertNotIn("send_notification", [call[0] for call in database.calls])

    def test_provider_data_is_validated_before_touching_the_database(self):
        for provider, info in (("github", google_info()), ("google", "không phải dict"),
                               ("google", google_info(sub="")), ("google", google_info(email="")),
                               ("google", google_info(email_verified=False))):
            database = FakeDatabase([link_row("google", GOOGLE_ID)])
            with self.assertRaises(InvalidCredentials):
                DatabaseAuthAdapter(database).oauth_login(provider, info, remember=False)
            self.assertEqual(database.calls, [], "dữ liệu sai thì không gọi CSDL")

    def test_missing_database_is_reported(self):
        with self.assertRaises(BackendUnavailable):
            DatabaseAuthAdapter(None).oauth_login("google", google_info(), remember=False)


if __name__ == "__main__":
    unittest.main()
