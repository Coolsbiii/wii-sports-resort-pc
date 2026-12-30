# Command-line front end for the save tool (Saves.ps1 beside it has the functions;
# Launch.ps1 loads them straight into its window).
#
#   saves-cli.ps1 -List
#   saves-cli.ps1 -BackupNow [-Label "before-hockey"]
#   saves-cli.ps1 -Restore <backup id>
#   saves-cli.ps1 -Fresh
#   saves-cli.ps1 -Prepare current|fresh|<backup id>
#
# -Play defaults to the folder holding wii-recomp(.exe): this script's own folder in the
# play directory, or ..\play from the repository's scripts folder.
param(
  [string]$Play = '',
  [switch]$List,
  [switch]$BackupNow,
  [string]$Label = 'manual',
  [string]$Restore = '',
  [switch]$Fresh,
  [string]$Prepare = ''
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Saves.ps1')

if (-not $Play) {
  if ((Test-Path -LiteralPath (Join-Path $PSScriptRoot 'wii-recomp.exe')) -or (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'wii-recomp'))) {
    $Play = $PSScriptRoot
  } else {
    $Play = Join-Path (Split-Path -Parent $PSScriptRoot) 'play'
  }
}
if (Test-Path -LiteralPath $Play) { $Play = (Resolve-Path -LiteralPath $Play).Path } else { $Play = [IO.Path]::GetFullPath($Play) }

if ($BackupNow) {
  $id = New-SaveBackup $Play $Label
  if ($id) { Write-Output "BACKUP $id" } else { Write-Output 'BACKUP none (no save files yet)' }
}
if ($Restore) {
  $safety = Restore-SaveBackup $Play $Restore
  Write-Output "RESTORED $Restore (safety ${safety})"
}
if ($Fresh) {
  $safety = New-FreshSave $Play
  Write-Output "FRESH (safety ${safety})"
}
if ($Prepare) {
  $safety = Prepare-SaveForLaunch $Play $Prepare
  Write-Output "PREPARED $Prepare (safety ${safety})"
}
if ($List -or (-not $BackupNow -and -not $Restore -and -not $Fresh -and -not $Prepare)) {
  Show-SaveState $Play
}
