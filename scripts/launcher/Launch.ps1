# Wii Sports Resort launcher: a small settings window, then the game with those settings.
# The settings are kept in launcher.ini beside this script; the controller attachments and
# the MotionPlus switch are written into controllers.ini, so nothing is hand-edited. The
# defaults are what the port does without a launcher: 2x (how the build was made),
# windowed, sound on, no attachment, MotionPlus on every remote.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$play = $PSScriptRoot
$configPath = Join-Path $play 'launcher.ini'
$controllersPath = Join-Path $play 'controllers.ini'

# The save tool (Saves.ps1 beside this script): lists, backs up and restores the game's
# saves. Older builds don't carry it, so the save rows only show when it's here.
$savesScript = Join-Path $play 'Saves.ps1'
if (Test-Path -LiteralPath $savesScript) { . $savesScript }

# A scale the runtime accepts, from 1 (the Wii's own) to 4, or a fraction such as 5/2
# (gx_draw.c's WII_RECOMP_SCALE).
$pictures = @(
  @{ Label = 'Wii native (1x)'; Value = '1' },
  @{ Label = '2x (as built)'; Value = '2/1' },
  @{ Label = '2.5x'; Value = '5/2' },
  @{ Label = '3x (as built)'; Value = '3/1' },
  @{ Label = '4x (default, sharpest)'; Value = '4' }
)
$attachments = @('none', 'nunchuk', 'classic')
$profiles = @('default', 'tennis', 'bowl', 'golf', 'sword', 'spin')
$framerates = @('60', '30', '0')

$settings = @{
  picture = '4'
  fullscreen = 'no'
  sound = 'yes'
  motionplus = 'yes'
  profile = 'default'
  framelimit = '60'
  player1 = 'none'
  player2 = 'none'
  player3 = 'none'
  player4 = 'none'
}

function Read-Config {
  if (-not (Test-Path $configPath)) { return }
  foreach ($line in [IO.File]::ReadAllLines($configPath)) {
    $content = ($line -replace '#.*$', '').Trim()
    if (-not $content) { continue }
    $parts = $content -split '=', 2
    if ($parts.Count -ne 2) { continue }
    $key = $parts[0].Trim().ToLower()
    $value = $parts[1].Trim().ToLower()
    switch ($key) {
      'picture'    { if ($pictures.Value -contains $value) { $settings.picture = $value } }
      'fullscreen' { if ($value -in 'yes', 'no') { $settings.fullscreen = $value } }
      'sound'      { if ($value -in 'yes', 'no') { $settings.sound = $value } }
      'motionplus' { if ($value -in 'yes', 'no') { $settings.motionplus = $value } }
      'profile'    { if ($profiles -contains $value) { $settings.profile = $value } }
      'framelimit' { if ($framerates -contains $value) { $settings.framelimit = $value } }
      'player1'    { if ($attachments -contains $value) { $settings.player1 = $value } }
      'player2'    { if ($attachments -contains $value) { $settings.player2 = $value } }
      'player3'    { if ($attachments -contains $value) { $settings.player3 = $value } }
      'player4'    { if ($attachments -contains $value) { $settings.player4 = $value } }
    }
  }
}

function Save-Config {
  $lines = @(
    '# Wii Sports Resort launcher settings. Delete this file to go back to the defaults.',
    "# picture is a scale from 1 (the Wii's own) to 4: 1, 2/1 (how this build was made), 5/2, 3/1 or 4.",
    "picture = $($settings.picture)",
    "fullscreen = $($settings.fullscreen)",
    "sound = $($settings.sound)",
    "motionplus = $($settings.motionplus)",
    "profile = $($settings.profile)",
    "# framelimit is WII_RECOMP_FPS_LIMIT: 60 (the game's own), 30, or 0 for unlimited.",
    "framelimit = $($settings.framelimit)"
  )
  for ($p = 1; $p -le 4; $p++) { $lines += "player$p = $($settings["player$p"])" }
  [IO.File]::WriteAllLines($configPath, $lines)
}

# Sets one key in a section of the runtime's controllers.ini. The file the game writes has
# every setting commented out at its default, so a commented line is the one to fill in;
# everything else (key bindings, the other players) is left exactly as it is. The runtime
# names the line and stops on a line it can't read, which is why the value is checked here.
function Set-ControllerSetting([string]$section, [string]$key, [string]$value) {
  $lines = @()
  if (Test-Path $controllersPath) { $lines = [IO.File]::ReadAllLines($controllersPath) }
  $out = New-Object System.Collections.Generic.List[string]
  $inside = $false
  $done = $false
  foreach ($line in $lines) {
    $content = $line.Trim()
    if ($content.StartsWith('[')) {
      if ($inside -and -not $done) { $out.Add("$key = $value"); $done = $true }
      $inside = ($content -eq "[$section]")
      $out.Add($line)
      continue
    }
    if ($inside -and -not $done -and $content -match "^#?\s*$key\s*=") {
      $out.Add("$key = $value")
      $done = $true
      continue
    }
    $out.Add($line)
  }
  if ($inside -and -not $done) { $out.Add("$key = $value"); $done = $true }
  if (-not $done) { $out.Add("[$section]"); $out.Add("$key = $value") }
  [IO.File]::WriteAllLines($controllersPath, $out)
}

