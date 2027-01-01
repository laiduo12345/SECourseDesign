# Run on the operator's PC. Use the existing personal OpenSSH configuration.
[CmdletBinding()]
param(
    [string] $Server = $env:DEVFORUM_SSH_HOST,
    [string] $Destination = (Join-Path $HOME 'DevForumBackups'),
    [string] $Backup = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Publish-DevForumBackup {
    param([string] $TemporaryFile, [string] $FinalFile, [string] $ExpectedChecksum)
    if ((Get-FileHash -LiteralPath $TemporaryFile -Algorithm SHA256).Hash -ne $ExpectedChecksum) {
        throw 'Backup checksum verification failed.'
    }
    # Move fails rather than replacing a local copy created by another operator.
    [IO.File]::Move($TemporaryFile, $FinalFile)
}

if ($MyInvocation.InvocationName -eq '.') { return }

if ($Server -notmatch '\A([a-zA-Z0-9_][a-zA-Z0-9_.-]*@)?[a-zA-Z0-9_][a-zA-Z0-9_.-]*\z') {
    throw 'Specify -Server with the SSH alias of the operator account.'
}
if (-not [IO.Path]::IsPathRooted($Destination)) {
    throw 'Choose an absolute destination outside Git worktrees.'
}
$folder = [IO.DirectoryInfo]::new($Destination)
for ($dir = $folder; $null -ne $dir; $dir = $dir.Parent) {
    if ((Test-Path -LiteralPath (Join-Path $dir.FullName '.git')) -or
        ($dir.Exists -and ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint))) {
        throw 'Choose a directory outside Git worktrees, without symlinks or junctions.'
    }
}
$remote = '/opt/devforum/backups'
$options = @('-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=15', '-o', 'ForwardAgent=no')
if (-not $Backup) {
    $latest = & ssh @options $Server "cd $remote && ls -1 *.dump.sha256 | sort -r | head -1"
    if ($LASTEXITCODE -ne 0 -or $latest -isnot [string] -or -not $latest.EndsWith('.sha256')) {
        throw 'Could not find a complete backup on the server.'
    }
    $Backup = [IO.Path]::GetFileNameWithoutExtension($latest)
}
if ($Backup -cnotmatch '\A[0-9]{8}T[0-9]{6}Z-[0-9]+-[0-9]+\.dump\z') {
    throw 'Unexpected backup name.'
}
$record = & ssh @options $Server "cat $remote/$Backup.sha256"
if ($LASTEXITCODE -ne 0 -or $record -isnot [string] -or
    $record -cnotmatch ('\A([0-9a-f]{64})  ' + [regex]::Escape($Backup) + '\z')) {
    throw 'Missing or invalid checksum.'
}
$expected = $Matches[1]
$folder.Create()
$final = Join-Path $folder.FullName $Backup
if (Test-Path -LiteralPath $final) {
    if ((Get-FileHash -LiteralPath $final -Algorithm SHA256).Hash -ne $expected) {
        throw 'Existing copy differs. Select another destination to preserve both files.'
    }
    Write-Output "Already verified: $final"
    return
}
$partial = Join-Path $folder.FullName ("$Backup." + [guid]::NewGuid().ToString('N') + '.partial')
try {
    & scp @options -q "${Server}:$remote/$Backup" $partial
    if ($LASTEXITCODE -ne 0) {
        throw 'Backup download failed.'
    }
    Publish-DevForumBackup $partial $final $expected
    Write-Output "Verified: $final"
}
finally {
    if (Test-Path -LiteralPath $partial -PathType Leaf) {
        Remove-Item -LiteralPath $partial
    }
}
