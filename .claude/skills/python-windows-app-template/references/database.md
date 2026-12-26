# Nghiệp vụ mới và bảng CSDL mới

Đọc tệp này khi chức năng cần bảng, procedure hoặc mã lỗi mới.
**Claude tự thiết kế và tạo bảng/procedure cho nghiệp vụ mới, không cần hỏi**, miễn là tuân thủ
các quy tắc dưới đây (đặc biệt: không đụng vào đối tượng có sẵn và không xung đột tên).

## 1. Đối tượng CÓ SẴN của mẫu – không tạo trùng, không ALTER/DROP

| Loại | Tên |
| --- | --- |
| Bảng | `dbo.Users`, `dbo.UserProfiles`, `dbo.AuthSessions`, `dbo.AuthSessionActivity` (nhịp hoạt động của phiên, script `07_`), `dbo.UserOTP`, `dbo.UserExternalLogin`, `dbo.UserNotifications` (thông báo của chuông, giữ 30 ngày, script `08_`) |
| Procedure | `dbo.usp_User_*` (Get, List, RegisterLocal, LoginExternal, UpdateProfile, Delete, LinkExternal, UnlinkExternal, Activate, Deactivate, SetStatus, ChangeEmail, GetLocalCredentials, RecordLocalLogin, SetPassword), `dbo.usp_UpdateLastLoginAt`, `dbo.usp_BackupDatabase` (trong `master`), `dbo.usp_Chatbot_ResolveSession` (tùy chọn, `41_`) |
| Index | `IX_AuthSession_UserActive`, `IX_AuthSession_Expiry`, `IX_AuthSession_Revoked`, `IX_UserNotifications_CreatedAt`; tên dành riêng (mẫu đã bỏ vì trùng UQ/PK, CSDL cũ có thể còn): `UX_Users_Email`, `UX_ExternalLogin_Provider_ProviderUserId` |
| Ràng buộc | `PK_/FK_/UQ_/DF_/CK_` của các bảng trên (danh sách đầy đủ trong `scripts/check_sql_conflicts.py`) |
| Mã lỗi THROW | 50001–50004 (backup), 51100–51118, 51300, 52000–52001 (Chatbot) – **dải 50000–52099 dành cho mẫu** |
| Applock | `UserManagement.Write` |
| Tài khoản SQL mẫu | `ducquanapp_login`, cả LOGIN lẫn USER (chỉ là ví dụ trong `docs/database/`) |
| Script gốc | `docs/database/NN_*.sql` – tạo các đối tượng trên; `check_sql_conflicts.py` đọc cả thư mục này |

Cột liên kết người dùng: `UserId VARCHAR(16)` (khóa chính của `dbo.Users`).

"Không ALTER/DROP" gồm cả: `TRUNCATE TABLE`, tạo/xóa chỉ mục trên các bảng trên (`CREATE INDEX ... ON dbo.Users`),
đổi tên (`sp_rename`) và sửa/xóa dữ liệu của chúng trong migration. `check_sql_conflicts.py` báo LỖI với
`ALTER`/`DROP`/`TRUNCATE` và `CREATE`/`DROP INDEX ... ON <bảng của mẫu>`; `sp_rename`, `UPDATE`/`DELETE` thì script
**không** nhận ra — tự soát. Cần thêm dữ liệu cho người dùng: tạo bảng riêng của module có khóa ngoại tới `dbo.Users`.
Thật sự cần đổi một đối tượng của mẫu (hiếm): dừng lại, nêu lý do và hỏi người dùng.

Hành vi cần biết của đối tượng có sẵn (đã sửa so với SQL gốc - `docs/database/README.md` mục 9):
- `usp_User_LoginExternal`: `@AccountEmail` **ngừng dùng** (procedure bỏ qua; chỉ còn khai báo để exe cũ không
  lỗi). Email tài khoản luôn lấy từ `@ProviderEmail` đã xác thực. Python (`PROCEDURES['external']`) không
  truyền tham số này - đừng thêm lại. Người dùng mới → `CREATED_PENDING`, `IsActivate = 0`.
