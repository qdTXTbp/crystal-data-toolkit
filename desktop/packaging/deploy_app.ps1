param(
  [switch]$SkipBuild,
  [switch]$SkipServer,
  [string]$FlutterBat = 'F:\toolchains\flutter\bin\flutter.bat',
  [string]$Target = '',
  [switch]$Zip
)
# Deploy script: UI + plugin DLLs + assets + backend, all in one pass.
#
# Why: "flutter build windows" only emits a few files, but running the app also
# needs webview_windows_plugin.dll / WebView2Loader.dll / native_assets.json,
# the assets/crystalwalk folder, and data/. Missing any of them produces
# "double-click does nothing" (hit in round 8).
#
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File packaging\deploy_app.ps1
#   powershell ... -SkipBuild -SkipServer   # deploy only

$ErrorActionPreference = 'Stop'

$Root      = Split-Path -Parent $PSScriptRoot
$Flutter   = Join-Path $Root 'flutter_ui'
$Out       = Join-Path $Root '_out_deploy'
if (-not $Target) {
  # default target keeps the Chinese folder name; pass -Target to override
  $DistApp = Join-Path $Root 'dist_app'
  $DistApp = Join-Path $DistApp ([string][char]0x6676 + [char]0x4F53 + [char]0x6570 + [char]0x636E + [char]0x5904 + [char]0x7406 + [char]0x5DE5 + [char]0x5177)
} else {
  $DistApp = $Target
}
$ServerSrc = Join-Path $Root 'dist_server'
$ServerSrc = Join-Path $ServerSrc 'CrystalServer'
$CwSrc     = Join-Path $Root 'assets'
$CwSrc     = Join-Path $CwSrc 'crystalwalk'

function Step($m) { Write-Host ('== ' + $m) }

Step 'stop running processes'
Get-Process crystal_ui, CrystalServer -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 800

if (-not $SkipBuild) {
  Step 'build flutter ui'
  $env:PATH = (Join-Path $env:USERPROFILE 'bin') + ';' + $env:PATH
  $env:PUB_HOSTED_URL = 'https://pub.flutter-io.cn'
  Push-Location $Flutter
  try {
    & $FlutterBat build windows --release --dart-define=API_BASE=__AUTO__
    if ($LASTEXITCODE -ne 0) { throw ('flutter build failed: ' + $LASTEXITCODE) }
  } finally { Pop-Location }
}

if (-not $SkipServer) {
  Step 'build backend'
  Push-Location $Root
  try {
    python -m PyInstaller (Join-Path $Root 'packaging\server.spec') --noconfirm --distpath dist_server --workpath build_server
    if ($LASTEXITCODE -ne 0) { throw ('pyinstaller failed: ' + $LASTEXITCODE) }
  } finally { Pop-Location }
}

Step 'collect build output'
$Rel = Join-Path $Flutter 'build\windows\x64\runner\Release'
if (-not (Test-Path (Join-Path $Rel 'crystal_ui.exe'))) {
  throw ('missing ' + $Rel + '\crystal_ui.exe; run flutter build first')
}
if (Test-Path $Out) { Remove-Item $Out -Recurse -Force }
Copy-Item $Rel $Out -Recurse

foreach ($f in @('crystal_ui.exe', 'flutter_windows.dll', 'data')) {
  if (-not (Test-Path (Join-Path $Out $f))) { throw ('build output missing: ' + $f) }
}
foreach ($f in @('webview_windows_plugin.dll', 'WebView2Loader.dll', 'native_assets.json')) {
  if (-not (Test-Path (Join-Path $Out $f))) { Write-Warning ('missing ' + $f) }
}

Step 'deploy to dist_app'
New-Item -ItemType Directory -Force -Path $DistApp | Out-Null
Copy-Item (Join-Path $Out '*') $DistApp -Recurse -Force

Step 'deploy crystalwalk assets'
if (Test-Path $CwSrc) {
  $cwDst = Join-Path $DistApp 'assets'
  New-Item -ItemType Directory -Force -Path $cwDst | Out-Null
  $cwDst = Join-Path $cwDst 'crystalwalk'
  if (Test-Path $cwDst) { Remove-Item $cwDst -Recurse -Force }
  Copy-Item $CwSrc $cwDst -Recurse
} else {
  Write-Warning ('missing ' + $CwSrc)
}

if (Test-Path $ServerSrc) {
  Step 'deploy backend'
  $srvDst = Join-Path $DistApp 'CrystalServer'
  if (Test-Path $srvDst) { Remove-Item $srvDst -Recurse -Force }
  Copy-Item $ServerSrc $srvDst -Recurse
} else {
  Write-Warning ('missing ' + $ServerSrc)
}

Step 'self check'
$need = @(
  'crystal_ui.exe',
  'flutter_windows.dll',
  'webview_windows_plugin.dll',
  'WebView2Loader.dll',
  'data\app.so',
  'assets\crystalwalk\index.html',
  'CrystalServer\CrystalServer.exe'
)
$bad = 0
foreach ($f in $need) {
  $ok = Test-Path (Join-Path $DistApp $f)
  $tag = '[OK]  '
  if (-not $ok) { $tag = '[MISS]'; $bad++ }
  Write-Host ('   ' + $tag + ' ' + $f)
}
$sum = (Get-ChildItem $DistApp -Recurse -File | Measure-Object -Property Length -Sum).Sum / 1MB
Write-Host ('   total {0:N1} MB' -f $sum)

if ($bad -gt 0) { throw ('self check failed: ' + $bad + ' missing') }

if ($Zip) {
  Step 'package zip'
  # 用 robocopy 暂存一份干净副本：排除用户数据与运行期产物。
  # （之前用 Where-Object 过滤再逐条写 zip，实测过滤条件没生效，
  #   日志、会话文件、分析结果都进了包。robocopy 的 /XD /XF 是确定行为。）
  $stamp = Get-Date -Format 'yyyyMMdd'
  $stage = Join-Path $env:TEMP ('crystal_zip_' + $stamp)
  if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
  $null = New-Item -ItemType Directory -Force -Path $stage
  $base = Split-Path -Leaf $DistApp
  $dest = Join-Path $stage $base
  # 参数逐项传，不要自己加引号（-ArgumentList 自己会处理空格）；
  # /XD 用目录名而非绝对路径 —— 实测绝对路径 + 内嵌引号时匹配不上。
  $rc = Start-Process -FilePath 'robocopy.exe' -Wait -PassThru -NoNewWindow -ArgumentList @(
    $DistApp, $dest, '/E',
    '/XD', '工具数据', '导出', '分析结果',
    # 工具设置.ini 里可能写死了开发机的 data_dir（实测打包后解到别处仍指向 F:\csv\工具数据），
    # 交付包不带它：新机器首次运行会自动生成，默认数据根就是 exe 旁边的 工具数据。
    '/XF', '_server_spawn.log', '会话.json', '*.log', '工具设置.ini',
    '/NFL', '/NDL', '/NJH', '/NJS', '/NP'
  )
  if ($rc.ExitCode -ge 8) { throw ('robocopy failed: ' + $rc.ExitCode) }

  $zipPath = Join-Path (Split-Path -Parent $DistApp) ('crystal-app-' + $stamp + '.zip')
  if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  [System.IO.Compression.ZipFile]::CreateFromDirectory(
    $stage, $zipPath, [System.IO.Compression.CompressionLevel]::Optimal, $false)
  Remove-Item $stage -Recurse -Force
  $mb = (Get-Item $zipPath).Length / 1MB
  Write-Host ('   zip: ' + $zipPath + (' ({0:N1} MB)' -f $mb))
}

Step 'done'