function Apply-Controllers {
  for ($p = 1; $p -le 4; $p++) {
    Set-ControllerSetting "player$p" 'attachment' $settings["player$p"]
    Set-ControllerSetting "player$p" 'motionplus' $settings.motionplus
  }
}

function Start-Game {
  $exe = Join-Path $play 'wii-recomp.exe'
  if (-not (Test-Path $exe)) { throw "wii-recomp.exe isn't here. Run scripts\setup-windows.ps1 -Fetch first." }
  $game = Get-ChildItem (Join-Path $play 'games') -Filter '*.wrd' -ErrorAction SilentlyContinue | Select-Object -First 1
  if (-not $game) { throw 'No game image in games\. Run scripts\setup-windows.ps1 -Fetch first.' }

  # The runtime's switches: WII_RECOMP_SCALE picks the picture's size, WII_RECOMP_FULLSCREEN
  # any value but 0 starts full screen, and WII_RECOMP_MUTE is read as "set at all" -- so
  # it is removed from the environment when the sound should play.
  $env:WII_RECOMP_SCALE = $settings.picture
  # The swing profile goes both ways: the runtime reads it from wsr-swing.ini beside the
  # game, and the environment overrides the file, so the two always agree.
  Set-Content -Path (Join-Path $play 'wsr-swing.ini') -Value ("profile = " + $settings.profile) -Encoding ASCII
  $env:WII_RECOMP_SWING_PROFILE = $settings.profile
  # Frame rate: the runtime's WII_RECOMP_FPS_LIMIT. 60 is the game's own timing; 0 runs the
  # game loop as fast as the PC draws and the window title shows the fps as it climbs.
  $env:WII_RECOMP_FPS_LIMIT = $settings.framelimit
  if ($settings.fullscreen -eq 'yes') { $env:WII_RECOMP_FULLSCREEN = '1' }
  else { Remove-Item Env:\WII_RECOMP_FULLSCREEN -ErrorAction SilentlyContinue }
  if ($settings.sound -eq 'no') { $env:WII_RECOMP_MUTE = '1' }
  else { Remove-Item Env:\WII_RECOMP_MUTE -ErrorAction SilentlyContinue }

  Start-Process -FilePath $exe -ArgumentList "games\$($game.Name)" -WorkingDirectory $play
}

Read-Config

$form = New-Object System.Windows.Forms.Form
$form.Text = 'Wii Sports Resort'
$form.StartPosition = 'CenterScreen'
$form.AutoSize = $true
$form.AutoSizeMode = 'GrowAndShrink'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false
$form.Padding = New-Object System.Windows.Forms.Padding -ArgumentList 12
$form.Font = New-Object System.Drawing.Font -ArgumentList 'Segoe UI', 10

$grid = New-Object System.Windows.Forms.TableLayoutPanel
$grid.ColumnCount = 2
$grid.AutoSize = $true
$grid.AutoSizeMode = 'GrowAndShrink'
$form.Controls.Add($grid)

$script:row = 0
function Add-Row([string]$text, $control) {
  $label = New-Object System.Windows.Forms.Label
  $label.Text = $text
  $label.AutoSize = $true
  $label.Margin = New-Object System.Windows.Forms.Padding -ArgumentList 0, 4, 16, 4
  $control.Margin = New-Object System.Windows.Forms.Padding -ArgumentList 0, 4, 0, 4
  $script:grid.Controls.Add($label, 0, $script:row)
  $script:grid.Controls.Add($control, 1, $script:row)
  $script:row += 1
}

function New-Choice([string]$selected, [string[]]$options) {
  $box = New-Object System.Windows.Forms.ComboBox
  $box.DropDownStyle = 'DropDownList'
  $box.Width = 220
  # The items go in first: setting SelectedIndex on an empty combo throws ("Value of '0'
  # is not valid for 'SelectedIndex'") and the launcher never opens.
  for ($i = 0; $i -lt $options.Count; $i++) { [void]$box.Items.Add($options[$i]) }
  if ($box.Items.Count -gt 0) { $box.SelectedIndex = 0 }
  for ($i = 0; $i -lt $options.Count; $i++) {
    if ($options[$i] -eq $selected) { $box.SelectedIndex = $i }
  }
  return $box
}

