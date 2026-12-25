/* =============================================================================
   Tệp        : 31_permissions_grant_deny_revoke.sql   (README cũ mục 2.7.1 - 2.7.4)
   Mục đích   : Công cụ phân quyền chi tiết cho một USER/ROLE trong CSDL:
                  GRANT  - cấp quyền trên một đối tượng (bảng, view, procedure, schema)
                  DENY   - từ chối quyền (ưu tiên cao hơn GRANT, kể cả GRANT qua vai trò)
                  REVOKE - thu hồi GRANT/DENY đã đặt trực tiếp (không đụng quyền có qua vai trò)
                  ADD_ROLE / DROP_ROLE - ALTER ROLE <vai trò> ADD/DROP MEMBER <user>
                Giải thích chi tiết: docs/database/README.md mục "Phân quyền".
   Khi nào chạy: khi cần giới hạn/mở rộng quyền ngoài 30_create_login_and_user.sql.
   Chạy lại được không: CÓ - GRANT/DENY/REVOKE/ADD MEMBER lặp lại cho cùng kết quả.
   Phụ thuộc  : 30_create_login_and_user.sql (USER phải tồn tại), đối tượng phải tồn tại.
   Cách chạy  : sửa khối THAM SỐ > F5. Mặc định @DryRun = 1: CHỈ IN câu lệnh, không thực thi.
                Kiểm tra câu in ra đúng ý rồi đổi @DryRun = 0 và chạy lại.
   An toàn    : tên đối tượng/user/vai trò được QUOTENAME; danh sách quyền chỉ nhận các từ
                khóa trong danh sách cho phép (tránh chèn lệnh SQL).
   ============================================================================= */
SET NOCOUNT ON;

-- ===== THAM SỐ (sửa ở đây) ===========================================================
DECLARE @DatabaseName  sysname       = N'DucQuanApp';     -- CSDL chứa USER và đối tượng
DECLARE @PrincipalName sysname       = N'ducquanapp_login'; -- USER (hoặc ROLE) nhận quyền
DECLARE @Action        nvarchar(20)  = N'GRANT';          -- GRANT | DENY | REVOKE | ADD_ROLE | DROP_ROLE
DECLARE @Permissions   nvarchar(200) = N'SELECT';         -- vd: N'SELECT' hoặc N'SELECT, INSERT, UPDATE' (GRANT/DENY/REVOKE)
DECLARE @ObjectName    nvarchar(300) = N'dbo.Users';      -- vd: N'dbo.Users', N'dbo.usp_User_Get' hoặc N'SCHEMA::dbo'
DECLARE @RoleName      sysname       = N'db_datareader';  -- vai trò cho ADD_ROLE/DROP_ROLE
DECLARE @DryRun        bit           = 1;                 -- 1 = chỉ in câu lệnh; 0 = thực thi
-- =====================================================================================

SET @Action = UPPER(LTRIM(RTRIM(@Action)));
DECLARE @Sql nvarchar(max), @Target nvarchar(400), @PermList nvarchar(400) = N'';

IF DB_ID(@DatabaseName) IS NULL
BEGIN
    RAISERROR(N'Không có CSDL [%s].', 16, 1, @DatabaseName);
    RETURN;
END;

IF @Action IN (N'GRANT', N'DENY', N'REVOKE')
BEGIN
    -- Kiểm tra và chuẩn hóa từng quyền theo danh sách cho phép
    SELECT @PermList = @PermList + CASE WHEN @PermList = N'' THEN N'' ELSE N', ' END + p.Perm
    FROM (SELECT UPPER(LTRIM(RTRIM(value))) AS Perm FROM STRING_SPLIT(@Permissions, N',')) AS p
    WHERE p.Perm IN (N'SELECT', N'INSERT', N'UPDATE', N'DELETE', N'EXECUTE', N'REFERENCES',
                     N'ALTER', N'CONTROL', N'VIEW DEFINITION');
    IF @PermList = N''
       OR (SELECT COUNT(*) FROM STRING_SPLIT(@Permissions, N',')) <> (LEN(@PermList) - LEN(REPLACE(@PermList, N',', N'')) + 1)
    BEGIN
        RAISERROR(N'@Permissions có quyền không hợp lệ: %s', 16, 1, @Permissions);
        RETURN;
    END;

    -- Đối tượng: 'SCHEMA::dbo' hoặc 'schema.object' / 'object' (mặc định schema dbo)
    IF @ObjectName LIKE N'SCHEMA::%'
        SET @Target = N'SCHEMA::' + QUOTENAME(SUBSTRING(@ObjectName, 9, 128));
    ELSE
        SET @Target = QUOTENAME(ISNULL(PARSENAME(@ObjectName, 2), N'dbo')) + N'.' + QUOTENAME(PARSENAME(@ObjectName, 1));

    SET @Sql = @Action + N' ' + @PermList + N' ON ' + @Target
             + CASE WHEN @Action = N'REVOKE' THEN N' FROM ' ELSE N' TO ' END
             + QUOTENAME(@PrincipalName) + N';';
END
ELSE IF @Action IN (N'ADD_ROLE', N'DROP_ROLE')
    SET @Sql = N'ALTER ROLE ' + QUOTENAME(@RoleName)
             + CASE WHEN @Action = N'ADD_ROLE' THEN N' ADD MEMBER ' ELSE N' DROP MEMBER ' END
             + QUOTENAME(@PrincipalName) + N';';
ELSE
BEGIN
    RAISERROR(N'@Action phải là GRANT, DENY, REVOKE, ADD_ROLE hoặc DROP_ROLE.', 16, 1);
    RETURN;
END;

PRINT N'-- CSDL [' + @DatabaseName + N']: ' + @Sql;
IF @DryRun = 1
BEGIN
    PRINT N'(@DryRun = 1: chưa thực thi. Đổi @DryRun = 0 để chạy thật.)';
    RETURN;
END;

-- Thực thi trong ngữ cảnh CSDL đích (USE không nhận biến)
DECLARE @ExecInDb nvarchar(400) = QUOTENAME(@DatabaseName) + N'.sys.sp_executesql';
EXEC @ExecInDb @Sql;
PRINT N'Đã thực thi.';
GO

/* Ví dụ gốc trong README cũ (chạy trong CSDL DucQuanApp; tương ứng các giá trị THAM SỐ ở trên):

-- 2.7.1 GRANT
GRANT SELECT ON dbo.Users TO ducquanapp_login;                  -- Chỉ cấp quyền SELECT trên bảng Users
GRANT SELECT, INSERT, UPDATE ON dbo.Users TO ducquanapp_login;  -- Cấp SELECT, INSERT, UPDATE; không cấp DELETE

-- 2.7.2 DENY
DENY SELECT ON dbo.Users TO ducquanapp_login;                   -- Từ chối quyền SELECT trên bảng Users

-- 2.7.3 REVOKE
REVOKE SELECT ON dbo.Users TO ducquanapp_login;                 -- Thu hồi quyền SELECT (TO hoặc FROM đều hợp lệ)

-- 2.7.4 ALTER ROLE
ALTER ROLE db_datareader ADD MEMBER ducquanapp_login;
ALTER ROLE db_datareader DROP MEMBER ducquanapp_login;
*/
