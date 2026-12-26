#!/usr/bin/env python3
"""
Kiểm tra các script SQL MỚI (migration) không xung đột với bảng/procedure/ràng buộc/mã lỗi có sẵn.

Chạy ở thư mục gốc dự án:
    python check_sql_conflicts.py                     # kiểm tra assets/sql/migrations/*.sql
    python check_sql_conflicts.py --live-check        # in câu SQL để kiểm tra trên CSDL thật trước khi chạy
    python check_sql_conflicts.py --dump-baseline     # (khi cập nhật skill) in danh sách đối tượng có sẵn
                                                      #  của dự án mẫu, lấy từ README.md + *.sql + *.py

Mã thoát: 0 = không có lỗi, 1 = có xung đột (danh sách in ra kèm cách sửa).

So sánh với:
  1. BASELINE bên dưới: mọi đối tượng CSDL của dự án mẫu (commit ghi trong SKILL.md).
  2. Các tệp .sql / .py khác trong dự án (ngoài thư mục migration).
  3. Giữa các tệp migration với nhau (trùng tên bảng, trùng ràng buộc, trùng mã lỗi giữa các module).
Ngoài ra báo lỗi khi migration sửa/xóa một bảng, procedure... có sẵn của mẫu (ALTER, DROP, TRUNCATE, tạo/xóa chỉ mục).
"""
import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

# ---------------------------------------------------------------------------
# Đối tượng có sẵn của dự án mẫu. Cập nhật bằng --dump-baseline khi mẫu thay đổi.
# ---------------------------------------------------------------------------
BASELINE = {
    "TABLE": {"dbo.users", "dbo.userprofiles", "dbo.authsessions", "dbo.authsessionactivity", "dbo.userotp",
              "dbo.userexternallogin", "dbo.usernotifications"},
    "PROCEDURE": {
        "dbo.usp_user_get", "dbo.usp_user_list", "dbo.usp_user_registerlocal", "dbo.usp_user_loginexternal",
        "dbo.usp_user_updateprofile", "dbo.usp_user_delete", "dbo.usp_user_linkexternal",
        "dbo.usp_user_unlinkexternal", "dbo.usp_user_activate", "dbo.usp_user_setstatus",
        "dbo.usp_user_changeemail", "dbo.usp_user_getlocalcredentials", "dbo.usp_user_recordlocallogin",
        "dbo.usp_user_setpassword", "dbo.usp_user_deactivate", "dbo.usp_updatelastloginat",
        "dbo.usp_backupdatabase", "dbo.usp_chatbot_resolvesession",
    },
    "VIEW": set(), "FUNCTION": set(), "TYPE": set(), "SCHEMA": set(), "TRIGGER": set(),
    # ux_users_email, ux_externallogin_provider_provideruserid: mẫu đã bỏ (trùng UQ/PK) nhưng CSDL cũ
    # chưa chạy lại 01/05 vẫn còn -> GIỮ trong danh sách (kể cả khi --dump-baseline không còn thấy).
    "INDEX": {"ux_users_email", "ix_authsession_useractive", "ix_authsession_expiry", "ix_authsession_revoked",
              "ux_externallogin_provider_provideruserid", "ix_usernotifications_createdat"},
    "CONSTRAINT": set(),          # điền bởi --dump-baseline (xem BASELINE_CONSTRAINTS)
    "CODES": set(),               # điền bởi --dump-baseline (xem BASELINE_CODES)
}
BASELINE_CONSTRAINTS = {
    "df_users_isactive", "df_users_privilege", "df_users_createdat", "df_users_updatedat", "df_users_authversion",
    "pk_users", "uq_users_email", "uq_email", "df_userprofiles_createdat", "df_userprofiles_updatedat",
    "pk_userprofiles", "fk_userprofiles_users", "pk_authsessions", "df_authsessions_createdat",
    "uq_authsessions_tokenhash", "fk_authsessions_users", "ck_authsessions_authversion", "ck_authsessions_expires",
    "df_userotp_attempts", "df_userotp_createdat", "pk_userotp", "fk_userotp_users", "ck_userotp_attempts",
    "ck_userotp_authversion", "ck_userotp_expires", "pk_userexternallogin", "fk_userexternallogin_users",
    "df_authsessionactivity_lastseenat", "pk_authsessionactivity", "fk_authsessionactivity_authsessions",
    "pk_usernotifications", "uq_usernotifications_source", "fk_usernotifications_users",
    "ck_usernotifications_severity", "df_usernotifications_body", "df_usernotifications_severity",
    "df_usernotifications_kind", "df_usernotifications_createdat",
}
# THROW trong SQL của mẫu + các mã khai báo trong ERRORS (database_service.py) + 50001-50004 của usp_BackupDatabase
# + 52000-52001 của usp_Chatbot_ResolveSession
BASELINE_CODES = {50001, 50002, 50003, 50004, 51100, 51101, 51102, 51103, 51104, 51105, 51106, 51107, 51108,
                  51109, 51110, 51111, 51112, 51113, 51115, 51116, 51117, 51118, 51300, 52000, 52001}
