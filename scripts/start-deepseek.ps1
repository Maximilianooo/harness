param(
    [ValidateSet('flash', 'pro')][string]$Model = 'flash',
    [switch]$Smoke,
    [string]$CodexPath,
    [switch]$CheckInstallation
)
$ErrorActionPreference = 'Stop'

function Resolve-CodexExecutable {
    param([string]$ExplicitPath)
    if ($ExplicitPath) {
        if (-not (Test-Path -LiteralPath $ExplicitPath -PathType Leaf)) {
            throw "Codex executable does not exist: $ExplicitPath"
        }
        return (Resolve-Path -LiteralPath $ExplicitPath).Path
    }
    $command = Get-Command codex -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($command) { return $command.Source }

    # Codex Desktop bundles its CLI in a versioned directory outside PATH.
    $localAppData = $env:LOCALAPPDATA
    if (-not $localAppData) {
        $localAppData = [Environment]::GetFolderPath('LocalApplicationData')
    }
    if ($localAppData) {
        $binDirectory = Join-Path $localAppData 'OpenAI\Codex\bin'
        $directExecutable = Join-Path $binDirectory 'codex.exe'
        if (Test-Path -LiteralPath $directExecutable -PathType Leaf) {
            return $directExecutable
        }
        if (Test-Path -LiteralPath $binDirectory -PathType Container) {
            $versions = Get-ChildItem -LiteralPath $binDirectory -Directory |
                Sort-Object LastWriteTime -Descending
            foreach ($version in $versions) {
                $candidateExecutable = Join-Path $version.FullName 'codex.exe'
                if (Test-Path -LiteralPath $candidateExecutable -PathType Leaf) {
                    return $candidateExecutable
                }
            }
        }
    }
    throw 'Codex CLI was not found. Install/open Codex Desktop, or pass -CodexPath with the full path to codex.exe.'
}

$codexExecutable = Resolve-CodexExecutable -ExplicitPath $CodexPath
if ($CheckInstallation) {
    Write-Output "Codex executable: $codexExecutable"
    & $codexExecutable --version
    if ($LASTEXITCODE -ne 0) { throw "Codex exited with code $LASTEXITCODE" }
    return
}
$profileName = 'harness-deepseek-' + $Model
if (-not $env:DEEPSEEK_API_KEY) {
    $secureKey = Read-Host 'DeepSeek API key (hidden, current terminal only)' -AsSecureString
    $env:DEEPSEEK_API_KEY = [System.Net.NetworkCredential]::new('', $secureKey).Password
    $secureKey.Dispose()
}
if (-not $env:DEEPSEEK_API_KEY) { throw 'DeepSeek API key is empty' }
if ($Smoke) {
    # Empty workspace, no repository context, no tool use requested.
    $smokeDir = Join-Path ([IO.Path]::GetTempPath()) ('harness-deepseek-smoke-' + [Guid]::NewGuid().ToString('N'))
    [IO.Directory]::CreateDirectory($smokeDir) | Out-Null
    & $codexExecutable exec --profile $profileName --cd $smokeDir --skip-git-repo-check --sandbox read-only --ephemeral `
        -c 'approval_policy="never"' -c 'agents.enabled=false' -c 'features.shell_tool=false' `
        -c 'features.apps=false' -c 'features.plugins=false' -c 'project_doc_max_bytes=0' `
        'Do not call tools or inspect files. Reply with exactly DEEPSEEK_OK.'
} else {
    & $codexExecutable --profile $profileName
}
if ($LASTEXITCODE -ne 0) { throw "Codex exited with code $LASTEXITCODE" }