$pictureBox = New-Object System.Windows.Forms.ComboBox
$pictureBox.DropDownStyle = 'DropDownList'
$pictureBox.Width = 220
foreach ($option in $pictures) { [void]$pictureBox.Items.Add($option.Label) }
$pictureBox.SelectedIndex = 0
for ($i = 0; $i -lt $pictures.Count; $i++) {
  if ($pictures[$i].Value -eq $settings.picture) { $pictureBox.SelectedIndex = $i }
}

$fullscreenBox = New-Object System.Windows.Forms.CheckBox
$fullscreenBox.Text = 'Start full screen (F11 or Alt+Enter switches it in the game)'
$fullscreenBox.AutoSize = $true
$fullscreenBox.Checked = ($settings.fullscreen -eq 'yes')

$soundBox = New-Object System.Windows.Forms.CheckBox
$soundBox.Text = 'Sound (clear it to mute)'
$soundBox.AutoSize = $true
$soundBox.Checked = ($settings.sound -eq 'yes')

$motionPlusBox = New-Object System.Windows.Forms.CheckBox
$motionPlusBox.Text = 'MotionPlus on every remote (Wii Sports Resort needs it)'
$motionPlusBox.AutoSize = $true
$motionPlusBox.Checked = ($settings.motionplus -eq 'yes')

Add-Row 'Picture size' $pictureBox
Add-Row '' $fullscreenBox
Add-Row '' $soundBox
Add-Row '' $motionPlusBox
for ($p = 1; $p -le 4; $p++) {
  Add-Row "Player $p's remote" (New-Choice $settings["player$p"] $attachments)
}
Add-Row 'Swing profile' (New-Choice $settings.profile $profiles)
Add-Row 'Frame rate (60, 30, 0 = unlimited)' (New-Choice $settings.framelimit $framerates)

# Save data: pick what the next Play starts from (the current save, a backup to restore, or
# a fresh Wii save) and back up on demand. Restoring or starting fresh always backs up and
# checks the current save first.
$script:saveChoices = @()
$script:saveCombo = $null
$script:saveInfo = $null
if (Get-Command Get-SaveBackups -ErrorAction SilentlyContinue) {
  $script:saveCombo = New-Object System.Windows.Forms.ComboBox
  $script:saveCombo.DropDownStyle = 'DropDownList'
  $script:saveCombo.Width = 360

  $script:saveInfo = New-Object System.Windows.Forms.Label
  $script:saveInfo.AutoSize = $true

  $saveButton = New-Object System.Windows.Forms.Button
  $saveButton.Text = 'Back up save now'
  $saveButton.AutoSize = $true

  $savePanel = New-Object System.Windows.Forms.FlowLayoutPanel
  $savePanel.AutoSize = $true
  $savePanel.Controls.Add($saveButton)

  function Update-SaveRows([int]$keep = 0) {
    $script:saveChoices = @('current', 'fresh')
    $script:saveCombo.Items.Clear()
    [void]$script:saveCombo.Items.Add('Keep the current save')
    [void]$script:saveCombo.Items.Add('Fresh Wii save (new game) - current save is backed up first')
    foreach ($backup in @(Get-SaveBackups $play)) {
      [void]$script:saveCombo.Items.Add(("Restore {0:yyyy-MM-dd HH:mm} - {1} ({2} files)" -f $backup.Created, $backup.Reason, $backup.FileCount))
      $script:saveChoices += ('backup:' + $backup.Id)
    }
    if ($keep -lt 0 -or $keep -ge $script:saveCombo.Items.Count) { $keep = 0 }
    $script:saveCombo.SelectedIndex = $keep
    $state = Get-SaveSummary (Get-SavesFolder $play)
    if (-not $state.Exists -or $state.Count -eq 0) {
      $script:saveInfo.Text = 'Current save: none yet (the game makes one on its first start).'
    } else {
      $script:saveInfo.Text = ("Current save: {0} files, {1} bytes, last written {2:yyyy-MM-dd HH:mm}" -f $state.Count, $state.Bytes, $state.Newest)
    }
  }

  $saveButton.Add_Click({
    try {
      $keep = $script:saveCombo.SelectedIndex
      $id = New-SaveBackup $play 'manual'
      if ($id) { [System.Windows.Forms.MessageBox]::Show($form, "Saved as $id", 'Wii Sports Resort') | Out-Null }
      else { [System.Windows.Forms.MessageBox]::Show($form, 'There is no save yet to back up.', 'Wii Sports Resort') | Out-Null }
      Update-SaveRows $keep
    } catch {
      [System.Windows.Forms.MessageBox]::Show($form, $_.Exception.Message, 'Wii Sports Resort') | Out-Null
    }
  })

  Update-SaveRows
  Add-Row 'Save for this run' $script:saveCombo
  Add-Row '' $savePanel
  Add-Row '' $script:saveInfo
}

