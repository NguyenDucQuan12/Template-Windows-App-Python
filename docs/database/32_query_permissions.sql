/* =============================================================================
   Tệp        : 32_query_permissions.sql   (README cũ mục 2.7.5)
   Mục đích   : Xem quyền đã cấp (CHỈ ĐỌC, không thay đổi gì):
                  1. Các vai trò (ALTER ROLE) của một USER
                  2. Vai trò của mọi USER trong CSDL
                  3. Quyền GRANT/DENY trực tiếp của một USER trên từng đối tượng
                  4. Mọi quyền GRANT/DENY trên một đối tượng (vd bảng Users)
   Khi nào chạy: bất cứ lúc nào, để kiểm tra sau 30_/31_.
   Chạy lại được không: CÓ (chỉ SELECT).
   Phụ thuộc  : không (USER/đối tượng chưa có thì kết quả rỗng).
   Cách chạy  : chọn CSDL ở ô "Available Databases" > sửa khối THAM SỐ > F5.
   ============================================================================= */
SET NOCOUNT ON;

-- ===== THAM SỐ (sửa ở đây) ===========================================================
DECLARE @DatabaseName sysname = N'DucQuanApp';     -- CSDL cần xem quyền
DECLARE @UserName     sysname = N'ducquanapp_login';   -- USER cần xem (truy vấn 1 và 3)
DECLARE @ObjectName   sysname = N'Users';          -- Tên bảng/đối tượng cần xem (truy vấn 4, không kèm schema)
-- =====================================================================================

-- Chốt an toàn: tệp chỉ có 1 batch nên dùng RETURN khi chọn sai CSDL.
IF DB_NAME() <> @DatabaseName
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    RETURN;
END;

-- 1. Các vai trò (thêm bằng ALTER ROLE) mà USER đã tham gia
SELECT
    dp.name AS UserName,
    dp.type_desc AS UserType,
    dr.name AS RoleName
FROM
    sys.database_principals dp
JOIN
    sys.database_role_members drm ON dp.principal_id = drm.member_principal_id
JOIN
    sys.database_principals dr ON drm.role_principal_id = dr.principal_id
WHERE
    dp.name = @UserName;

-- 2. Tất cả USER và vai trò trong CSDL
SELECT
    dp.name AS UserName,
    dr.name AS RoleName
FROM
    sys.database_principals dp
LEFT JOIN
    sys.database_role_members drm ON dp.principal_id = drm.member_principal_id
LEFT JOIN
    sys.database_principals dr ON drm.role_principal_id = dr.principal_id
WHERE
    dp.type IN ('S', 'U')  -- 'S' cho SQL_USER và 'U' cho Windows User
ORDER BY
    dp.name, dr.name;

-- 3. Quyền (GRANT/DENY) đặt trực tiếp cho USER trên các đối tượng cụ thể (bảng, view, procedure)
--    Lưu ý: quyền cấp trên SCHEMA (vd GRANT EXECUTE ON SCHEMA::dbo) không nằm trong sys.objects
--    nên không hiện ở đây - xem truy vấn 3b.
SELECT
    dp.name AS UserName,
    ob.name AS ObjectName,
    perm.permission_name,
    perm.state_desc AS PermissionState
FROM
    sys.database_permissions perm
JOIN
    sys.objects ob ON perm.major_id = ob.object_id
JOIN
    sys.database_principals dp ON perm.grantee_principal_id = dp.principal_id
WHERE
    dp.name = @UserName;

-- 3b. (Bổ sung) Mọi quyền của USER kể cả cấp CSDL / SCHEMA
SELECT
    dp.name AS UserName,
    perm.class_desc,
    CASE perm.class WHEN 0 THEN DB_NAME()
                    WHEN 1 THEN OBJECT_SCHEMA_NAME(perm.major_id) + N'.' + OBJECT_NAME(perm.major_id)
                    WHEN 3 THEN SCHEMA_NAME(perm.major_id) END AS Target,
    perm.permission_name,
    perm.state_desc AS PermissionState
FROM sys.database_permissions perm
JOIN sys.database_principals dp ON perm.grantee_principal_id = dp.principal_id
WHERE dp.name = @UserName
ORDER BY perm.class, Target, perm.permission_name;

-- 4. Tất cả quyền trên một đối tượng (vd bảng Users)
SELECT
    dp.name AS UserName,
    ob.name AS ObjectName,
    perm.permission_name,
    perm.state_desc AS PermissionState
FROM
    sys.database_permissions perm
JOIN
    sys.objects ob ON perm.major_id = ob.object_id
JOIN
    sys.database_principals dp ON perm.grantee_principal_id = dp.principal_id
WHERE
    ob.name = @ObjectName;  -- Tên bảng hoặc đối tượng bạn muốn kiểm tra
GO
