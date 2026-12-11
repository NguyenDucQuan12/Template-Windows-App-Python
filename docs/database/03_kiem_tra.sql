/* =============================================================================
   KIỂM TRA CSDL SAU KHI CÀI ĐẶT (chỉ đọc - không thay đổi dữ liệu)
   -----------------------------------------------------------------------------
   Chạy sau 01_cai_dat_csdl.sql để xác nhận: login, bảng, procedure, index, quyền của login
   phần mềm, và tài khoản quản trị. Gồm cả các truy vấn kiểm tra quyền ở README mục 2.7.5.
   Cách chạy: mở trong SSMS, bật Query > SQLCMD Mode, sửa PHẦN 0, bấm Execute (F5),
   xem lần lượt các bảng kết quả ở tab Results và tab Messages.
   ============================================================================= */

/* PHẦN 0: BIẾN (giống giá trị đã dùng ở 01_cai_dat_csdl.sql) */
:setvar DbName      "DucQuanApp"
:setvar AppLogin    "ducquan_user"
:setvar AdminEmail  "admin@example.com"
-- 1 = đóng vai login phần mềm (EXECUTE AS LOGIN) để thử gọi procedure; cần quyền sysadmin hoặc IMPERSONATE
:setvar TestAsAppLogin "1"
GO

SET NOEXEC OFF;
IF N'$(DbName)' = N'$' + N'(DbName)'
BEGIN
    RAISERROR(N'CHƯA BẬT SQLCMD MODE: chọn menu Query > SQLCMD Mode rồi chạy lại.', 16, 1);
    SET NOEXEC ON;
END
GO

/* ---- 1. Login trên máy chủ ------------------------------------------------- */
USE master;
GO
SELECT N'1. Login' AS KiemTra, sp.name AS LoginName, sp.type_desc, sp.is_disabled,
       sp.default_database_name, sl.is_policy_checked, sl.is_expiration_checked,
       CASE WHEN EXISTS (SELECT 1 FROM sys.server_permissions AS p
                         WHERE p.grantee_principal_id = sp.principal_id
                           AND p.permission_name = N'VIEW SERVER STATE' AND p.state IN ('G', 'W'))
            THEN 1 ELSE 0 END AS HasViewServerState
FROM sys.server_principals AS sp
LEFT JOIN sys.sql_logins AS sl ON sl.principal_id = sp.principal_id
WHERE sp.name = N'$(AppLogin)';
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'$(AppLogin)')
    PRINT N'THIẾU: login [$(AppLogin)] chưa tồn tại.';
IF DB_ID(N'$(DbName)') IS NULL
BEGIN
    RAISERROR(N'THIẾU: CSDL [$(DbName)] chưa tồn tại - dừng kiểm tra.', 16, 1);
    SET NOEXEC ON;
END
GO

/* ---- 2. Bảng và procedure của mẫu ------------------------------------------ */
USE [$(DbName)];
GO
SELECT N'2. Đối tượng' AS KiemTra, e.ObjectName, e.Kind,
       CASE WHEN OBJECT_ID(e.ObjectName) IS NULL THEN N'THIẾU' ELSE N'OK' END AS TrangThai,
       o.modify_date AS SuaLanCuoi
FROM (VALUES
    (N'dbo.Users', N'Bảng'),
    (N'dbo.UserProfiles', N'Bảng'),
    (N'dbo.AuthSessions', N'Bảng'),
    (N'dbo.UserOTP', N'Bảng'),
    (N'dbo.UserExternalLogin', N'Bảng'),
    (N'dbo.usp_User_Get', N'Procedure'),
    (N'dbo.usp_User_List', N'Procedure'),
    (N'dbo.usp_User_RegisterLocal', N'Procedure'),
    (N'dbo.usp_User_LoginExternal', N'Procedure'),
    (N'dbo.usp_User_UpdateProfile', N'Procedure'),
    (N'dbo.usp_User_Delete', N'Procedure'),
    (N'dbo.usp_User_LinkExternal', N'Procedure'),
    (N'dbo.usp_User_UnlinkExternal', N'Procedure'),
    (N'dbo.usp_User_Activate', N'Procedure'),
    (N'dbo.usp_User_SetStatus', N'Procedure'),
    (N'dbo.usp_User_ChangeEmail', N'Procedure'),
    (N'dbo.usp_User_GetLocalCredentials', N'Procedure'),
    (N'dbo.usp_User_RecordLocalLogin', N'Procedure'),
    (N'dbo.usp_User_SetPassword', N'Procedure'),
    (N'dbo.usp_User_Deactivate', N'Procedure'),
    (N'dbo.usp_UpdateLastLoginAt', N'Procedure')
) AS e(ObjectName, Kind)
LEFT JOIN sys.objects AS o ON o.object_id = OBJECT_ID(e.ObjectName)
ORDER BY TrangThai DESC, e.Kind, e.ObjectName;

SELECT N'2b. Index' AS KiemTra, OBJECT_NAME(i.object_id) AS TableName, i.name AS IndexName,
       i.type_desc, i.is_unique, i.has_filter, i.filter_definition