$buttons = New-Object System.Windows.Forms.FlowLayoutPanel
$buttons.AutoSize = $true
$buttons.FlowDirection = 'RightToLeft'
$buttons.Margin = New-Object System.Windows.Forms.Padding -ArgumentList 0, 12, 0, 0

$playButton = New-Object System.Windows.Forms.Button
$playButton.Text = 'Play'
$playButton.AutoSize = $true
$playButton.MinimumSize = New-Object System.Drawing.Size -ArgumentList 90, 0
$playButton.Add_Click({
  try {
    $settings.picture = $pictures[$pictureBox.SelectedIndex].Value
    $settings.fullscreen = if ($fullscreenBox.Checked) { 'yes' } else { 'no' }
    $settings.sound = if ($soundBox.Checked) { 'yes' } else { 'no' }
    $settings.motionplus = if ($motionPlusBox.Checked) { 'yes' } else { 'no' }
    # The combos were added in player order, one row each after the first four rows.
    for ($p = 1; $p -le 4; $p++) {
      $box = $grid.GetControlFromPosition(1, $p + 3)
      $settings["player$p"] = $box.SelectedItem
    }
    # The swing profile sits after the four player rows.
    $settings.profile = $grid.GetControlFromPosition(1, 8).SelectedItem
    $settings.framelimit = $grid.GetControlFromPosition(1, 9).SelectedItem
    Save-Config
    Apply-Controllers
    if ($script:saveCombo) {
      $choice = $script:saveChoices[$script:saveCombo.SelectedIndex]
      if ($choice -and $choice -ne 'current') { [void](Prepare-SaveForLaunch $play $choice) }
    }
    Start-Game
    $form.Close()
  } catch {
    [System.Windows.Forms.MessageBox]::Show($form, $_.Exception.Message, 'Wii Sports Resort') | Out-Null
  }
})

$closeButton = New-Object System.Windows.Forms.Button
$closeButton.Text = 'Close'
$closeButton.AutoSize = $true
$closeButton.MinimumSize = New-Object System.Drawing.Size -ArgumentList 90, 0
$closeButton.Add_Click({ $form.Close() })

$controlsButton = New-Object System.Windows.Forms.Button
$controlsButton.Text = 'Controls...'
$controlsButton.AutoSize = $true
$controlsButton.Add_Click({
  $text = @(
    'Buttons only — no motion needed',
    '',
    'Left hand on WASD is the swing pad:',
    '',
    '        +------------------+',
    '        |  W  swing forward |   bowl, throw, shoot, golf downswing',
    '  +-----+------------------+-----+',
    '  | A  swing left    swing right  D |   backhand / forehand (diagonals)',
    '  +-----+------------------+-----+',
    '        |  S  swing back   |   slice, chop, backswing',
    '        +------------------+',
    '',
    '  E / Enter / left click     A button — confirm',
    '  Backspace / right click    B button — back',
    '  X (hold while swinging)    soft swing — 45 % power, bowling touch',
    '  1 (hold it)                shake — pedal a bike, paddle a canoe',
    '  F / V                      lean left / right; hold it longer to lean further',
    '  Mouse                      pointer — menus, the sport map, aim',
    '  C / Z                      Nunchuk C / Z (Power Cruising)',
    '  F2 / F3                    next attachment / MotionPlus',
    '  F11 or Alt+Enter           full screen',
    '',
    'Controller',
    '  Right face button          A button — confirm, swing right',
    '  Bottom face / ZR           B button — back, swing left',
    '  D-pad                      the same four swings',
    '  Left bumper                soft swing',
    '  Left face / X              1 — shake',
    '  Left / right trigger       lean left / right',
    '  L / ZL                     Nunchuk C / Z (Power Cruising)',
    '  Start / Back               + / -',
    '  Guide / Home               Home'
  ) -join [Environment]::NewLine
  [System.Windows.Forms.MessageBox]::Show($form, $text, 'Wii Sports Resort controls') | Out-Null
})

$buttons.Controls.Add($playButton)
$buttons.Controls.Add($controlsButton)
$buttons.Controls.Add($closeButton)
$grid.Controls.Add($buttons, 0, $script:row)
$grid.SetColumnSpan($buttons, 2)
$form.AcceptButton = $playButton
$form.CancelButton = $closeButton

$form.Add_Shown({ $playButton.Focus() })
$form.ShowDialog() | Out-Null