BASELINE["CONSTRAINT"] |= BASELINE_CONSTRAINTS
BASELINE["CODES"] |= BASELINE_CODES

# Mã dùng chung được phép tái sử dụng ở mọi module
SHARED_CODES = {
    51101,  # INVALID_PAGE - thông tin phân trang không hợp lệ
    51102,  # TRANSACTION_MODE - procedure không được chạy trong transaction bao ngoài
    51103,  # BUSY - không lấy được applock
    59001,  # MIGRATION_ORDER - chưa chạy migration phụ thuộc
    59002,  # MIGRATION_CONFLICT - đối tượng đã tồn tại nhưng migration chưa ghi nhận
}
# Dải mã của mẫu (50000-51999) và của Chatbot (52000-52099): module mới không dùng, bắt đầu từ 52100
TEMPLATE_CODE_RANGE = range(50000, 52100)
RESERVED_TABLE_PREFIXES = ("User", "Auth", "App")   # tiền tố của mẫu / hạ tầng
ALLOWED_NEW_INFRA = {"dbo.appschemamigrations", "pk_appschemamigrations",
                     "df_appschemamigrations_appliedat", "df_appschemamigrations_appliedby"}

IDENT = r"(?:\[[^\]]+\]|[A-Za-z_#@][\w@$#]*)"
NAME = rf"({IDENT}(?:\s*\.\s*{IDENT})?)"
PATTERNS = [
    ("TABLE", re.compile(rf"\bCREATE\s+TABLE\s+{NAME}", re.I)),
    ("PROCEDURE", re.compile(rf"\bCREATE\s+(?:OR\s+ALTER\s+)?PROC(?:EDURE)?\s+{NAME}", re.I)),
    ("VIEW", re.compile(rf"\bCREATE\s+(?:OR\s+ALTER\s+)?VIEW\s+{NAME}", re.I)),
    ("FUNCTION", re.compile(rf"\bCREATE\s+(?:OR\s+ALTER\s+)?FUNCTION\s+{NAME}", re.I)),
    ("TRIGGER", re.compile(rf"\bCREATE\s+(?:OR\s+ALTER\s+)?TRIGGER\s+{NAME}", re.I)),
    ("TYPE", re.compile(rf"\bCREATE\s+TYPE\s+{NAME}", re.I)),
    ("SCHEMA", re.compile(rf"\bCREATE\s+SCHEMA\s+({IDENT})", re.I)),
    ("INDEX", re.compile(rf"\bCREATE\s+(?:UNIQUE\s+)?(?:CLUSTERED\s+|NONCLUSTERED\s+)?INDEX\s+({IDENT})", re.I)),
    ("CONSTRAINT", re.compile(rf"\bCONSTRAINT\s+({IDENT})", re.I)),
]
# Sửa/xóa một đối tượng (để so với BASELINE: đối tượng của mẫu không được ALTER/DROP).
# Tên trong các lệnh này có thể kèm tên CSDL (CSDL.dbo.Users) nên nhận tới ba phần; norm() chỉ giữ hai phần cuối.
LONG_NAME = rf"({IDENT}(?:\s*\.\s*{IDENT}){{0,2}})"
MODIFY_RE = re.compile(
    rf"\b(ALTER|DROP|TRUNCATE)\s+(TABLE|PROC(?:EDURE)?|VIEW|FUNCTION|TRIGGER)\s+(?:IF\s+EXISTS\s+)?{LONG_NAME}", re.I)
NEXT_NAME_RE = re.compile(rf"\s*,\s*{LONG_NAME}")          # DROP nhận một danh sách: DROP TABLE dbo.A, dbo.B
# Tạo/xóa chỉ mục trên một bảng cũng là sửa bảng đó: CREATE [UNIQUE] [NONCLUSTERED] INDEX <tên> ON <bảng>
INDEX_ON_RE = re.compile(
    rf"\b(CREATE|DROP)\s+(?:UNIQUE\s+)?(?:CLUSTERED\s+|NONCLUSTERED\s+)?(?:COLUMNSTORE\s+)?INDEX\s+"
    rf"(?:IF\s+EXISTS\s+)?{IDENT}\s+ON\s+{LONG_NAME}", re.I)
