# Launch the workspace's explicitly verified v5 desktop build. Do not scan for EXEs.
[CmdletBinding()]
param([switch] $CheckOnly)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$stage = Join-Path $root '_desktop_build'
function Get-ReleaseFileDigest([string] $Path) {
    $stream = [IO.File]::OpenRead($Path)
    try {
        $hash = [Security.Cryptography.SHA256]::Create()
        try { return [BitConverter]::ToString($hash.ComputeHash($stream)).Replace('-', '').ToLowerInvariant() }
        finally { $hash.Dispose() }
    }
    finally { $stream.Dispose() }
}

function Get-VerifiedEntry([string] $Path, [bool] $Directory) {
    $entry = Get-Item -LiteralPath $Path -Force
    if ($entry.PSIsContainer -ne $Directory -or ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Unexpected path or redirect in the local candidate.'
    }
    return $entry
}
# Never scan for another release if this checkout has no matching receipt.
$manifest = Get-VerifiedEntry (Join-Path $root 'desktop\flutter_ui\pubspec.yaml') $false
$lines = @(Get-Content -LiteralPath $manifest.FullName -Encoding UTF8 | Where-Object { $_ -cmatch '^version:' })
if ($lines.Count -ne 1) { throw 'Expected one desktop version in pubspec.yaml.' }
$m = [regex]::Match($lines[0], '\Aversion:\s*(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:\+(0|[1-9][0-9]*))?\s*\z')
if (-not $m.Success) { throw 'Invalid desktop version in pubspec.yaml.' }
$version = [version]::new([int]$m.Groups[1].Value, [int]$m.Groups[2].Value,
    [int]$m.Groups[3].Value, [int]$m.Groups[4].Value)
$tag = if ($version.Build -eq 0) { $version.ToString(2) } else { $version.ToString(3) }
$null = Get-VerifiedEntry $stage $true
$record = Get-VerifiedEntry (Join-Path $stage "verified-v$tag.json") $false
$info = Get-Content -LiteralPath $record.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
$pattern = '\Acandidate-v' + [regex]::Escape($tag) + '-[a-z0-9_]{8}\z'
if ($info.version -isnot [string] -or $info.version -cne $version.ToString() -or
    $info.candidate -isnot [string] -or $info.candidate -cnotmatch $pattern) {
    throw "No verified v$tag candidate. Run the local package verification first."
}
$folder = Get-VerifiedEntry (Join-Path $stage $info.candidate) $true
$app = Get-VerifiedEntry (Join-Path $folder.FullName 'CrystalDataToolkit') $true
$exe = '晶体数据处理工具.exe'
foreach ($rel in @($exe, 'data\app.so', 'CrystalServer\CrystalServer.exe', 'CrystalServer\_internal\flutter_ui\pubspec.yaml', 'flutter_windows.dll', 'data\flutter_assets\assets\logo.png')) {
    $path = $app.FullName
    foreach ($part in $rel.Split('\')) {
        $path = Join-Path $path $part
        $null = Get-VerifiedEntry $path ($path -ne (Join-Path $app.FullName $rel))
    }
    $wanted = $info.hashes.$rel
    if ($wanted -isnot [string] -or $wanted -notmatch '^[a-f0-9]{64}$' -or
        (Get-ReleaseFileDigest $path) -cne $wanted) {
        throw "Local build changed. Verify again before launch ($rel)."
    }
}
$packed = Join-Path $app.FullName 'CrystalServer\_internal\flutter_ui\pubspec.yaml'
$packedVersions = @(Get-Content -LiteralPath $packed -Encoding UTF8 | Where-Object { $_ -cmatch '^version:' })
if ($packedVersions.Count -ne 1 -or
    $packedVersions[0].Substring(8).Trim() -cne $lines[0].Substring(8).Trim()) {
    throw 'Workspace engine metadata differs from the verified desktop version.'
}
$entry = Join-Path $app.FullName $exe
$pe = [Diagnostics.FileVersionInfo]::GetVersionInfo($entry)
if ($pe.FileMajorPart -ne $version.Major -or $pe.FileMinorPart -ne $version.Minor -or
    $pe.FileBuildPart -ne $version.Build -or $pe.FilePrivatePart -ne $version.Revision) {
    throw 'Workspace executable version differs from the verified desktop version.'
}
if ($CheckOnly) { Write-Output $entry; return }
Start-Process -FilePath $entry -WorkingDirectory $app.FullName