- `usp_UpdateLastLoginAt`: chuẩn hóa email (trim + chữ thường; rỗng → không làm gì), chỉ cập nhật tài khoản
  `IsActivate = 1`. Luồng đăng nhập mới dùng `usp_User_RecordLocalLogin`.
- Tìm theo email dùng chỉ mục của ràng buộc `UQ_Users_Email`; tra liên kết ngoài dùng `PK_UserExternalLogin`.

## 2. Quy tắc đặt tên cho module mới

Mỗi nghiệp vụ là một **module** có tên tiếng Anh PascalCase, ví dụ `Inventory`, `Order`, `Timesheet`.
Tên module không được là `User`, `Auth`, `App` (của mẫu/hạ tầng).

| Đối tượng | Quy tắc | Ví dụ |
| --- | --- | --- |
| Bảng | `dbo.<Module><Thực thể số nhiều>` | `dbo.InventoryItems`, `dbo.InventoryTransactions` |
| Procedure | `dbo.usp_<Module>_<Hành động>` (bắt buộc schema `dbo` vì `_call` gọi `EXEC dbo.<tên>`) | `dbo.usp_Inventory_List` |
| Ràng buộc | `PK_<Bảng>`, `FK_<Bảng>_<BảngTham chiếu>`, `UQ_<Bảng>_<Cột>`, `DF_<Bảng>_<Cột>`, `CK_<Bảng>_<Quy tắc>` | `DF_InventoryItems_CreatedAt` |
| Index | `IX_<Bảng>_<Cột>`, `UX_` nếu unique. **Không** tạo index trùng cột với `PK_`/`UQ_` (ràng buộc đã tự có chỉ mục duy nhất) | `IX_InventoryTransactions_ItemId` |
| Mã lỗi | Mỗi module một khối 100 mã liên tiếp từ **52100** (52100–52199, 52200–52299…; 52000–52099 đã dùng cho Chatbot). Xem khối đã dùng: `check_sql_conflicts.py` in ra theo module | `52000` = ITEM_NOT_FOUND |
| Applock | `N'<Module>.Write'` | `N'Inventory.Write'` |
| Tệp migration | `assets/sql/migrations/NNN_<module>_<mô tả>.sql`, NNN tăng dần, không sửa tệp đã chạy ở môi trường thật – thêm tệp mới | `010_inventory_tables.sql` |

Mã dùng chung được tái sử dụng: `51101` (phân trang sai), `51102` (đang trong transaction ngoài),
`51103` (không lấy được applock), `59001` (chạy sai thứ tự migration), `59002` (xung đột khi migration).

Cột chuẩn của bảng nghiệp vụ: khóa chính `BIGINT IDENTITY` (hoặc mã nghiệp vụ `VARCHAR`),
`CreatedAt/UpdatedAt DATETIME2(7) DEFAULT SYSUTCDATETIME()` (giờ UTC), `CreatedBy/UpdatedBy VARCHAR(16) NULL`
lưu `UserId` **không đặt FK** (để xóa tài khoản không bị chặn). Chỉ đặt FK tới `dbo.Users` khi bản ghi
thực sự thuộc về người dùng; khi đó ghi rõ lựa chọn `ON DELETE` trong chú thích.
Dùng `NVARCHAR` cho chữ tiếng Việt; tiền: `DECIMAL(18,2)`; số lượng: `DECIMAL(18,3)` hoặc `INT`.

## 3. Mẫu migration

### 3.1 `000_app_schema_migrations.sql` (tạo một lần cho mỗi app, trước mọi migration khác)
```sql
-- Bảng ghi nhận các migration đã chạy. Chạy lại nhiều lần không sao.
SET NOCOUNT ON;
IF OBJECT_ID(N'dbo.AppSchemaMigrations', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AppSchemaMigrations
    (
        MigrationId NVARCHAR(200) NOT NULL,
        AppliedAt DATETIME2(7) NOT NULL CONSTRAINT DF_AppSchemaMigrations_AppliedAt DEFAULT SYSUTCDATETIME(),
        AppliedBy NVARCHAR(128) NOT NULL CONSTRAINT DF_AppSchemaMigrations_AppliedBy DEFAULT SUSER_SNAME(),
        CONSTRAINT PK_AppSchemaMigrations PRIMARY KEY (MigrationId)
    );
END
```

