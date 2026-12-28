#requires -Version 5.1
# Run a trusted copy with -NoProfile. Pass an independently authenticated
# SHA256SUMS.txt digest. The manifest supplied beside a ZIP is not a trust anchor.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$AppDir,
    [Parameter(Mandatory=$true)][string]$Manifest,
    [Parameter(Mandatory=$true)][string]$TrustedManifestSHA256,
    [Parameter(Mandatory=$true)][string]$Report,
    [switch]$RequireInstaller,
    [switch]$CheckOnly
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$script:stage = 'arguments'
$sample = 'docs/示例工程/科研工作台-合成示例-v50-8.crystalproject'
$server = 'CrystalServer/CrystalServer.exe'
# The isolated service renders publication figures from these shared Flutter files.
$fontRoot = 'data/flutter_assets/assets/fonts/'
$scAssets = @('CrystalSansSC-Regular.ttf','CrystalSansSC-SemiBold.ttf','CrystalSansSC-Bold.ttf',
    'CrystalSerifSC-Regular.ttf','CrystalSerifSC-Bold.ttf','LICENSE-sans.txt','LICENSE-serif.txt','NOTICE.txt') |
    ForEach-Object { $fontRoot + $_ }
$runner = '晶体数据处理工具.exe'
# Standalone release pin. build_windows.release_version checks it against pubspec.
$targetVersion = [version]'5.2.3.0'
$targetSemVer = $targetVersion.ToString(3)
$targetRelease = if ($targetSemVer -eq '5.0.0') { '5.0' } else { $targetSemVer }
$targetPubspec = $targetSemVer + $(if ($targetVersion.Revision) { '+' + $targetVersion.Revision } else { '' })
$package = "CrystalDataToolkit-v$targetRelease-windows-portable.zip"
$installer = "CrystalDataToolkit-v$targetRelease-windows-setup.exe"
$legacy = @('CrystalServer/_internal/webui/app.js', 'CrystalServer/_internal/webui/index-legacy.html',
    'CrystalServer/_internal/assets/publish_github.py', 'CrystalServer/_internal/assets/crystalwalk/run_windows_chrome.bat',
    'assets/crystalwalk/run_windows_chrome.bat')
$utf8 = [Text.UTF8Encoding]::new($false, $true)
$summary = [ordered]@{
    schema = 1
    utc = [DateTime]::UtcNow.ToString('o')
    windows = [Environment]::OSVersion.Version.ToString()
    powershell = $PSVersionTable.PSVersion.ToString()
    mode = $(if ($CheckOnly) { 'static' } else { 'frozen-service' })
    passed = $false
    started = 0
    installer_checked = $false
    checks = [Collections.Generic.List[string]]::new()
}

function Assert-OfflineCheck([bool]$Value) {
    if (-not $Value) { throw 'Validation failed' }
}

function Get-LocalPath([string]$Value) {
    # No device names, alternate streams, UNC/network shares or relative paths.
    Assert-OfflineCheck ($Value -match '^[A-Za-z]:[\\/]' -and $Value.Substring(2) -notmatch '[:*?"<>|\x00-\x1f]')
    $path = [IO.Path]::GetFullPath($Value)
    $drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($path))
    Assert-OfflineCheck ($drive.DriveType -eq [IO.DriveType]::Fixed)
    return $path.TrimEnd('\')
}

function Assert-PlainPath([string]$Path, [bool]$Directory) {
    $chain = [Collections.Generic.Stack[string]]::new()
    while ($Path -and $Path.Length -gt 3) {
        $chain.Push($Path)
        $Path = [IO.Path]::GetDirectoryName($Path)
    }
    while ($chain.Count) {
        $attrs = [IO.File]::GetAttributes($chain.Pop())
        Assert-OfflineCheck (-not ($attrs -band [IO.FileAttributes]::ReparsePoint))
        Assert-OfflineCheck (([bool]($attrs -band [IO.FileAttributes]::Directory)) -eq ($Directory -or $chain.Count -gt 0))
    }
}

