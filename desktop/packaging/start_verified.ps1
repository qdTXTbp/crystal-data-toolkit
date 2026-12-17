# Launch the workspace's explicitly verified v5 desktop build. Do not scan for EXEs.
[CmdletBinding()]
param([switch] $CheckOnly)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$stage = Join-Path $root '_desktop_build'
function Get-VerifiedEntry([string] $Path, [bool] $Directory) {
    $entry = Get-Item -LiteralPath $Path -Force
    if ($entry.PSIsContainer -ne $Directory -or ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Unexpected path or redirect in the local candidate.'
    }
    return $entry
}
$null = Get-VerifiedEntry $stage $true
$record = Get-VerifiedEntry (Join-Path $stage 'verified-v5.0.json') $false
$info = Get-Content -LiteralPath $record.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
if ($info.candidate -isnot [string] -or $info.candidate -cnotmatch '^candidate-v5\.0-[a-z0-9_]{8}$') {
    throw 'No verified v5.0 candidate. Run the local package verification first.'
}
$folder = Get-VerifiedEntry (Join-Path $stage $info.candidate) $true
$app = Get-VerifiedEntry (Join-Path $folder.FullName 'CrystalDataToolkit') $true
$exe = '晶体数据处理工具.exe'
foreach ($rel in @($exe, 'data\app.so', 'CrystalServer\CrystalServer.exe', 'flutter_windows.dll', 'data\flutter_assets\assets\logo.png')) {
    $path = $app.FullName
    foreach ($part in $rel.Split('\')) {
        $path = Join-Path $path $part
        $null = Get-VerifiedEntry $path ($path -ne (Join-Path $app.FullName $rel))
    }
    $wanted = $info.hashes.$rel
    if ($wanted -isnot [string] -or $wanted -notmatch '^[a-f0-9]{64}$' -or
        (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $wanted) {
        throw "Local build changed. Verify again before launch ($rel)."
    }
}
$entry = Join-Path $app.FullName $exe
if ($CheckOnly) { Write-Output $entry; return }
Start-Process -FilePath $entry -WorkingDirectory $app.FullName
