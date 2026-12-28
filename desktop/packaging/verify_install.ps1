#requires -Version 5.1
# Disposable Windows test account only. Without -ExecuteInstall no program is run.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Manifest,
    [Parameter(Mandatory=$true)][string]$TrustedManifestSHA256,
    [Parameter(Mandatory=$true)][string]$Report,
    [switch]$ExecuteInstall
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$script:stage = 'arguments'
$runner = '晶体数据处理工具.exe'
$engine = 'CrystalServer\CrystalServer.exe'
$sample = 'docs\示例工程\科研工作台-合成示例-v50-8.crystalproject'
$sampleHash = 'd725490bb2ed30abe0139c6dbd523b8d10f9150c3641308f479d945242282341'
# Standalone release pin. build_windows.release_version checks it against pubspec.
$targetVersion = [version]'5.2.3.0'
$targetSemVer = $targetVersion.ToString(3)
$targetRelease = if ($targetSemVer -eq '5.0.0') { '5.0' } else { $targetSemVer }
$targetPubspec = $targetSemVer + $(if ($targetVersion.Revision) { '+' + $targetVersion.Revision } else { '' })
$portable = "CrystalDataToolkit-v$targetRelease-windows-portable.zip"
$installer = "CrystalDataToolkit-v$targetRelease-windows-setup.exe"
$appKey = '{3F5E2B2A-5D5B-49A6-8AE0-7D1C2B93C4A7}_is1'
$registration = 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\' + $appKey
$utf8 = [Text.UTF8Encoding]::new($false, $true)
$runId = [Guid]::NewGuid().ToString('N')
$summary = [ordered]@{
    schema=1
    utc=[DateTime]::UtcNow.ToString('o')
    windows=[Environment]::OSVersion.Version.ToString()
    powershell=$PSVersionTable.PSVersion.ToString()
    mode=$(if ($ExecuteInstall) { 'install-uninstall' } else { 'preflight' })
    passed=$false
    setup_started=$false
    uninstaller_started=$false
    sample_retained=$false
    checks=[Collections.Generic.List[string]]::new()
}
function Assert-InstallCheck([bool]$Value) {
    if (-not $Value) { throw 'Validation stopped' }
}

function Assert-LeafName([string]$Part) {
    Assert-InstallCheck ($Part.Length -gt 0 -and $Part.Length -le 255 -and
        $Part -notmatch '[\\/:*?"<>|\x00-\x1f]|[ .]\z' -and
        $Part -notmatch '^(?:CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³])(?:\.|$)')
}