function Get-StreamDigest([IO.Stream]$Stream) {
    $hash = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($hash.ComputeHash($Stream)).Replace('-','').ToLowerInvariant() }
    finally { $hash.Dispose() }
}

function Get-FileDigest([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    try { return Get-StreamDigest $stream } finally { $stream.Dispose() }
}

function Read-ExpectedHashes {
    $script:stage = 'manifest'
    Assert-PlainPath $Manifest $false
    Assert-OfflineCheck ([IO.Path]::GetFileName($Manifest) -ceq 'SHA256SUMS.txt')
    Assert-OfflineCheck ($TrustedManifestSHA256 -cmatch '\A[0-9a-fA-F]{64}\z')
    $file = [IO.File]::OpenRead($Manifest)
    try {
        Assert-OfflineCheck ($file.Length -gt 0 -and $file.Length -le 1024)
        $digest = Get-StreamDigest $file
        Assert-OfflineCheck ($digest -eq $TrustedManifestSHA256)
        $summary.manifest_sha256 = $digest
        $file.Position = 0
        $reader = [IO.StreamReader]::new($file, $utf8, $false)
        $hashes = @{}
        try {
            while ($null -ne ($line = $reader.ReadLine())) {
                Assert-OfflineCheck ($line -cmatch '\A([a-fA-F0-9]{64})  ([a-zA-Z0-9.-]+)\z')
                Assert-OfflineCheck ($Matches[2] -cin @($package, $installer))
                Assert-OfflineCheck (-not $hashes.ContainsKey($Matches[2]))
                $hashes[$Matches[2]] = $Matches[1].ToLowerInvariant()
            }
        } finally { $reader.Dispose() }
    } finally { $file.Dispose() }
    Assert-OfflineCheck ($hashes.Count -eq 2)
    $summary.checks.Add('trusted-manifest')
    return $hashes
}

function Assert-FileName([string]$Part) {
    Assert-OfflineCheck ($Part.Length -gt 0 -and $Part.Length -le 255 -and
        $Part -notmatch '[\\:*?"<>|\x00-\x1f]|[ .]\z' -and
        $Part -notmatch '^(?:CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³])(?:\.|$)')
}

function Get-Inventory([string]$Root) {
    # Traverse only after checking each parent. Include hidden files.
    $pending = [Collections.Generic.Stack[IO.DirectoryInfo]]::new()
    $pending.Push([IO.DirectoryInfo]::new($Root))
    $files = [Collections.Generic.Dictionary[string,long]]::new([StringComparer]::Ordinal)
    $dirs = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    while ($pending.Count) {
        foreach ($item in $pending.Pop().EnumerateFileSystemInfos()) {
            Assert-OfflineCheck (-not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint))
            Assert-FileName $item.Name
            $key = $item.FullName.Substring($Root.Length+1).Replace('\','/')
            if ($item -is [IO.DirectoryInfo]) {
                Assert-OfflineCheck ($dirs.Add($key))
                $pending.Push($item)
            } else {
                $files.Add($key,$item.Length)
            }
            Assert-OfflineCheck (($files.Count+$dirs.Count) -le 20000)
        }
    }
    return @{ Files=$files; Dirs=$dirs }
}

function Test-PackageVersion([string]$File) {
    $v = [Diagnostics.FileVersionInfo]::GetVersionInfo($File)
    Assert-OfflineCheck ($v.FileMajorPart -eq $targetVersion.Major -and
        $v.FileMinorPart -eq $targetVersion.Minor -and $v.FileBuildPart -eq $targetVersion.Build -and
        $v.FilePrivatePart -eq $targetVersion.Revision)
}

function Test-Installer([string]$Expected) {
    # A portable-only transfer may omit setup. If present, authenticate it
    # before inspecting its PE resources, never launching it.
    $script:stage = 'installer-file'
    $folder = [IO.Path]::GetDirectoryName($Manifest)
    $matchesOnDisk = [IO.Directory]::GetFileSystemEntries($folder, $installer)
    if ($matchesOnDisk.Length -eq 0 -and -not $RequireInstaller) { return }
    Assert-OfflineCheck ($matchesOnDisk.Length -eq 1 -and
        [IO.Path]::GetFileName($matchesOnDisk[0]) -ceq $installer)
    $path = $matchesOnDisk[0]
    Assert-PlainPath $path $false
    $script:stage = 'installer-sha256'
    $file = [IO.File]::OpenRead($path)
    try {
        Assert-OfflineCheck ($file.Length -gt 0 -and $file.Length -le 2GB)
        Assert-OfflineCheck ((Get-StreamDigest $file) -ceq $Expected)
        $summary.installer_sha256 = $Expected
        $summary.checks.Add('installer-sha256')
        $script:stage = 'installer-version'
        Test-PackageVersion $path
        $summary.installer_version = $targetVersion.ToString()
        $summary.installer_checked = $true
        $summary.checks.Add('installer-version')
    } finally { $file.Dispose() }
}

function Test-Portable([IO.Compression.ZipArchive]$Zip) {
    $script:stage = 'inventory'
    $inventory = Get-Inventory $AppDir
    $seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    $dirs = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    $hashes = [Collections.Generic.Dictionary[string,string]]::new([StringComparer]::Ordinal)
    $prefix = 'CrystalDataToolkit/'
    $total = 0L
    $empty = $false
    $script:stage = 'archive-paths'
    Assert-OfflineCheck ($Zip.Entries.Count -le 20000)
    foreach ($entry in $Zip.Entries) {
        $name = $entry.FullName
        Assert-OfflineCheck ($name.StartsWith($prefix,[StringComparison]::Ordinal) -and $seen.Add($name))
        $key = $name.Substring($prefix.Length)
        Assert-OfflineCheck ($key -notin $legacy)
        $mode = ($entry.ExternalAttributes -shr 16) -band 0xf000
        Assert-OfflineCheck (-not ($entry.ExternalAttributes -band 0x400))
        if ($key -ceq '工具数据/') {
            Assert-OfflineCheck ($entry.Length -eq 0 -and $mode -in @(0,0x4000))
            $empty = $dirs.Add('工具数据')
            continue
        }
        Assert-OfflineCheck ($mode -in @(0,0x8000) -and -not ($entry.ExternalAttributes -band 0x10))
        $parts = $key.Split('/')
        Assert-OfflineCheck ($parts[0] -ne '工具数据')
        $parent = ''
        for ($i=0; $i -lt $parts.Length; $i++) {
            Assert-FileName $parts[$i]
            if ($i -lt $parts.Length-1) {
                $parent = if ($parent) { $parent+'/'+$parts[$i] } else { $parts[$i] }
                $null = $dirs.Add($parent)
            }
        }
        Assert-OfflineCheck ($inventory.Files.ContainsKey($key) -and $inventory.Files[$key] -eq $entry.Length)
        $total += $entry.Length
        Assert-OfflineCheck ($entry.Length -le 2GB -and $total -le 4GB)
    }
    Assert-OfflineCheck ($empty -and $Zip.Entries.Count -eq $inventory.Files.Count+1 -and
        $inventory.Dirs.SetEquals($dirs))
    $summary.checks.Add('exact-file-list')
    $script:stage = 'files-sha256'
    foreach ($entry in $Zip.Entries) {
        $key = $entry.FullName.Substring($prefix.Length)
        if ($key -ceq '工具数据/') { continue }
        $source = $entry.Open()
        try { $digest = Get-StreamDigest $source } finally { $source.Dispose() }
        $path = [IO.Path]::Combine($AppDir,$key.Replace('/','\'))
        Assert-OfflineCheck ((Get-FileDigest $path) -ceq $digest)
        $hashes.Add($key,$digest)
    }
    $summary.files = $hashes.Count
    $summary.checks.Add('all-files-sha256')
    $script:stage = 'required-files'
    $keys = @($runner,$server,$sample,'data/app.so','flutter_windows.dll','WebView2Loader.dll',
        'webview_windows_plugin.dll','msvcp140.dll','vcruntime140.dll','vcruntime140_1.dll',
        'data/icudtl.dat','data/flutter_assets/AssetManifest.bin','data/flutter_assets/assets/logo.png',
        'CrystalServer/_internal/flutter_ui/pubspec.yaml','CrystalServer/_internal/base_library.zip',
        'CrystalServer/_internal/_sqlite3.pyd','CrystalServer/_internal/webui/index.html',
        'CrystalServer/_internal/workbench/gsas_refine_worker.py','CrystalServer/_internal/assets/mcp_catalog.json',
        'CrystalServer/_internal/webui/app-v5-live.js','CrystalServer/_internal/assets/icon_64.b64',
        'data/flutter_assets/FontManifest.json','data/flutter_assets/fonts/MaterialIcons-Regular.otf',
        ($fontRoot+'CrystalScience.ttf')) + $scAssets
    foreach ($key in $keys) {
        Assert-OfflineCheck ($hashes.ContainsKey($key) -and $inventory.Files[$key] -gt 0)
    }
    Assert-OfflineCheck ($hashes[$sample] -ceq 'd725490bb2ed30abe0139c6dbd523b8d10f9150c3641308f479d945242282341')
    $summary.runner_sha256 = $hashes[$runner]
    $summary.engine_sha256 = $hashes[$server]
    $summary.sample_sha256 = $hashes[$sample]
    $script:stage = 'version'
    $pubspec = [IO.Path]::Combine($AppDir,'CrystalServer\_internal\flutter_ui\pubspec.yaml')
    $lines = @([IO.File]::ReadAllLines($pubspec,$utf8) | Where-Object { $_ -cmatch '^version:' })
    Assert-OfflineCheck ($lines.Count -eq 1 -and $lines[0].Substring(8).Trim() -ceq $targetPubspec)
    Test-PackageVersion ([IO.Path]::Combine($AppDir,$runner))
    $summary.version = $targetSemVer
    $summary.checks.Add('version-and-entrypoints')
    return $hashes
}

function Copy-IsolatedService([IO.Compression.ZipArchive]$Zip, $Hashes, [string]$Root) {
    # Copy only the verified server, shared SC font assets and synthetic project
    # from the still-open ZIP. Never run in an existing installation or profile.
    $script:stage = 'isolated-copy'
    foreach ($entry in $Zip.Entries) {
        $key = $entry.FullName.Substring('CrystalDataToolkit/'.Length)
        if ($key -cne $sample -and $key -cnotin $scAssets -and
            -not $key.StartsWith('CrystalServer/',[StringComparison]::Ordinal)) { continue }
        $dest = [IO.Path]::Combine($Root,$key.Replace('/','\'))
        $null = [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest))
        $inputStream = $entry.Open()
        try {
            $target = [IO.File]::Open($dest,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write)
            try { $inputStream.CopyTo($target) } finally { $target.Dispose() }
        } finally { $inputStream.Dispose() }
        Assert-OfflineCheck ((Get-FileDigest $dest) -ceq $Hashes[$key])
    }
    $null = Get-Inventory $Root
    $summary.checks.Add('isolated-copy')
}

function Invoke-LocalApi([string]$Route, $Body=$null, [switch]$Anonymous) {
    $request = [Net.HttpWebRequest]::Create("http://127.0.0.1:$port/api/$Route")
    $request.Proxy = $null
    $request.AllowAutoRedirect = $false
    $request.Timeout = 60000
    $request.ReadWriteTimeout = 60000
    $request.KeepAlive = $false
    if (-not $Anonymous) { $request.Headers.Add('X-Crystal-Desktop',$token) }
    if ($null -ne $Body) {
        $request.Method = 'POST'
        $request.ContentType = 'application/json'
        $bytes = $utf8.GetBytes(($Body | ConvertTo-Json -Compress -Depth 8))
        $request.ContentLength = $bytes.Length
        $writer = $request.GetRequestStream()
        try { $writer.Write($bytes,0,$bytes.Length) } finally { $writer.Dispose() }
    }
    $response = $null
    try {
        try { $response = $request.GetResponse() }
        catch [Net.WebException] {
            $response = $_.Exception.Response
            if (-not $Anonymous -or $null -eq $response) { throw }
        }
        if ($Anonymous) {
            Assert-OfflineCheck ([int]$response.StatusCode -eq 403)
            return
        }
        Assert-OfflineCheck ([int]$response.StatusCode -eq 200 -and $response.ContentLength -le 16MB)
        $reader = [IO.StreamReader]::new($response.GetResponseStream(),$utf8)
        try { return ($reader.ReadToEnd() | ConvertFrom-Json) } finally { $reader.Dispose() }
    } finally {
        if ($null -ne $response) { $response.Dispose() }
        $request.Abort()
    }
}

function Test-Publication([string]$Output, [string]$Project, [string]$Result) {
    $script:stage = 'publication-integrity'
    Assert-OfflineCheck ([IO.Path]::GetDirectoryName($Output) -eq [IO.Path]::Combine($data,'分析结果'))
    Assert-PlainPath $Output $false
    $zip = [IO.Compression.ZipFile]::OpenRead($Output)
    try {
        $reader = [IO.StreamReader]::new($zip.GetEntry('manifest.json').Open(),$utf8)
        try { $info = $reader.ReadToEnd() | ConvertFrom-Json } finally { $reader.Dispose() }
        Assert-OfflineCheck ($info.project -ceq $Project -and $info.result -ceq $Result)
        $names = @('figure.png','figure.svg','figure.pdf','figure.tiff','figure.eps','table.docx','table.xlsx')
        foreach ($name in $names) {
            $entry = $zip.GetEntry($name)
            Assert-OfflineCheck ($entry.Length -gt 0)
            $stream = $entry.Open()
            try { Assert-OfflineCheck ((Get-StreamDigest $stream) -ceq $info.sha256.$name) }
            finally { $stream.Dispose() }
        }
        $summary.export_formats = $names.Count
        $summary.checks.Add('publication-seven-formats')
    } finally { $zip.Dispose() }
}

function Test-Service([string]$Root, [string]$Data, [switch]$Reopen) {
    $script:stage = 'service-start'
    $exe = [IO.Path]::Combine($Root,$server.Replace('/','\'))
    Assert-PlainPath $exe $false
    Assert-PlainPath $Data $true
    Assert-OfflineCheck ((Get-FileDigest $exe) -ceq $summary.engine_sha256)
    $psi = [Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $exe
    $psi.Arguments = '--port 0 --watch-parent'
    $psi.WorkingDirectory = [IO.Path]::GetDirectoryName($exe)
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.EnvironmentVariables.Clear()
    $system = [Environment]::GetFolderPath([Environment+SpecialFolder]::System)
    $windows = [IO.Path]::GetDirectoryName($system)
    $psi.EnvironmentVariables['SystemRoot'] = $windows
    $psi.EnvironmentVariables['WINDIR'] = $windows
    $psi.EnvironmentVariables['PATH'] = $system
    foreach ($name in @('LOCALAPPDATA','APPDATA','USERPROFILE','TEMP','TMP')) {
        $psi.EnvironmentVariables[$name] = $Root
    }
    $psi.EnvironmentVariables['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    $psi.EnvironmentVariables['CRYSTAL_DATA_ROOT'] = $Data
    $psi.EnvironmentVariables['MPLCONFIGDIR'] = [IO.Path]::Combine($Root,'mpl')
    $psi.EnvironmentVariables['MPLBACKEND'] = 'Agg'
    $bytes = [byte[]]::new(32)
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $token = [BitConverter]::ToString($bytes).Replace('-','')
    $psi.EnvironmentVariables['CRYSTAL_DESKTOP_TOKEN'] = $token
    $proc = [Diagnostics.Process]::new()
    $proc.StartInfo = $psi
    $started = $false
    try {
        $started = $proc.Start()
        Assert-OfflineCheck $started
        $summary.started++
        $errDrain = $proc.StandardError.BaseStream.CopyToAsync([IO.Stream]::Null)
        $watch = [Diagnostics.Stopwatch]::StartNew()
        do {
            $line = $proc.StandardOutput.ReadLineAsync()
            $remaining = 45000-[int]$watch.ElapsedMilliseconds
            Assert-OfflineCheck ($remaining -gt 0 -and $line.Wait($remaining) -and $null -ne $line.Result)
        } until ($line.Result -cmatch '\APORT ([0-9]{1,5})\z')
        $port = [int]$Matches[1]
        Assert-OfflineCheck ($port -ge 1 -and $port -le 65535)
        $outDrain = $proc.StandardOutput.BaseStream.CopyToAsync([IO.Stream]::Null)
        $script:stage = 'loopback-health'
        Invoke-LocalApi 'state' -Anonymous
        $health = Invoke-LocalApi 'health'
        Assert-OfflineCheck ($health.frozen -eq $true -and $health.writable -eq $true -and
            $health.data_root -eq $Data -and $health.version -cin @($targetRelease, $targetSemVer))
        if (-not $Reopen) {
            $script:stage = 'isolated-library'
            Assert-OfflineCheck ((Invoke-LocalApi 'desktop/projects').projects.Count -eq 0)
            $summary.checks.Add('authenticated-isolated-service')
            $script:stage = 'sample-import'
            $file = [IO.Path]::Combine($Root,$sample.Replace('/','\'))
            $copy = Invoke-LocalApi 'desktop/project/protection' @{action='import';path=$file}
            Assert-OfflineCheck ($copy.unavailable -eq 0 -and $copy.counts.projects.count -eq 4 -and
                $copy.counts.assets.count -eq 7 -and $copy.counts.results.count -eq 13)
            $target = Get-LocalPath $copy.path
            Assert-OfflineCheck ([IO.Path]::GetDirectoryName($target) -eq [IO.Path]::Combine($Data,'恢复副本'))
            Assert-PlainPath ([IO.Path]::Combine($target,'项目\projects.sqlite3')) $false
            Assert-OfflineCheck ((Get-FileDigest $file) -ceq $summary.sample_sha256)
            Assert-OfflineCheck ((Invoke-LocalApi 'desktop/projects').projects.Count -eq 0)
            $summary.checks.Add('sample-import')
            return $target
        }
        $script:stage = 'sample-reopen'
        $projects = (Invoke-LocalApi 'desktop/projects').projects
        Assert-OfflineCheck ($projects.Count -eq 4)
        $assets = 0
        $results = 0
        $peak = $null
        foreach ($item in $projects) {
            Assert-OfflineCheck ($item.id -cmatch '\A[a-f0-9]{32}\z')
            $info = Invoke-LocalApi ("desktop/project?id="+$item.id)
            $assets += $info.assets.Count
            $results += $info.results.Count
            foreach ($rec in $info.results) {
                if ($rec.operation -eq 'peaks') { $peak = $rec.id; $project = $item.id }
            }
        }
        Assert-OfflineCheck ($assets -eq 7 -and $results -eq 13 -and $peak -cmatch '\A[a-f0-9]{32}\z')
        $summary.projects = $projects.Count
        $summary.assets = $assets
        $summary.results = $results
        $summary.checks.Add('sample-reopen')
        $script:stage = 'publication-export'
        $bundle = Invoke-LocalApi "desktop/project/publication?id=$project&result=$peak&width=85&dpi=300&tiff=1&eps=1&docx=1"
        Test-Publication (Get-LocalPath $bundle.path) $project $peak
    } finally {
        try {
            if ($started) {
                try { $proc.StandardInput.Close() } finally {
                    if (-not $proc.WaitForExit(12000)) {
                        $proc.Kill()
                        $null = $proc.WaitForExit(5000)
                        throw 'Timed out stopping isolated service'
                    }
                }
                Assert-OfflineCheck ($proc.ExitCode -eq 0)
            }
        } finally { $proc.Dispose() }
    }
}

$reportStream = $null
$work = $null
$complete = $false
try {
    $AppDir = Get-LocalPath $AppDir
    $Manifest = Get-LocalPath $Manifest
    $Report = Get-LocalPath $Report
    Assert-OfflineCheck ($AppDir.Length -gt 3 -and $Report.EndsWith('.json',[StringComparison]::OrdinalIgnoreCase))
    Assert-OfflineCheck (-not $Report.StartsWith($AppDir+'\',[StringComparison]::OrdinalIgnoreCase))
    Assert-PlainPath ([IO.Path]::GetDirectoryName($Report)) $true
    $reportStream = [IO.File]::Open($Report,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write)
    $script:stage = 'windows'
    Assert-OfflineCheck ([Environment]::Is64BitProcess -and [Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT)
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $expectedHashes = Read-ExpectedHashes
    Test-Installer $expectedHashes[$installer]
    $expected = $expectedHashes[$package]
    $script:stage = 'zip-sha256'
    $portable = [IO.Path]::Combine([IO.Path]::GetDirectoryName($Manifest),$package)
    Assert-PlainPath $portable $false
    $sourceZip = [IO.File]::OpenRead($portable)
    try {
        Assert-OfflineCheck ($sourceZip.Length -gt 0 -and $sourceZip.Length -le 2GB)
        Assert-OfflineCheck ((Get-StreamDigest $sourceZip) -ceq $expected)
        $summary.portable_sha256 = $expected
        $summary.checks.Add('portable-sha256')
        $sourceZip.Position = 0
        $script:stage = 'app-directory'
        Assert-PlainPath $AppDir $true
        $zip = [IO.Compression.ZipArchive]::new($sourceZip,[IO.Compression.ZipArchiveMode]::Read,$true)
        try {
            $hashes = Test-Portable $zip
            if (-not $CheckOnly) {
                $script:stage = 'temporary-directory'
                $tempRoot = Get-LocalPath ([IO.Path]::GetTempPath())
                Assert-PlainPath $tempRoot $true
                Assert-OfflineCheck (-not ($tempRoot+'\').StartsWith($AppDir+'\',[StringComparison]::OrdinalIgnoreCase))
                $leaf = 'CDT-'+[Guid]::NewGuid().ToString('N')
                $intended = [IO.Path]::Combine($tempRoot,$leaf)
                $created = New-Item -ItemType Directory -Path $intended
                Assert-OfflineCheck ($created.FullName -ceq $intended)
                $work = $created.FullName
                Assert-PlainPath $work $true
                Copy-IsolatedService $zip $hashes $work
            }
        } finally { $zip.Dispose() }
    } finally { $sourceZip.Dispose() }
    if (-not $CheckOnly) {
        $data = [IO.Path]::Combine($work,'隔离 核验')
        $null = [IO.Directory]::CreateDirectory($data)
        $restored = Test-Service $work $data
        Test-Service $work $restored -Reopen
    }
    $complete = $true
} catch {
    # Never serialize exception details, native output, paths or the session token.
    $summary.failure = $script:stage
} finally {
    if ($null -ne $work) {
        try {
            Assert-OfflineCheck ([IO.Path]::GetFullPath($work) -ceq $intended -and
                [IO.Path]::GetDirectoryName($work) -ceq $tempRoot -and
                [IO.Path]::GetFileName($work) -ceq $leaf -and $leaf -cmatch '^CDT-[a-f0-9]{32}$')
            Assert-PlainPath $work $true
            $null = Get-Inventory $work
            Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction Stop
            $summary.checks.Add('scratch-removed')
        } catch {
            $summary.failure = 'cleanup'
            $complete = $false
        }
    }
    $summary.passed = $complete
    if ($null -ne $reportStream) {
        try {
            $bytes = $utf8.GetBytes(($summary | ConvertTo-Json -Depth 4))
            $reportStream.Write($bytes,0,$bytes.Length)
        } catch {
            $complete = $false
            $summary.failure = 'report-write'
        } finally { $reportStream.Dispose() }
    }
}
if (-not $complete) {
    Write-Output ('FAIL '+$summary.failure)
    exit 1
}
Write-Output ('PASS '+$summary.mode)
exit 0