### 3.2 Tệp tạo bảng – một batch, KHÔNG có `GO`
```sql
-- 010_inventory_tables.sql: bảng của module Inventory
SET NOCOUNT ON;
SET XACT_ABORT ON;
IF OBJECT_ID(N'dbo.AppSchemaMigrations', N'U') IS NULL
    THROW 59001, N'Chưa chạy 000_app_schema_migrations.sql.', 1;
IF EXISTS (SELECT 1 FROM dbo.AppSchemaMigrations WHERE MigrationId = N'010_inventory_tables')
BEGIN
    PRINT N'010_inventory_tables đã chạy trước đó - bỏ qua.';
    RETURN;
END
-- Chặn xung đột: tên đã có trong CSDL mà không do migration này tạo
IF OBJECT_ID(N'dbo.InventoryItems') IS NOT NULL
    THROW 59002, N'Xung đột: dbo.InventoryItems đã tồn tại.', 1;

BEGIN TRANSACTION;
CREATE TABLE dbo.InventoryItems
(
    ItemId BIGINT IDENTITY(1,1) NOT NULL,
    ItemCode VARCHAR(50) NOT NULL,
    ItemName NVARCHAR(200) NOT NULL,
    Quantity DECIMAL(18,3) NOT NULL CONSTRAINT DF_InventoryItems_Quantity DEFAULT (0),
    CreatedAt DATETIME2(7) NOT NULL CONSTRAINT DF_InventoryItems_CreatedAt DEFAULT SYSUTCDATETIME(),
    UpdatedAt DATETIME2(7) NOT NULL CONSTRAINT DF_InventoryItems_UpdatedAt DEFAULT SYSUTCDATETIME(),
    CreatedBy VARCHAR(16) NULL,     -- UserId, không đặt FK
    UpdatedBy VARCHAR(16) NULL,
    CONSTRAINT PK_InventoryItems PRIMARY KEY (ItemId),
    CONSTRAINT UQ_InventoryItems_ItemCode UNIQUE (ItemCode),
    CONSTRAINT CK_InventoryItems_Quantity CHECK (Quantity >= 0)
);
CREATE INDEX IX_InventoryItems_ItemName ON dbo.InventoryItems (ItemName);
INSERT dbo.AppSchemaMigrations (MigrationId) VALUES (N'010_inventory_tables');
COMMIT;
```
Đổi cấu trúc bảng sau này: tạo tệp mới (`020_inventory_add_unit.sql`) với `ALTER TABLE` có điều kiện
(`IF COL_LENGTH(N'dbo.InventoryItems', N'Unit') IS NULL ...`) và ghi nhận MigrationId tương tự.