FROM sys.indexes AS i
WHERE OBJECT_NAME(i.object_id) IN (N'Users', N'UserProfiles', N'AuthSessions', N'UserOTP', N'UserExternalLogin')
  AND i.name IS NOT NULL
ORDER BY TableName, IndexName;

SELECT N'2c. Số dòng' AS KiemTra, t.name AS TableName, SUM(p.rows) AS SoDong
FROM sys.tables AS t
JOIN sys.partitions AS p ON p.object_id = t.object_id AND p.index_id IN (0, 1)
GROUP BY t.name
ORDER BY t.name;

IF OBJECT_ID(N'dbo.AppSchemaMigrations', N'U') IS NOT NULL
    EXEC (N'SELECT N''2d. Migration đã chạy'' AS KiemTra, MigrationId, AppliedAt, AppliedBy
            FROM dbo.AppSchemaMigrations ORDER BY MigrationId;');
GO

/* ---- 3. Quyền của user [$(AppLogin)] trong CSDL (README mục 2.7.5) ---------- */
-- Vai trò (thêm bằng ALTER ROLE)
SELECT N'3a. Vai trò' AS KiemTra, dp.name AS UserName, dp.type_desc AS UserType, dr.name AS RoleName
FROM sys.database_principals AS dp
JOIN sys.database_role_members AS drm ON dp.principal_id = drm.member_principal_id
JOIN sys.database_principals AS dr ON drm.role_principal_id = dr.principal_id
WHERE dp.name = N'$(AppLogin)';

-- Quyền cấp trực tiếp (GRANT / DENY), cả trên schema lẫn trên từng đối tượng
SELECT N'3b. Quyền' AS KiemTra, dp.name AS UserName, perm.class_desc,
       COALESCE(OBJECT_SCHEMA_NAME(perm.major_id) + N'.' + OBJECT_NAME(perm.major_id),
                SCHEMA_NAME(perm.major_id), DB_NAME()) AS DoiTuong,
       perm.permission_name, perm.state_desc AS PermissionState
FROM sys.database_permissions AS perm
JOIN sys.database_principals AS dp ON perm.grantee_principal_id = dp.principal_id
WHERE dp.name = N'$(AppLogin)'
ORDER BY perm.class_desc, DoiTuong, perm.permission_name;

-- Tất cả user và vai trò trong CSDL
SELECT N'3c. Mọi user' AS KiemTra, dp.name AS UserName, dr.name AS RoleName
FROM sys.database_principals AS dp
LEFT JOIN sys.database_role_members AS drm ON dp.principal_id = drm.member_principal_id
LEFT JOIN sys.database_principals AS dr ON drm.role_principal_id = dr.principal_id
WHERE dp.type IN ('S', 'U')  -- S = SQL user, U = Windows user
ORDER BY dp.name, dr.name;

-- Mọi quyền trên bảng Users
SELECT N'3d. Quyền trên dbo.Users' AS KiemTra, dp.name AS UserName, ob.name AS ObjectName,
       perm.permission_name, perm.state_desc AS PermissionState
FROM sys.database_permissions AS perm
JOIN sys.objects AS ob ON perm.major_id = ob.object_id
JOIN sys.database_principals AS dp ON perm.grantee_principal_id = dp.principal_id
WHERE ob.name = N'Users';
GO

/* ---- 4. Tài khoản quản trị ------------------------------------------------- */
PRINT N'4. Thông tin tài khoản $(AdminEmail) (2 result set: tài khoản/hồ sơ và liên kết Google/Facebook):';
EXEC dbo.usp_User_Get @Email = N'$(AdminEmail)';
GO

/* ---- 5. Thử quyền với vai trò login phần mềm -------------------------------- */
IF N'$(TestAsAppLogin)' = N'1'
BEGIN
    BEGIN TRY
        EXECUTE AS LOGIN = N'$(AppLogin)';
        SELECT N'5. Quyền của login phần mềm' AS KiemTra, SUSER_SNAME() AS DangChayVoi,
               HAS_PERMS_BY_NAME(N'dbo.usp_User_Get', N'OBJECT', N'EXECUTE') AS ExecUserGet,
               HAS_PERMS_BY_NAME(N'dbo.usp_User_RegisterLocal', N'OBJECT', N'EXECUTE') AS ExecRegisterLocal,
               HAS_PERMS_BY_NAME(N'dbo.usp_UpdateLastLoginAt', N'OBJECT', N'EXECUTE') AS ExecUpdateLastLogin,
               HAS_PERMS_BY_NAME(N'dbo.Users', N'OBJECT', N'SELECT') AS SelectUsers;
        EXEC dbo.usp_User_List @PageNumber = 1, @PageSize = 5;
        REVERT;
        PRINT N'5. OK: login [$(AppLogin)] gọi được procedure.';
    END TRY
    BEGIN CATCH
        IF ORIGINAL_LOGIN() <> SUSER_SNAME() REVERT;
        PRINT N'5. LỖI khi chạy với login [$(AppLogin)]: ' + ERROR_MESSAGE();
    END CATCH;
END;
GO
SET NOEXEC OFF;
GO
