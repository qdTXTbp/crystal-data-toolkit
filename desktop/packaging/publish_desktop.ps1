param(
  [Parameter(Mandatory=$true)] [string] $Engine,
  [Parameter(Mandatory=$true)] [string] $Output,
  [string] $ReferenceData,
  [string] $ProjectDatabase
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$ui = Join-Path $root 'flutter_ui\build\windows\x64\runner\Release'
$exe = Join-Path $ui 'crystal_ui.exe'

foreach ($file in @($exe, (Join-Path $Engine 'CrystalServer.exe'),
    (Join-Path $ui 'data\app.so'), (Join-Path $ui 'WebView2Loader.dll'))) {
  if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "缺少构建文件 $file" }
}
if (Test-Path -LiteralPath $Output) { throw "输出目录已存在，请指定新的发布目录 $Output" }

New-Item -ItemType Directory -Path $Output | Out-Null
Get-ChildItem -LiteralPath $ui -Force |
  Where-Object { $_.Name -ne 'crystal_ui.exe' } |
  Copy-Item -Destination $Output -Recurse
Copy-Item -LiteralPath $exe -Destination (Join-Path $Output '晶体数据处理工具.exe')
Copy-Item -LiteralPath $Engine -Destination (Join-Path $Output 'CrystalServer') -Recurse

$assets = New-Item -ItemType Directory -Path (Join-Path $Output 'assets')
Copy-Item -LiteralPath (Join-Path $root 'assets\crystalwalk') -Destination $assets.FullName -Recurse
Copy-Item -LiteralPath (Join-Path $root '示例数据') -Destination (Join-Path $Output '示例数据') -Recurse
Copy-Item -LiteralPath (Join-Path $root 'LICENSE') -Destination $Output
Copy-Item -LiteralPath (Join-Path $root 'third-party') -Destination (Join-Path $Output 'third-party') -Recurse

$data = New-Item -ItemType Directory -Path (Join-Path $Output '工具数据')
if ($ReferenceData) {
  foreach ($name in @('参考谱库', 'RRUFF数据包', '晶体结构')) {
    $source = Join-Path $ReferenceData $name
    if (Test-Path -LiteralPath $source -PathType Container) {
      Copy-Item -LiteralPath $source -Destination $data.FullName -Recurse
    }
  }
}
if ($ProjectDatabase) {
  $projects = New-Item -ItemType Directory -Path (Join-Path $data.FullName '项目')
  Copy-Item -LiteralPath $ProjectDatabase -Destination (Join-Path $projects.FullName 'projects.sqlite3')
}
Write-Output "发布入口 $Output\晶体数据处理工具.exe"