### 3.3 Tệp procedure – mỗi procedure một batch
```sql
-- 011_inventory_procedures.sql
IF OBJECT_ID(N'dbo.InventoryItems', N'U') IS NULL
    THROW 59001, N'Chạy 010_inventory_tables.sql trước.', 1;
GO
CREATE OR ALTER PROCEDURE dbo.usp_Inventory_SetQuantity
    @ItemCode VARCHAR(50), @Quantity DECIMAL(18,3), @UpdatedBy VARCHAR(16)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT<>0 THROW 51102, N'Procedure cần kết nối không có transaction bao ngoài.', 1;
    IF @Quantity IS NULL OR @Quantity < 0 THROW 52101, N'Số lượng không hợp lệ.', 1;
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @Lock INT;
        EXEC @Lock = sys.sp_getapplock @Resource=N'Inventory.Write', @LockMode=N'Exclusive',
             @LockOwner=N'Transaction', @LockTimeout=10000;
        IF @Lock < 0 THROW 51103, N'Không lấy được khóa cập nhật; thử lại.', 1;
        UPDATE dbo.InventoryItems
           SET Quantity=@Quantity, UpdatedAt=SYSUTCDATETIME(), UpdatedBy=@UpdatedBy
         WHERE ItemCode=LTRIM(RTRIM(@ItemCode));
        IF @@ROWCOUNT = 0 THROW 52100, N'Không tìm thấy mặt hàng.', 1;
        COMMIT;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;
        THROW;  -- giữ mã lỗi gốc để Python ánh xạ qua ERRORS
    END CATCH;
    SELECT ItemId, ItemCode, ItemName, Quantity, UpdatedAt FROM dbo.InventoryItems
     WHERE ItemCode=LTRIM(RTRIM(@ItemCode));
END;
GO
-- Cấp quyền tối thiểu cho tài khoản SQL của ứng dụng (thay tên tài khoản/role thật)
-- GRANT EXECUTE ON dbo.usp_Inventory_SetQuantity TO <app_user_hoặc_role>;
IF NOT EXISTS (SELECT 1 FROM dbo.AppSchemaMigrations WHERE MigrationId = N'011_inventory_procedures')
    INSERT dbo.AppSchemaMigrations (MigrationId) VALUES (N'011_inventory_procedures');
GO
```
Quy tắc procedure (giống mẫu): `SET NOCOUNT ON; SET XACT_ABORT ON;`, kiểm tra `@@TRANCOUNT`, ghi dữ liệu trong
`TRY/CATCH` + applock của module, **không tìm thấy thì THROW mã của module** (không trả rỗng),
kết thúc bằng `SELECT` kết quả. Đọc nhiều dòng: có phân trang `@PageNumber/@PageSize` (THROW 51101 nếu sai).

## 4. Phía Python

Trong `src/services/database_service.py`:
```python
PROCEDURES = {
    ...
    'inventory_set': ('usp_Inventory_SetQuantity', ('ItemCode', 'Quantity', 'UpdatedBy')),
}
ERRORS = {
    ...
    52100: ('ITEM_NOT_FOUND', 'Không tìm thấy mặt hàng.'),
    52101: ('INVALID_QUANTITY', 'Số lượng không hợp lệ.'),
    59001: ('MIGRATION_ORDER', 'CSDL chưa cài đủ script; liên hệ quản trị viên.'),
    59002: ('MIGRATION_CONFLICT', 'CSDL có đối tượng trùng tên; liên hệ quản trị viên.'),
}
```
Không dùng `_require_changed()` cho module mới (thông báo của nó nói về tài khoản) – để procedure THROW mã riêng.
Nghiệp vụ nhiều hàm: tách `src/services/<module>_service.py` với lớp nhận instance `MyDatabase` dùng chung và
gọi `database._call(...)` (thêm khóa vào `PROCEDURES`); không tạo kết nối/semaphore riêng.

## 5. Quy trình bắt buộc khi thêm bảng/procedure

1. Viết migration vào `assets/sql/migrations/` theo mục 3 (thiếu `000_...` thì tạo luôn).
2. Chạy `python "${CLAUDE_SKILL_DIR}/scripts/check_sql_conflicts.py"` ở thư mục gốc dự án → phải ra `OK`.
   Lỗi nào thì đổi tên/mã theo gợi ý, **không** sửa đối tượng của mẫu. Lỗi "sửa/xóa đối tượng có sẵn của mẫu":
   bỏ lệnh đó khỏi migration, chuyển sang bảng/procedure riêng của module.
3. Khai báo `PROCEDURES`, `ERRORS`, viết hàm service, thêm test (xem `references/testing.md`).
4. Trước khi chạy trên CSDL thật: `check_sql_conflicts.py --live-check > live_check.sql`, chạy trong SSMS
   trên CSDL đích; không có dòng `XUNG ĐỘT` mới chạy migration theo thứ tự số:
   `sqlcmd -S <server> -d <db> -E -b -i assets\sql\migrations\010_inventory_tables.sql`
   (`-b`: dừng khi lỗi; dùng `-U/-P` thay `-E` nếu đăng nhập SQL). Chạy trên CSDL **thử nghiệm** trước.
5. Claude không tự chạy migration lên CSDL thật; chỉ chạy lên CSDL thử nghiệm khi người dùng đã cho biết
   tên CSDL thử nghiệm (tên kết thúc `_Test`) và đồng ý.
6. Ghi tóm tắt bảng/procedure mới vào README của app (mục CSDL).
