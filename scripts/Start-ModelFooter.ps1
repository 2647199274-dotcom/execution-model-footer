param(
    [switch]$Check,
    [switch]$Rebuild,
    [string]$ProfileRoot = $env:CODEX_HOME,
    [string]$AppDataPath,
    [string]$AppPath,
    [string]$CliPath
)
$ErrorActionPreference = 'Stop'
if (!$ProfileRoot) { $ProfileRoot = Join-Path $HOME '.codex' }
if (!$AppPath) {
    $package = Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1
    if (!$package) { throw 'Specify -AppPath and -CliPath for your installation.' }
    $dir = Join-Path $package.InstallLocation 'app'
    foreach ($name in 'ChatGPT.exe','Codex.exe') {
        $candidate = Join-Path $dir $name
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { $AppPath = $candidate; break }
    }
    if (!$AppPath) { throw 'Desktop executable not found. Specify -AppPath.' }
}
if (!$CliPath) { $CliPath = Join-Path (Split-Path $AppPath) 'resources\codex.exe' }
foreach ($file in $AppPath,$CliPath) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing executable: $file" }
}
$filter = Join-Path $PSScriptRoot 'ModelFilter.exe'
if ($Rebuild -or !(Test-Path -LiteralPath $filter)) {
    $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    if (!(Test-Path -LiteralPath $csc)) { throw 'Requires the .NET Framework 4.x C# compiler.' }
    & $csc /nologo /optimize+ /target:exe /r:System.Web.Extensions.dll "/out:$filter" (Join-Path $PSScriptRoot 'ModelFilter.cs')
    if ($LASTEXITCODE) { throw 'Compilation failed.' }
}
$old = @($env:CODEX_HOME,$env:FOOTER_REAL_CODEX,$env:CODEX_CLI_PATH)
try {
    $env:CODEX_HOME = (Resolve-Path -LiteralPath $ProfileRoot).Path
    $env:FOOTER_REAL_CODEX = (Resolve-Path -LiteralPath $CliPath).Path
    $env:CODEX_CLI_PATH = $filter
    if ($Check) {
        & $filter --version
        if ($LASTEXITCODE) { throw 'CLI check failed.' }
    } else {
        $opts = @{FilePath=$AppPath; WorkingDirectory=(Split-Path $AppPath)}
        if ($AppDataPath) {
            $dir = (Resolve-Path -LiteralPath $AppDataPath).Path
            $opts.ArgumentList = '"--user-data-dir=' + $dir + '"'
        }
        Start-Process @opts
    }
} finally {
    $env:CODEX_HOME,$env:FOOTER_REAL_CODEX,$env:CODEX_CLI_PATH = $old
}
