<#
Cài đặt LẦN ĐẦU cho máy người dùng (không cần quyền admin). Các lần sau phần mềm tự cập nhật.

Cài vào %LOCALAPPDATA%\Programs\<AppName> - thư mục người dùng tự ghi được, nhờ vậy việc cập nhật
không bao giờ hiện hộp thoại UAC.

Cách dùng (publish.py đã chép tệp này + install.cmd vào <release-root>\<AppName>\):
    Nhấp đúp install.cmd                         (không cần gõ gì)
    powershell -ExecutionPolicy Bypass -File \\fileserver\releases\DucQuan\install.ps1
    powershell -ExecutionPolicy Bypass -File install.ps1 -Source https://update.congty.vn/releases/DucQuan

Nguồn tải (-Source) khi không truyền: thư mục chứa script nếu ở đó có latest.json; nếu không thì
$DefaultSource mà publish.py đã điền (= <server>/<app_name> trong update_information.json).

Lưu ý: script chỉ kiểm SHA-256 (PowerShell không có sẵn Ed25519). Từ lần cập nhật đầu tiên trở đi,
Updater.exe kiểm cả chữ ký số.
#>
param(
    # Thư mục/URL chứa latest.json. Bỏ trống: xem phần "Nguồn tải" ở trên.
    [string]$Source = "",
    [string]$InstallDir = "",
    [switch]$NoDesktopShortcut,
    [switch]$NoShortcuts,
    [switch]$NoStart
)
$ErrorActionPreference = "Stop"
# publish.py thay dòng dưới bằng nguồn thật khi chép script ra nơi phát hành - đừng sửa tay
$DefaultSource = ""
if (-not $Source) {
    if ($PSScriptRoot -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot "latest.json"))) { $Source = $PSScriptRoot }
    elseif ($DefaultSource) { $Source = $DefaultSource }
    else { throw "Không biết tải từ đâu: chạy script ngay trong thư mục phát hành hoặc truyền -Source" }
}
Write-Host "Nguồn: $Source"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Get-SourceItem([string]$Relative, [string]$OutFile) {
    if ($Source -match '^https?://') {
        $url = $Source.TrimEnd('/') + '/' + $Relative
        Invoke-WebRequest -Uri $url -OutFile $OutFile -UseBasicParsing
    } else {
        Copy-Item -LiteralPath (Join-Path $Source ($Relative -replace '/', '\')) -Destination $OutFile
    }
}

$work = Join-Path $env:TEMP ("app-install-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
try {
    Get-SourceItem "latest.json" "$work\latest.json"
    $manifest = Get-Content "$work\latest.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($manifest.package -match '\.\.' -or $manifest.package -match ':') { throw "Đường dẫn gói không hợp lệ" }
    if (-not $InstallDir) { $InstallDir = Join-Path $env:LOCALAPPDATA ("Programs\" + $manifest.app_name) }

    Write-Host "Tải $($manifest.app_name) $($manifest.version)..."
    Get-SourceItem $manifest.package "$work\package.zip"
    $hash = (Get-FileHash "$work\package.zip" -Algorithm SHA256).Hash.ToLower()
    if ($hash -ne $manifest.sha256.ToLower()) { throw "SHA-256 của gói không khớp - dừng cài đặt" }

    New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    Expand-Archive -LiteralPath "$work\package.zip" -DestinationPath $InstallDir -Force

    $config = Get-Content (Join-Path $InstallDir "data\update_information.json") -Raw -Encoding UTF8 | ConvertFrom-Json
    $exe = Join-Path $InstallDir $config.Update_app.exe_name

    $shell = New-Object -ComObject WScript.Shell
    $targets = @([Environment]::GetFolderPath("Programs"))
    if (-not $NoDesktopShortcut) { $targets += [Environment]::GetFolderPath("Desktop") }
    if ($NoShortcuts) { $targets = @() }
    foreach ($folder in $targets) {
        $link = $shell.CreateShortcut((Join-Path $folder ($manifest.app_name + ".lnk")))
        $link.TargetPath = $exe
        $link.WorkingDirectory = $InstallDir
        $link.Save()
    }
    Write-Host "Đã cài vào $InstallDir"
    if (-not $NoStart) { Start-Process -FilePath $exe -WorkingDirectory $InstallDir }
}
finally {
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}
