# Wii Sports Resort save tool: lists the game's saves, makes timestamped backups, restores
# a backup, and prepares the save before a launch (keep it, restore one, or a fresh
# Wii-style save).
#
# Where the saves live is the pinned runtime's own rule (recomp/runtime/main.c
# use_folders_beside): WII_RECOMP_SAVES if set and non-empty, else the "saves" folder beside
# wii-recomp.exe -- play/saves for the zip. Inside it the runtime writes the Wii paths
# as folders (/title/00010000/524d4b45/data/saveA.bin -> <saves>/title/.../saveA.bin).
# Backups live beside the saves folder in <play>/save-backups/<yyyyMMdd-HHmmss>-<reason>/,
# each holding a copy of the saves tree in saves/ and a backup.txt manifest.
#
# Every operation that changes the live save first backs it up and checks the copy against
# the original; nothing is deleted before that copy exists on disk. Launch.ps1 dot-sources
# this file for its functions; saves-cli.ps1 is the command-line front end.

function Get-SavesFolder([string]$play) {
  $chosen = [Environment]::GetEnvironmentVariable('WII_RECOMP_SAVES')
  if ($chosen -and $chosen.Trim()) { return $chosen }
  return (Join-Path $play 'saves')
}

# Every file under a saves tree as objects with a forward-slash relative path. Temp and
# half-written files are skipped (the runtime writes a temporary ".name.part" before
# renaming it, see files_write_whole in files.c).
function Get-SaveTreeFiles([string]$folder) {
  $list = @()
  if (-not (Test-Path -LiteralPath $folder)) { return $list }
  $root = (Resolve-Path -LiteralPath $folder).Path.TrimEnd('\', '/')
  $items = Get-ChildItem -LiteralPath $root -Recurse -File -Force -ErrorAction SilentlyContinue
  foreach ($item in @($items)) {
    $rel = $item.FullName.Substring($root.Length).TrimStart('\', '/').Replace('\', '/')
    if ($rel -like '*.part') { continue }
    $list += [pscustomobject]@{ Path = $rel; Length = $item.Length; Modified = $item.LastWriteTime }
  }
  return $list
}

function Get-SaveSummary([string]$folder) {
  $files = @(Get-SaveTreeFiles $folder)
  $bytes = 0
  $newest = $null
  foreach ($file in $files) {
    $bytes += $file.Length
    if ($null -eq $newest -or $file.Modified -gt $newest) { $newest = $file.Modified }
  }
  return [pscustomobject]@{
    Exists = (Test-Path -LiteralPath $folder)
    Files = $files
    Count = $files.Count
    Bytes = $bytes
    Newest = $newest
  }
}

function Copy-SaveTree([string]$from, [string]$to) {
  New-Item -ItemType Directory -Path $to -Force | Out-Null
  if (-not (Test-Path -LiteralPath $from)) { return }
  $root = (Resolve-Path -LiteralPath $from).Path
  $dirs = Get-ChildItem -LiteralPath $root -Recurse -Directory -Force -ErrorAction SilentlyContinue
  foreach ($dir in @($dirs)) {
    $rel = $dir.FullName.Substring($root.Length).TrimStart('\', '/')
    New-Item -ItemType Directory -Path (Join-Path $to $rel) -Force | Out-Null
  }
  $files = Get-ChildItem -LiteralPath $root -Recurse -File -Force -ErrorAction SilentlyContinue
  foreach ($file in @($files)) {
    $rel = $file.FullName.Substring($root.Length).TrimStart('\', '/')
    $dest = Join-Path $to $rel
    $parent = Split-Path -Parent $dest
    if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    Copy-Item -LiteralPath $file.FullName -Destination $dest -Force
  }
}

# Same relative paths, same lengths, nothing missing and nothing extra: a copy that matched
# this is the backup the delete rules wait for.
function Test-SaveCopy([string]$a, [string]$b) {
  $fa = @(Get-SaveTreeFiles $a)
  $fb = @(Get-SaveTreeFiles $b)
  if ($fa.Count -ne $fb.Count) { return $false }
  $sizes = @{}
  foreach ($file in $fa) { $sizes[$file.Path] = $file.Length }
  foreach ($file in $fb) {
    if (-not $sizes.ContainsKey($file.Path)) { return $false }
    if ($sizes[$file.Path] -ne $file.Length) { return $false }
  }
  return $true
}

# Copies the live saves into <play>/save-backups/<stamp>-<reason> and returns the backup's
# id, or '' when there are no save files yet. Throws (changing nothing) if the copy fails
# its check.
function New-SaveBackup([string]$play, [string]$reason = 'manual') {
  $saves = Get-SavesFolder $play
  $state = Get-SaveSummary $saves
  if (-not $state.Exists -or $state.Count -eq 0) { return '' }
  $root = Join-Path $play 'save-backups'
  if (-not (Test-Path -LiteralPath $root)) { New-Item -ItemType Directory -Path $root -Force | Out-Null }
  $label = ($reason -replace '[^A-Za-z0-9]+', '-').Trim('-').ToLower()
  if (-not $label) { $label = 'backup' }
  $stamp = [DateTime]::Now.ToString('yyyyMMdd-HHmmss')
  $id = "$stamp-$label"
  $n = 2
  while (Test-Path -LiteralPath (Join-Path $root $id)) { $id = "$stamp-$label-$n"; $n++ }
  $temp = Join-Path $root (".tmp-$id")
  $target = Join-Path $temp 'saves'
  if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Recurse -Force }
  Copy-SaveTree $saves $target
  if (-not (Test-SaveCopy $saves $target)) {
    Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
    throw "Backing up the save failed: the copy didn't match. Nothing was changed."
  }
  $copy = Get-SaveSummary $target
  $lines = @(
    'Wii Sports Resort save backup',
    ('created: ' + [DateTime]::Now.ToString('yyyy-MM-dd HH:mm:ss')),
    ('reason: ' + $reason),
    ('files: ' + $copy.Count),
    ('bytes: ' + $copy.Bytes),
    ('saves folder: ' + $saves)
  )
  [IO.File]::WriteAllLines((Join-Path $temp 'backup.txt'), $lines)
  Move-Item -LiteralPath $temp -Destination (Join-Path $root $id)
  return $id
}

# Newest first. Reads each backup.txt for the time and reason; a backup without one is
# still listed from its folder.
function Get-SaveBackups([string]$play) {
  $root = Join-Path $play 'save-backups'
  $list = @()
  if (-not (Test-Path -LiteralPath $root)) { return $list }
  $dirs = Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue
  foreach ($dir in @($dirs)) {
    if ($dir.Name.StartsWith('.tmp-')) { continue }
    $folder = Join-Path $dir.FullName 'saves'
    if (-not (Test-Path -LiteralPath $folder)) { continue }
    $state = Get-SaveSummary $folder
    $reason = ''
    $created = $dir.LastWriteTime
    $manifest = Join-Path $dir.FullName 'backup.txt'
    if (Test-Path -LiteralPath $manifest) {
      foreach ($line in [IO.File]::ReadAllLines($manifest)) {
        if ($line.StartsWith('created: ')) {
          $parsed = [DateTime]::MinValue
          if ([DateTime]::TryParse($line.Substring(9).Trim(), [ref]$parsed)) { $created = $parsed }
        } elseif ($line.StartsWith('reason: ')) {
          $reason = $line.Substring(8).Trim()
        }
      }
    }
    $list += [pscustomobject]@{
      Id = $dir.Name
      Created = $created
      Reason = $reason
      FileCount = $state.Count
      Bytes = $state.Bytes
      Path = $dir.FullName
    }
  }
  return @($list | Sort-Object Created, Id -Descending)
}

# Puts a backup back as the live save. The live save is backed up and checked first; the
# backup is staged and checked before the live folder is moved aside, and the move is put
# back if the swap fails. Returns the safety backup's id (or '' if there was no live save).
function Restore-SaveBackup([string]$play, [string]$id) {
  $root = Join-Path $play 'save-backups'
  $source = Join-Path $root $id
  $backupSaves = Join-Path $source 'saves'
  if (-not (Test-Path -LiteralPath $backupSaves)) { throw "There is no backup called '$id'." }
  $saves = Get-SavesFolder $play
  $safety = New-SaveBackup $play ("before-restore-" + $id)
  $stage = $saves + '.restore-tmp'
  if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
  Copy-SaveTree $backupSaves $stage
  if (-not (Test-SaveCopy $backupSaves $stage)) {
    Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
    throw "Restoring '$id' failed: the copied save didn't match the backup. The current save is untouched."
  }
  $old = $saves + '.old'
  if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Recurse -Force }
  if (Test-Path -LiteralPath $saves) { Move-Item -LiteralPath $saves -Destination $old }
  try {
    Move-Item -LiteralPath $stage -Destination $saves
  } catch {
    if (Test-Path -LiteralPath $old) { Move-Item -LiteralPath $old -Destination $saves -ErrorAction SilentlyContinue }
    throw
  }
  if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Recurse -Force }
  return $safety
}

# Backs up the live save, checks it, then starts over with an empty saves folder: the
# runtime makes the Wii's system files again and the game makes a new save, as on a Wii
# that never played it. Returns the safety backup's id (or '' if there was nothing to save).
function New-FreshSave([string]$play) {
  $saves = Get-SavesFolder $play
  $safety = New-SaveBackup $play 'before-fresh'
  if (Test-Path -LiteralPath $saves) { Remove-Item -LiteralPath $saves -Recurse -Force }
  New-Item -ItemType Directory -Path $saves -Force | Out-Null
  return $safety
}

# What a launch asks for: 'current' (leave the save), 'fresh', or a backup id (with or
# without a 'backup:' prefix). Returns the safety backup's id when the save was changed.
function Prepare-SaveForLaunch([string]$play, [string]$choice) {
  if (-not $choice -or $choice -eq 'current') { return '' }
  if ($choice -eq 'fresh') { return (New-FreshSave $play) }
  $id = $choice
  if ($id.StartsWith('backup:')) { $id = $id.Substring(7) }
  return (Restore-SaveBackup $play $id)
}

function Show-SaveState([string]$play) {
  $saves = Get-SavesFolder $play
  $state = Get-SaveSummary $saves
  if (-not $state.Exists -or $state.Count -eq 0) {
    Write-Host "Save data: none yet (the game makes it on its first start)."
    Write-Host "Saves folder: $saves"
  } else {
    Write-Host ("Save data: {0} files, {1} bytes, newest {2:yyyy-MM-dd HH:mm:ss}" -f $state.Count, $state.Bytes, $state.Newest)
    Write-Host "Saves folder: $saves"
    foreach ($file in @($state.Files | Sort-Object Path)) {
      Write-Host ("  {0}  {1} bytes  {2:yyyy-MM-dd HH:mm}" -f $file.Path, $file.Length, $file.Modified)
    }
  }
  $backups = @(Get-SaveBackups $play)
  Write-Host ("Backups: {0}" -f $backups.Count)
  foreach ($backup in $backups) {
    Write-Host ("  {0}  {1:yyyy-MM-dd HH:mm:ss}  {2} files  {3} bytes  {4}" -f $backup.Id, $backup.Created, $backup.FileCount, $backup.Bytes, $backup.Reason)
  }
}