THROW_RE = re.compile(r"\bTHROW\s+(\d{5})\s*,", re.I)
SQL_BLOCK_RE = re.compile(r"```\s*sql\s*\n(.*?)```", re.I | re.S)
PY_ERRORS_RE = re.compile(r"^\s*(\d{3,5})\s*:\s*\(", re.M)
SCHEMA_SCOPED = {"TABLE", "PROCEDURE", "VIEW", "FUNCTION", "TRIGGER", "TYPE"}


def strip_comments(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return re.sub(r"--[^\n]*", " ", sql)


def norm(kind: str, raw: str) -> str:
    parts = [p.strip().strip("[]") for p in raw.split(".")]
    if kind in SCHEMA_SCOPED:
        parts = parts[-2:]                      # bỏ tên CSDL đứng trước (CSDL.dbo.Users)
        if len(parts) == 1:
            parts = ["dbo"] + parts
        return ".".join(parts).lower()
    return parts[-1].lower()


def scan(sql: str):
    """Trả về (danh sách (kind, tên chuẩn hóa, tên gốc), tập mã lỗi THROW)."""
    sql = strip_comments(sql)
    found = []
    for kind, pattern in PATTERNS:
        for match in pattern.finditer(sql):
            raw = match.group(1)
            if raw.startswith(("#", "@")):      # bảng tạm / biến bảng
                continue
            found.append((kind, norm(kind, raw), raw.strip()))
    codes = {int(c) for c in THROW_RE.findall(sql)}
    return found, codes


def modifications(sql: str):
    """Các lệnh sửa/xóa đối tượng trong script: danh sách (lệnh, kind, tên chuẩn hóa, tên gốc).

    Nhận: ALTER/DROP TABLE|PROCEDURE|VIEW|FUNCTION|TRIGGER (DROP kèm cả danh sách tên), TRUNCATE TABLE, và
    CREATE/DROP INDEX ... ON <bảng> (tính là sửa bảng đó).
    """
    sql = strip_comments(sql)
    found = []

    def add(action, kind, raw):
        if not raw.startswith(("#", "@")):                      # bảng tạm / biến bảng
            found.append((action, kind, norm(kind, raw), raw.strip()))

    for match in MODIFY_RE.finditer(sql):
        action, kind = match.group(1).upper(), match.group(2).upper()
        if re.search(r"\bOR\s+$", sql[:match.start()]):       # CREATE OR ALTER ...: scan() đã xét
            continue
        kind = "PROCEDURE" if kind.startswith("PROC") else kind
        add(action, kind, match.group(3))
        position = match.end()
        while action == "DROP":                                 # các tên còn lại của DROP TABLE dbo.A, dbo.B
            more = NEXT_NAME_RE.match(sql, position)
            if more is None:
                break
            add(action, kind, more.group(1))
            position = more.end()
    for match in INDEX_ON_RE.finditer(sql):
        add(f"{match.group(1).upper()} INDEX ON", "TABLE", match.group(2))
    return found


def module_of(path: Path) -> str:
    """Tên module từ tên tệp NNN_<module>_<mô tả>.sql (vd 010_inventory_tables.sql -> inventory)."""
    parts = path.stem.split("_")
    return parts[1].lower() if len(parts) > 2 and parts[0].isdigit() else path.stem.lower()


def collect_sources(root: Path, migrations: Path, include_readme: bool):
    """Các nguồn SQL 'đã có' (ngoài thư mục migration)."""
    sources = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        # Xét đường dẫn TRONG dự án. So cả đường dẫn tuyệt đối thì dự án nằm dưới một thư mục tên ".claude"
        # (ví dụ git worktree) sẽ bị bỏ qua toàn bộ mà không có lời báo nào.
        parts = path.relative_to(root).parts
        if ".git" in parts or any(part.startswith(".venv") for part in parts):
            continue
        if migrations in path.parents or ".claude" in parts or "_claude_skill_setup" in parts:
            continue
        if path.suffix.lower() == ".sql":
            sources.append((path, path.read_text(encoding="utf-8", errors="replace")))
        elif path.suffix.lower() == ".py" and "tests" not in parts:
            text = path.read_text(encoding="utf-8", errors="replace")
            if re.search(r"\bCREATE\s+(TABLE|(OR\s+ALTER\s+)?PROC)", text, re.I):
                sources.append((path, text))
        elif include_readme and path.name.lower() == "readme.md":
            text = path.read_text(encoding="utf-8", errors="replace")
            sources.append((path, "\n".join(SQL_BLOCK_RE.findall(text))))
    return sources


def dump_baseline(root: Path) -> int:
    objects, codes = defaultdict(set), set()
    for _path, text in collect_sources(root, root / "__none__", include_readme=True):
        found, found_codes = scan(text)
        for kind, name, _raw in found:
            objects[kind].add(name)
        codes |= found_codes
    for kind in sorted(objects):
        print(f"{kind}: {sorted(objects[kind])}")
    print(f"CODES: {sorted(codes)}")
    print("Lưu ý: bỏ các tên nhận nhầm từ chú thích (vd 'dbo.phải'); thêm các mã chỉ có trong ERRORS.")
    print("\nChép các tập hợp trên vào BASELINE / BASELINE_CONSTRAINTS / BASELINE_CODES ở đầu script.")
    return 0


def live_check(migration_files) -> str:
    rows = []
    for path in migration_files:
        found, _ = scan(path.read_text(encoding="utf-8", errors="replace"))
        for kind, name, raw in found:
            if kind in ("INDEX", "SCHEMA", "TYPE") or name in ALLOWED_NEW_INFRA:
                continue
            clean = ".".join(part.strip().strip("[]") for part in raw.split("."))
            obj = clean if "." in clean else f"dbo.{clean}"
            rows.append(f"(N'{obj}', N'{kind}', N'{path.stem}')")
    if not rows:
        return "-- Không có đối tượng nào để kiểm tra."
    values = ",\n    ".join(sorted(set(rows)))
    return f"""-- Chạy trên CSDL đích TRƯỚC khi chạy migration. Dòng nào có Status = 'XUNG ĐỘT' thì dừng lại.
SET NOCOUNT ON;
IF OBJECT_ID(N'tempdb..#Objects') IS NOT NULL DROP TABLE #Objects;
CREATE TABLE #Objects (ObjectName NVARCHAR(400), Kind NVARCHAR(40), MigrationId NVARCHAR(200));
INSERT #Objects (ObjectName, Kind, MigrationId) VALUES
    {values};
IF OBJECT_ID(N'dbo.AppSchemaMigrations', N'U') IS NULL
    SELECT o.ObjectName, o.Kind, o.MigrationId, s.type_desc AS ExistingType,
           N'XUNG ĐỘT: đã tồn tại trước khi có bảng AppSchemaMigrations' AS Status
    FROM #Objects AS o JOIN sys.objects AS s ON s.object_id = OBJECT_ID(o.ObjectName);
ELSE
    -- Một đối tượng có thể nằm trong nhiều migration (tệp sau sửa bằng CREATE OR ALTER): chỉ cần MỘT trong
    -- các migration đó đã được ghi nhận thì đối tượng là do migration tạo ra.
    SELECT o.ObjectName, o.Kind, o.MigrationId, s.type_desc AS ExistingType,
           CASE WHEN EXISTS (SELECT 1 FROM #Objects AS o2
                             JOIN dbo.AppSchemaMigrations AS m ON m.MigrationId = o2.MigrationId
                             WHERE o2.ObjectName = o.ObjectName)
                THEN N'OK: do migration tạo'
                ELSE N'XUNG ĐỘT: đã tồn tại nhưng migration chưa ghi nhận' END AS Status
    FROM #Objects AS o
    JOIN sys.objects AS s ON s.object_id = OBJECT_ID(o.ObjectName);
DROP TABLE #Objects;
-- Không có dòng nào = chưa có đối tượng trùng tên: an toàn để chạy migration."""



def _utf8_console() -> None:
    """Console Windows mặc định cp1252/cp437: chuyển sang UTF-8 để in được tiếng Việt."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass

def main() -> int:
    _utf8_console()
    parser = argparse.ArgumentParser(description="Kiểm tra xung đột SQL của migration mới")
    parser.add_argument("--root", default=".", help="Thư mục gốc dự án")
    parser.add_argument("--migrations", default="assets/sql/migrations", help="Thư mục migration (tính từ root)")
    parser.add_argument("--live-check", action="store_true")
    parser.add_argument("--dump-baseline", action="store_true")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if args.dump_baseline:
        return dump_baseline(root)
    migrations = (root / args.migrations).resolve()
    files = sorted(migrations.glob("*.sql")) if migrations.is_dir() else []
    if not files:
        print(f"Không có migration nào trong {migrations} - bỏ qua.")
        return 0
    if args.live_check:
        print(live_check(files))
        return 0

    errors, warnings = [], []
    existing = defaultdict(set)              # (kind, name) -> nơi định nghĩa (ngoài migration)
    existing_codes = defaultdict(set)
    for path, text in collect_sources(root, migrations, include_readme=False):
        found, codes = scan(text)
        rel = path.relative_to(root)
        for kind, name, _raw in found:
            existing[(kind, name)].add(str(rel))
        for code in codes:
            existing_codes[code].add(str(rel))

    defined = defaultdict(list)              # (kind, name) -> [tệp migration]
    code_modules = defaultdict(set)
    module_codes = defaultdict(set)
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        found, codes = scan(text)
        module = module_of(path)
        for kind, name, raw in found:
            defined[(kind, name)].append(path.name)
            if name in ALLOWED_NEW_INFRA:
                continue
            if name in BASELINE.get(kind, set()):
                errors.append(f"{path.name}: {kind} '{raw}' trùng với đối tượng có sẵn của mẫu -> đổi tên "
                              f"(thêm tiền tố module) và KHÔNG sửa đối tượng của mẫu.")
            elif (kind, name) in existing:
                errors.append(f"{path.name}: {kind} '{raw}' đã được định nghĩa ở "
                              f"{', '.join(sorted(existing[(kind, name)]))} -> đổi tên.")
            if kind == "TABLE":
                short = name.split(".")[-1]
                if any(short.startswith(p.lower()) for p in RESERVED_TABLE_PREFIXES):
                    warnings.append(f"{path.name}: bảng '{raw}' dùng tiền tố dành cho mẫu "
                                    f"({'/'.join(RESERVED_TABLE_PREFIXES)}) -> nên dùng tên module làm tiền tố.")
            if kind == "PROCEDURE":
                short = name.split(".")[-1]
                if not short.startswith("usp_"):
                    warnings.append(f"{path.name}: procedure '{raw}' nên đặt tên usp_<Module>_<Hành động>.")
                elif short.startswith("usp_user_"):
                    warnings.append(f"{path.name}: procedure '{raw}' dùng tiền tố usp_User_ của mẫu.")
        for action, kind, name, raw in modifications(text):
            if name in BASELINE.get(kind, set()) and name not in ALLOWED_NEW_INFRA:
                errors.append(f"{path.name}: {action} {kind} '{raw}' sửa/xóa đối tượng có sẵn của mẫu -> không được. "
                              f"Tạo bảng/procedure riêng của module (bảng mới tham chiếu bằng khóa ngoại).")
        if any(k == "TABLE" for k, _n, _r in found) and "AppSchemaMigrations" not in text:
            warnings.append(f"{path.name}: tạo bảng nhưng không ghi vào dbo.AppSchemaMigrations "
                            f"(xem mẫu migration trong references/database.md).")
        for code in codes:
            if code in SHARED_CODES:
                continue
            if code in TEMPLATE_CODE_RANGE or code in BASELINE["CODES"]:
                errors.append(f"{path.name}: mã lỗi {code} thuộc dải 50000-52099 của mẫu -> dùng khối mã của module "
                              f"(mỗi module một khối 100 mã, từ 52100).")
            elif code in existing_codes:
                errors.append(f"{path.name}: mã lỗi {code} đã dùng ở {', '.join(sorted(existing_codes[code]))}.")
            code_modules[code].add(module)
            module_codes[module].add(code)

    for (kind, name), where in defined.items():
        if len(where) > 1 and name not in ALLOWED_NEW_INFRA:
            message = f"{kind} '{name}' được định nghĩa ở nhiều tệp: {', '.join(where)}"
            if kind in ("PROCEDURE", "VIEW", "FUNCTION", "TRIGGER", "INDEX"):
                warnings.append(message + " (hợp lệ nếu tệp sau là bản sửa bằng CREATE OR ALTER).")
            else:
                errors.append(message)
    for code, modules in code_modules.items():
        if len(modules) > 1:
            errors.append(f"Mã lỗi {code} được dùng bởi nhiều module: {', '.join(sorted(modules))}.")

    service = root / "src" / "services" / "database_service.py"
    if service.exists():
        declared = {int(c) for c in PY_ERRORS_RE.findall(service.read_text(encoding="utf-8", errors="replace"))}
        missing = sorted(c for c in code_modules if c not in declared)
        if missing:
            warnings.append(f"Mã lỗi chưa khai báo trong ERRORS (src/services/database_service.py): {missing}")

    print(f"Đã kiểm tra {len(files)} tệp migration trong {migrations.relative_to(root)}")
    for module in sorted(module_codes):
        print(f"  module {module}: mã lỗi {sorted(module_codes[module])}")
    for warning in warnings:
        print(f"CẢNH BÁO: {warning}")
    for error in errors:
        print(f"LỖI: {error}")
    print("KẾT QUẢ: " + ("CÓ XUNG ĐỘT" if errors else "OK - không xung đột"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
