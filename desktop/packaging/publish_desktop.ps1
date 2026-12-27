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

# Release is an incremental build directory. Never copy its other files or subtrees.
$nativeManifest = 'data\flutter_assets\NativeAssetsManifest.json'
$flutterFiles = @(
  'flutter_windows.dll', 'WebView2Loader.dll', 'webview_windows_plugin.dll',
  'data\app.so', 'data\icudtl.dat', 'data\flutter_assets\AssetManifest.bin',
  'data\flutter_assets\FontManifest.json', $nativeManifest, 'data\flutter_assets\NOTICES.Z',
  'data\flutter_assets\assets\logo.png', 'data\flutter_assets\fonts\MaterialIcons-Regular.otf',
  'data\flutter_assets\assets\fonts\CrystalSansSC-Regular.ttf',
  'data\flutter_assets\assets\fonts\CrystalSansSC-SemiBold.ttf',
  'data\flutter_assets\assets\fonts\CrystalSansSC-Bold.ttf',
  'data\flutter_assets\assets\fonts\CrystalSerifSC-Regular.ttf',
  'data\flutter_assets\assets\fonts\CrystalSerifSC-Bold.ttf',
  'data\flutter_assets\assets\fonts\CrystalScience.ttf',
  'data\flutter_assets\assets\fonts\LICENSE-sans.txt',
  'data\flutter_assets\assets\fonts\LICENSE-serif.txt',
  'data\flutter_assets\assets\fonts\NOTICE.txt',
  'data\flutter_assets\shaders\ink_sparkle.frag', 'data\flutter_assets\shaders\stretch_effect.frag'
)
foreach ($relative in @('crystal_ui.exe') + $flutterFiles) {
  $file = $ui
  foreach ($part in $relative.Split('\')) {
    $file = Join-Path $file $part
    $item = Get-Item -LiteralPath $file -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "构建文件包含链接 $file" }
  }
  if ($item.PSIsContainer -or $item.Length -eq 0) { throw "缺少构建文件 $file" }
}
if (-not (Test-Path -LiteralPath (Join-Path $Engine 'CrystalServer.exe') -PathType Leaf)) {
  throw '缺少服务端构建文件 CrystalServer.exe'
}
# New hook-based native assets require explicit review of the DLL list.
$manifestPath = Join-Path $ui $nativeManifest
$emptyNative = '{"format-version":[1,0,0],"native-assets":{}}'
if ((Get-Item -LiteralPath $manifestPath).Length -ne $emptyNative.Length -or
    [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($manifestPath)) -cne $emptyNative) {
  throw 'Flutter 原生资产声明已变化，请核对新增运行库后再打包。'
}
if (Test-Path -LiteralPath $Output) { throw "输出目录已存在，请指定新的发布目录 $Output" }

New-Item -ItemType Directory -Path $Output | Out-Null
foreach ($relative in $flutterFiles) {
  $dest = Join-Path $Output $relative
  [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest)) | Out-Null
  Copy-Item -LiteralPath (Join-Path $ui $relative) -Destination $dest
}
# Preserve the root manifest used by older deployments from the checked asset.
Copy-Item -LiteralPath (Join-Path $Output $nativeManifest) -Destination (Join-Path $Output 'native_assets.json')
Copy-Item -LiteralPath $exe -Destination (Join-Path $Output '晶体数据处理工具.exe')
Copy-Item -LiteralPath $Engine -Destination (Join-Path $Output 'CrystalServer') -Recurse

$assets = New-Item -ItemType Directory -Path (Join-Path $Output 'assets')
$walk = New-Item -ItemType Directory -Path (Join-Path $assets.FullName 'crystalwalk')
foreach ($part in @('index.html', 'LICENSE', 'Images', 'scripts', 'sounds', 'styles', 'vendor')) {
  Copy-Item -LiteralPath (Join-Path $root "assets\crystalwalk\$part") -Destination $walk.FullName -Recurse
}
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