function Get-LocalPath([string]$Value) {
    Assert-InstallCheck ($Value -match '^[A-Za-z]:\\' -and $Value.Length -gt 3)
    $path = $Value.TrimEnd('\')
    foreach ($part in $path.Substring(3).Split('\')) { Assert-LeafName $part }
    Assert-InstallCheck ([IO.Path]::GetFullPath($path) -ceq $path)
    $drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($path))
    Assert-InstallCheck ($drive.DriveType -eq [IO.DriveType]::Fixed)
    return $path
}

function Assert-PlainPath([string]$Path, [bool]$Directory, [switch]$Absent) {
    # Inspect parents first. Do not follow junctions or treat access errors as absence.
    $full = Get-LocalPath $Path
    $parent = [IO.Path]::GetPathRoot($full)
    foreach ($leaf in $full.Substring(3).Split('\')) {
        $matchesFound = [IO.Directory]::GetFileSystemEntries($parent,$leaf)
        if ($Absent -and $matchesFound.Length -eq 0) { return }
        Assert-InstallCheck ($matchesFound.Length -eq 1)
        $parent = [IO.Path]::Combine($parent,$leaf)
        $attrs = [IO.File]::GetAttributes($parent)
        Assert-InstallCheck (-not ($attrs -band [IO.FileAttributes]::ReparsePoint))
        Assert-InstallCheck (([bool]($attrs -band [IO.FileAttributes]::Directory)) -eq
            ($Directory -or $parent -ne $full))
    }
    Assert-InstallCheck (-not $Absent)
}

function Get-StreamDigest([IO.Stream]$Source) {
    $hash = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($hash.ComputeHash($Source)).Replace('-','').ToLowerInvariant() }
    finally { $hash.Dispose() }
}

function Get-FileDigest([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    try { return Get-StreamDigest $stream } finally { $stream.Dispose() }
}

function Read-Manifest {
    $script:stage = 'manifest'
    Assert-PlainPath $Manifest $false
    Assert-InstallCheck ([IO.Path]::GetFileName($Manifest) -ceq 'SHA256SUMS.txt')
    Assert-InstallCheck ($TrustedManifestSHA256 -cmatch '\A[0-9a-fA-F]{64}\z')
    $file = [IO.File]::OpenRead($Manifest)
    try {
        Assert-InstallCheck ($file.Length -gt 0 -and $file.Length -le 1024)
        $digest = Get-StreamDigest $file
        Assert-InstallCheck ($digest -eq $TrustedManifestSHA256)
        $summary.manifest_sha256 = $digest
        $file.Position = 0
        $reader = [IO.StreamReader]::new($file, $utf8, $false)
        $hashes = @{}
        try {
            while ($null -ne ($line = $reader.ReadLine())) {
                Assert-InstallCheck ($line -cmatch '\A([a-fA-F0-9]{64})  ([a-zA-Z0-9.-]+)\z')
                Assert-InstallCheck ($Matches[2] -cin @($portable, $installer))
                Assert-InstallCheck (-not $hashes.ContainsKey($Matches[2]))
                $hashes[$Matches[2]] = $Matches[1].ToLowerInvariant()
            }
        } finally { $reader.Dispose() }
    } finally { $file.Dispose() }
    Assert-InstallCheck ($hashes.Count -eq 2)
    $summary.checks.Add('trusted-manifest')
    return $hashes
}

function Assert-Version([string]$Path) {
    $v = [Diagnostics.FileVersionInfo]::GetVersionInfo($Path)
    Assert-InstallCheck ($v.FileMajorPart -eq $targetVersion.Major -and
        $v.FileMinorPart -eq $targetVersion.Minor -and $v.FileBuildPart -eq $targetVersion.Build -and
        $v.FilePrivatePart -eq $targetVersion.Revision)
}

function Read-Portable([string]$Path, [string]$Expected) {
    $script:stage = 'portable-sha256'
    Assert-PlainPath $Path $false
    $stream = [IO.File]::OpenRead($Path)
    try {
        Assert-InstallCheck ($stream.Length -gt 0 -and $stream.Length -le 2GB)
        Assert-InstallCheck ((Get-StreamDigest $stream) -ceq $Expected)
        $summary.portable_sha256 = $Expected
        $stream.Position = 0
        $script:stage = 'portable-contents'
        $zip = [IO.Compression.ZipArchive]::new($stream,[IO.Compression.ZipArchiveMode]::Read,$true)
        try {
            $prefix = 'CrystalDataToolkit/'
            $files = @{}
            $directories = @{}
            $empty = $false
            $size = 0L
            Assert-InstallCheck ($zip.Entries.Count -le 20000)
            foreach ($entry in $zip.Entries) {
                Assert-InstallCheck ($entry.FullName.StartsWith($prefix,[StringComparison]::Ordinal))
                $rel = $entry.FullName.Substring($prefix.Length)
                $mode = ($entry.ExternalAttributes -shr 16) -band 0xf000
                Assert-InstallCheck (-not ($entry.ExternalAttributes -band 0x400))
                if ($rel -ceq '工具数据/') {
                    Assert-InstallCheck (-not $empty -and $entry.Length -eq 0 -and $mode -in @(0,0x4000))
                    $empty = $true
                    continue
                }
                Assert-InstallCheck ($mode -in @(0,0x8000) -and -not ($entry.ExternalAttributes -band 0x10))
                $parts = $rel.Split('/')
                foreach ($part in $parts) { Assert-LeafName $part }
                $key = $parts -join '\'
                Assert-InstallCheck ($parts[0] -notin @('工具数据','工具设置.ini') -and
                    $key -notmatch '^unins[0-9]+\.' -and -not $files.ContainsKey($key))
                Assert-InstallCheck ($key -notin @('CrystalServer\_internal\webui\app.js',
                    'CrystalServer\_internal\webui\index-legacy.html','CrystalServer\_internal\assets\publish_github.py',
                    'CrystalServer\_internal\assets\crystalwalk\run_windows_chrome.bat',
                    'assets\crystalwalk\run_windows_chrome.bat'))
                $parent = [IO.Path]::GetDirectoryName($key)
                while ($parent) {
                    $directories[$parent] = $true
                    $parent = [IO.Path]::GetDirectoryName($parent)
                }
                $size += $entry.Length
                Assert-InstallCheck ($entry.Length -le 2GB -and $size -le 4GB -and
                    ($app.Length + 1 + $key.Length) -lt 260)
                $inputFile = $entry.Open()
                try { $files[$key] = Get-StreamDigest $inputFile } finally { $inputFile.Dispose() }
            }
        } finally { $zip.Dispose() }
    } finally { $stream.Dispose() }
    Assert-InstallCheck ($empty -and $files[$sample] -ceq $sampleHash)
    $emptyDigest = 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'
    foreach ($key in @($runner,$engine,'data\app.so','data\icudtl.dat','flutter_windows.dll',
        'webview_windows_plugin.dll','WebView2Loader.dll','msvcp140.dll','vcruntime140.dll',
        'vcruntime140_1.dll','data\flutter_assets\assets\logo.png','data\flutter_assets\AssetManifest.bin',
        'data\flutter_assets\FontManifest.json','data\flutter_assets\fonts\MaterialIcons-Regular.otf',
        'data\flutter_assets\assets\fonts\CrystalScience.ttf',
        'data\flutter_assets\assets\fonts\CrystalSansSC-Regular.ttf',
        'data\flutter_assets\assets\fonts\CrystalSansSC-SemiBold.ttf',
        'data\flutter_assets\assets\fonts\CrystalSansSC-Bold.ttf',
        'data\flutter_assets\assets\fonts\CrystalSerifSC-Regular.ttf',
        'data\flutter_assets\assets\fonts\CrystalSerifSC-Bold.ttf',
        'data\flutter_assets\assets\fonts\LICENSE-sans.txt','data\flutter_assets\assets\fonts\LICENSE-serif.txt',
        'data\flutter_assets\assets\fonts\NOTICE.txt',
        'CrystalServer\_internal\flutter_ui\pubspec.yaml','CrystalServer\_internal\base_library.zip',
        'CrystalServer\_internal\_sqlite3.pyd','CrystalServer\_internal\webui\index.html',
        'CrystalServer\_internal\workbench\gsas_refine_worker.py','CrystalServer\_internal\assets\mcp_catalog.json',
        'CrystalServer\_internal\webui\app-v5-live.js','CrystalServer\_internal\wasmtime\win32-x86_64\_wasmtime.dll')) {
        # Hash table lookup is case insensitive. Flutter asset identifiers are not.
        Assert-InstallCheck ($files.Keys -ccontains $key -and $files[$key] -ne $emptyDigest)
    }
    $summary.package_files = $files.Count
    $summary.checks.Add('portable-dependencies-and-entrypoints')
    return @{ Files=$files; Dirs=$directories; Bytes=$size }
}

function Assert-NoConflicts {
    $script:stage = 'applications'
    foreach ($name in @('晶体数据处理工具','CrystalServer','crystal_ui')) {
        $running = [Diagnostics.Process]::GetProcessesByName($name)
        try { Assert-InstallCheck ($running.Length -eq 0) }
        finally { foreach ($p in $running) { $p.Dispose() } }
    }
    $script:stage = 'directories'
    $targets = @([IO.Path]::Combine($localAppData,'Programs'),
        [Environment]::GetFolderPath('ProgramFiles'),[Environment]::GetFolderPath('ProgramFilesX86'))
    foreach ($base in $targets) {
        Assert-InstallCheck (-not [string]::IsNullOrWhiteSpace($base))
        foreach ($name in @('CrystalDataToolkit','Crystal Data Toolkit','晶体数据处理工具')) {
            Assert-PlainPath ([IO.Path]::Combine($base,$name)) $true -Absent
        }
    }
    $script:stage = 'shortcuts'
    foreach ($special in @('DesktopDirectory','CommonDesktopDirectory','Programs','CommonPrograms')) {
        $base = [Environment]::GetFolderPath($special)
        Assert-PlainPath $base $true
        foreach ($name in @('晶体数据处理工具','Crystal Data Toolkit','CrystalDataToolkit')) {
            Assert-PlainPath ([IO.Path]::Combine($base,($name+'.lnk'))) $false -Absent
            if ($special -match 'Programs') {
                Assert-PlainPath ([IO.Path]::Combine($base,$name)) $true -Absent
            }
        }
    }
}

function Assert-Registration([switch]$Installed) {
    $script:stage = if ($Installed) { 'registration-identity' } else { 'registration-conflict' }
    $found = $false
    foreach ($hive in @([Microsoft.Win32.RegistryHive]::CurrentUser,[Microsoft.Win32.RegistryHive]::LocalMachine)) {
        foreach ($view in @([Microsoft.Win32.RegistryView]::Registry64,[Microsoft.Win32.RegistryView]::Registry32)) {
            $base = [Microsoft.Win32.RegistryKey]::OpenBaseKey($hive,$view)
            try {
                $key = $base.OpenSubKey($registration,$false)
                if ($null -eq $key) { continue }
                try {
                    Assert-InstallCheck ($Installed -and $hive -eq [Microsoft.Win32.RegistryHive]::CurrentUser)
                    # HKCU may be shared by both registry views. Every observed record must agree.
                    $options = [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames
                    $location = [string]$key.GetValue('InstallLocation','',$options)
                    $command = [string]$key.GetValue('UninstallString','',$options)
                    Assert-InstallCheck ($location.TrimEnd('\') -eq $app -and
                        $command -in @($uninstaller,('"'+$uninstaller+'"')) -and
                        $key.GetValue('DisplayVersion','',$options) -ceq $targetRelease)
                    $inno = $key.GetValue('Inno Setup: App Path',$null,$options)
                    if ($null -ne $inno) { Assert-InstallCheck ($inno.TrimEnd('\') -eq $app) }
                    if ($view -eq [Microsoft.Win32.RegistryView]::Registry64) { $found = $true }
                } finally { $key.Dispose() }
            } finally { $base.Dispose() }
        }
    }
    Assert-InstallCheck ($found -eq [bool]$Installed)
}

function Assert-Installation([switch]$WithSample, [switch]$Removed) {
    $script:stage = if ($Removed) { 'remaining-files' } else { 'installed-files' }
    Assert-PlainPath $app $true
    Assert-PlainPath $data $true
    $pending = [Collections.Generic.Stack[IO.DirectoryInfo]]::new()
    $pending.Push([IO.DirectoryInfo]::new($app))
    $found = @{}
    $extra = @{}
    $count = 0
    while ($pending.Count) {
        foreach ($item in $pending.Pop().EnumerateFileSystemInfos()) {
            $count++
            Assert-InstallCheck ($count -le 20000 -and -not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint))
            Assert-LeafName $item.Name
            $rel = $item.FullName.Substring($app.Length+1)
            if ($item -is [IO.DirectoryInfo]) {
                Assert-InstallCheck ($rel -ceq '工具数据' -or
                    (-not $Removed -and $reference.Dirs.ContainsKey($rel)))
                $pending.Push($item)
            } elseif ($WithSample -and $item.FullName -ceq $retained) {
                Assert-InstallCheck ((Get-FileDigest $retained) -ceq $sampleHash)
            } elseif (-not $Removed -and $reference.Files.ContainsKey($rel)) {
                Assert-InstallCheck ((Get-FileDigest $item.FullName) -ceq $reference.Files[$rel])
                $found.Add($rel,$true)
            } elseif (-not $Removed -and $rel -cin @('unins000.exe','unins000.dat','unins000.msg')) {
                Assert-InstallCheck ($item.Length -gt 0 -and $item.Length -lt 128MB)
                $extra.Add($rel,(Get-FileDigest $item.FullName))
            } else {
                throw 'Unexpected entry'
            }
        }
    }
    if ($WithSample) {
        Assert-PlainPath $retained $false
        Assert-InstallCheck ((Get-FileDigest $retained) -ceq $sampleHash)
    }
    if ($Removed) {
        Assert-InstallCheck ($count -eq 2)
        return
    }
    Assert-InstallCheck ($found.Count -eq $reference.Files.Count -and
        $extra.ContainsKey('unins000.exe') -and $extra.ContainsKey('unins000.dat'))
    Assert-Version ([IO.Path]::Combine($app,$runner))
    $internal = [IO.Path]::Combine($app,'CrystalServer\_internal')
    $index = [IO.File]::ReadAllText([IO.Path]::Combine($internal,'webui\index.html'),$utf8)
    Assert-InstallCheck ($index.Contains('src="app-v5-live.js"') -and
        $index -notmatch 'src\s*=\s*["''](?:\./)?app\.js["'']')
    $versions = @([IO.File]::ReadAllLines([IO.Path]::Combine($internal,'flutter_ui\pubspec.yaml'),$utf8) |
        Where-Object { $_ -cmatch '^version:' })
    Assert-InstallCheck ($versions.Count -eq 1 -and $versions[0].Substring(8).Trim() -ceq $targetPubspec)
    return $extra
}

function Invoke-CheckedProcess([switch]$Uninstall) {
    $argsLine = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOCLOSEAPPLICATIONS /NORESTARTAPPLICATIONS'
    $psi = [Diagnostics.ProcessStartInfo]::new()
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
    $psi.WorkingDirectory = $tempRoot
    $psi.EnvironmentVariables['TEMP'] = $tempRoot
    $psi.EnvironmentVariables['TMP'] = $tempRoot
    Assert-InstallCheck ($ExecuteInstall -and $app -ceq [IO.Path]::Combine($tempRoot,('CDT-V5-'+$runId)))
    Assert-NoConflicts
    if ($Uninstall) {
        # Never execute registry text or take a user-supplied uninstall path.
        Assert-InstallCheck ($summary.setup_started -and $summary.setup_exit -eq 0)
        $latest = Assert-Installation -WithSample
        Assert-InstallCheck ($latest.Count -eq $installedHashes.Count)
        foreach ($key in $installedHashes.Keys) {
            Assert-InstallCheck ($latest[$key] -ceq $installedHashes[$key])
        }
        Assert-Registration -Installed
        $script:stage = 'uninstaller-identity'
        Assert-PlainPath $uninstaller $false
        Assert-InstallCheck ((Get-FileDigest $uninstaller) -ceq $installedHashes['unins000.exe'])
        $summary.checks.Add('same-session-uninstaller')
        $psi.FileName = $uninstaller
        $script:stage = 'uninstall'
    } else {
        Assert-Registration
        $script:stage = 'fresh-directory'
        Assert-PlainPath $app $true
        Assert-InstallCheck ([IO.Directory]::GetFileSystemEntries($app).Length -eq 0)
        $script:stage = 'installer-recheck'
        Assert-PlainPath $setup $false
        Assert-InstallCheck ((Get-FileDigest $setup) -ceq $expected[$installer])
        $psi.FileName = $setup
        $argsLine += ' /SP- /CURRENTUSER /NOICONS /MERGETASKS="!desktopicon" /RESTARTEXITCODE=3010 /DIR="' + $app + '"'
        $script:stage = 'install'
    }
    $psi.Arguments = $argsLine
    $process = [Diagnostics.Process]::Start($psi)
    try {
        if ($Uninstall) { $summary.uninstaller_started = $true } else { $summary.setup_started = $true }
        # On timeout preserve evidence and do not kill a partially running installer.
        Assert-InstallCheck ($process.WaitForExit(600000))
        if ($Uninstall) { $summary.uninstaller_exit = $process.ExitCode }
        else { $summary.setup_exit = $process.ExitCode }
        Assert-InstallCheck ($process.ExitCode -eq 0)
    } finally { $process.Dispose() }
}

$reportStream = $null
$setupStream = $null
try {
    $Manifest = Get-LocalPath $Manifest
    $Report = Get-LocalPath $Report
    Assert-InstallCheck ($Report.EndsWith('.json',[StringComparison]::OrdinalIgnoreCase))
    Assert-PlainPath ([IO.Path]::GetDirectoryName($Report)) $true
    $reportStream = [IO.File]::Open($Report,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write)
    $script:stage = 'windows'
    Assert-InstallCheck ([Environment]::Is64BitProcess -and
        [Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT -and
        [Environment]::OSVersion.Version.Major -eq 10)
    $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    Assert-InstallCheck (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator))
    $summary.checks.Add('non-elevated-x64')
    $script:stage = 'local-paths'
    $folder = [IO.Path]::GetDirectoryName($Manifest)
    $localAppData = Get-LocalPath ([Environment]::GetFolderPath('LocalApplicationData'))
    $tempRoot = Get-LocalPath ([IO.Path]::Combine($localAppData,'Temp'))
    Assert-PlainPath $tempRoot $true
    Assert-InstallCheck ($tempRoot -notmatch '[\[\]{}%]')
    $app = [IO.Path]::Combine($tempRoot,('CDT-V5-'+$runId))
    $uninstaller = [IO.Path]::Combine($app,'unins000.exe')
    $data = [IO.Path]::Combine($app,'工具数据')
    $retained = [IO.Path]::Combine($data,'卸载保留核验.crystalproject')
    Assert-PlainPath $app $true -Absent
    Add-Type -AssemblyName System.IO.Compression
    $expected = Read-Manifest
    $script:stage = 'installer-sha256'
    $setup = [IO.Path]::Combine($folder,$installer)
    Assert-PlainPath $setup $false
    # Deny writes and deletes through setup launch. No path is accepted from the registry.
    $setupStream = [IO.File]::OpenRead($setup)
    Assert-InstallCheck ($setupStream.Length -gt 0 -and $setupStream.Length -le 2GB -and
        (Get-StreamDigest $setupStream) -ceq $expected[$installer])
    $summary.installer_sha256 = $expected[$installer]
    $script:stage = 'installer-version'
    Assert-Version $setup
    $summary.installer_version = $targetVersion.ToString()
    $summary.checks.Add('installer-hash-and-version')
    $reference = Read-Portable ([IO.Path]::Combine($folder,$portable)) $expected[$portable]
    $script:stage = 'disk-space'
    $disk = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($tempRoot))
    Assert-InstallCheck ($disk.AvailableFreeSpace -gt ($reference.Bytes * 2 + 512MB))
    Assert-NoConflicts
    Assert-Registration
    $summary.checks.Add('no-existing-installation-or-shortcuts')
    if ($ExecuteInstall) {
        $script:stage = 'fresh-directory'
        Assert-PlainPath $app $true -Absent
        $created = New-Item -ItemType Directory -Path $app -ErrorAction Stop
        Assert-InstallCheck ($created.FullName -ceq $app)
        $summary.run_id = $runId
        Invoke-CheckedProcess
        Assert-Registration -Installed
        Assert-NoConflicts
        $installedHashes = Assert-Installation
        $summary.checks.Add('registered-install-and-portable-parity')
        $script:stage = 'synthetic-project'
        $source = [IO.Path]::Combine($app,$sample)
        Assert-PlainPath $source $false
        Assert-PlainPath $data $true
        Assert-PlainPath $retained $false -Absent
        [IO.File]::Copy($source,$retained,$false)
        Assert-InstallCheck ((Get-FileDigest $retained) -ceq $sampleHash)
        $summary.sample_sha256 = $sampleHash
        $summary.checks.Add('synthetic-project-only')
        Invoke-CheckedProcess -Uninstall
        # Inno may remove its own file asynchronously. Inspect, never clean up.
        $script:stage = 'uninstall-completion'
        for ($i=0; $i -lt 60; $i++) {
            Assert-PlainPath $app $true
            if ([IO.Directory]::GetFileSystemEntries($app,'unins000.*').Length -eq 0) { break }
            Start-Sleep -Milliseconds 500
        }
        Assert-Registration
        Assert-NoConflicts
        Assert-Installation -WithSample -Removed
        $summary.sample_retained = $true
        $summary.checks.Add('registration-cleared-and-project-unchanged')
    }
    $summary.passed = $true
} catch {
    # Do not serialize personal paths, registry contents, native output or exception strings.
    $summary.failure = $script:stage
} finally {
    if ($null -ne $setupStream) { $setupStream.Dispose() }
    if ($null -ne $reportStream) {
        try {
            $bytes = $utf8.GetBytes(($summary | ConvertTo-Json -Depth 4))
            $reportStream.Write($bytes,0,$bytes.Length)
        } catch {
            $summary.passed = $false
            $summary.failure = 'report-write'
        } finally { $reportStream.Dispose() }
    }
}
if (-not $summary.passed) {
    Write-Output ('FAIL '+$summary.failure)
    exit 1
}
Write-Output ('PASS '+$summary.mode)
exit 0
