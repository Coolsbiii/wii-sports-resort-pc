# Wii Sports Resort launcher: one big Play button, one picture-quality switch, and
# everything else tucked behind "More settings". The settings are kept in launcher.ini
# beside this script; the controller attachments and the MotionPlus switch are written into
# controllers.ini, so nothing is hand-edited. Defaults: 4x picture (sharpest), windowed,
# sound on, MotionPlus on every remote, 60 fps (the game's own rate), no attachment.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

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
  @{ Label = 'Fastest (1x)'; Value = '1' },
  @{ Label = 'Light (2x)'; Value = '2/1' },
  @{ Label = 'Medium (2.5x)'; Value = '5/2' },
  @{ Label = 'Sharp (3x)'; Value = '3/1' },
  @{ Label = 'Sharpest (4x)'; Value = '4' }
)
$attachments = @('none', 'nunchuk', 'classic')
$profiles = @('default', 'tennis', 'bowl', 'golf', 'sword', 'spin')
$framerates = @('60', '30', '0')
$filters = @('off', 'fxaa', 'sharp', 'fxaa+sharp')

$settings = @{
  picture = '4'
  fullscreen = 'no'
  sound = 'yes'
  motionplus = 'yes'
  profile = 'default'
  framelimit = '60'
  filter = 'off'
  player1 = 'none'
  player2 = 'none'
  player3 = 'none'
  player4 = 'none'
}

# The save action picked in "More settings" (kept beside the save combo's controls).
$script:saveChoices = @('current')
$script:saveChoice = 'current'
$script:saveCombo = $null
$script:saveInfo = $null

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
      'filter'     { if ($filters -contains $value) { $settings.filter = $value } }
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
    "framelimit = $($settings.framelimit)",
    "# filter is WII_RECOMP_FILTER: off, fxaa, sharp or fxaa+sharp.",
    "filter = $($settings.filter)"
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
  if (-not (Test-Path $exe)) {
    throw "The game engine (wii-recomp.exe) isn't in this folder.`n`nExtract the whole download again, keeping every file in the same folder, then open Launch.bat."
  }
  $gamesDir = Join-Path $play 'games'
  $game = $null
  if (Test-Path $gamesDir) {
    $game = Get-ChildItem $gamesDir -Filter '*.wrd' -ErrorAction SilentlyContinue | Select-Object -First 1
  }
  if (-not $game) {
    throw "The game data (games\RZTE01.wrd) isn't in this folder.`n`nExtract the whole download again, keeping every file in the same folder, then open Launch.bat."
  }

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
  # Picture filter: the runtime's WII_RECOMP_FILTER (off, fxaa, sharp, fxaa+sharp).
  if ($settings.filter -ne 'off') { $env:WII_RECOMP_FILTER = $settings.filter }
  else { Remove-Item Env:\WII_RECOMP_FILTER -ErrorAction SilentlyContinue }
  if ($settings.fullscreen -eq 'yes') { $env:WII_RECOMP_FULLSCREEN = '1' }
  else { Remove-Item Env:\WII_RECOMP_FULLSCREEN -ErrorAction SilentlyContinue }
  if ($settings.sound -eq 'no') { $env:WII_RECOMP_MUTE = '1' }
  else { Remove-Item Env:\WII_RECOMP_MUTE -ErrorAction SilentlyContinue }

  Start-Process -FilePath $exe -ArgumentList "games\$($game.Name)" -WorkingDirectory $play
}

# The small message box every error and the controls card go through.
function Show-Message([string]$text, [string]$title = 'Wii Sports Resort') {
  [System.Windows.Forms.MessageBox]::Show($text, $title) | Out-Null
}

# The controls card: what every key and button does, written for someone who has never
# played a Wii game on a PC.
function Get-ControlsText {
  return @(
    'Buttons only - no motion needed',
    '',
    'You need just the mouse and a few keys. (A controller works too.)',
    '',
    '  Mouse                      point at things, aim',
    '  E or Enter or left click   A button - confirm, forehand, swing right',
    '  Backspace or right click   B button - back, backhand, swing left',
    '  W / A / S / D              swings: forward / left / back / right',
    '                             (golf, bowling, sword, basketball, table tennis...)',
    '  X (hold while swinging)    soft swing - 45 % power, gentle bowling',
    '  1 (hold it)                shake - pedal a bike, paddle a canoe',
    '  F / V (hold to lean more)  lean left / right',
    '  C / Z                      Nunchuk C / Z (Power Cruising)',
    '  F11 or Alt+Enter           full screen',
    '  F2 / F3                    next attachment / MotionPlus on-off',
    '',
    'Controller',
    '  Right face button          A - confirm, swing right',
    '  Bottom face / ZR           B - back, swing left',
    '  D-pad                      the four swings',
    '  Left bumper                soft swing',
    '  Left face / X              1 - shake',
    '  Left / right trigger       lean left / right',
    '  Start / Back               + / -',
    '',
    'The first time: the opening skydive plays once. On the title screen',
    'press A and B together (E and Backspace), then point at a sport',
    'with the mouse and click it.'
  ) -join [Environment]::NewLine
}

function New-FlatButton([string]$text, [System.Drawing.Color]$back, [System.Drawing.Color]$hover, [System.Drawing.Color]$fore, [System.Drawing.Font]$font, [int]$x, [int]$y, [int]$w, [int]$h) {
  $b = New-Object System.Windows.Forms.Button
  $b.Text = $text
  $b.FlatStyle = 'Flat'
  $b.FlatAppearance.BorderSize = 0
  $b.FlatAppearance.MouseOverBackColor = $hover
  $b.FlatAppearance.MouseDownBackColor = $hover
  $b.BackColor = $back
  $b.ForeColor = $fore
  $b.Font = $font
  $b.Location = New-Object System.Drawing.Point -ArgumentList $x, $y
  $b.Size = New-Object System.Drawing.Size -ArgumentList $w, $h
  $b.Cursor = [System.Windows.Forms.Cursors]::Hand
  $b.UseVisualStyleBackColor = $false
  return $b
}

function New-Choice([string]$selected, [string[]]$options, [int]$width = 240) {
  $box = New-Object System.Windows.Forms.ComboBox
  $box.DropDownStyle = 'DropDownList'
  $box.Width = $width
  $box.Font = New-Object System.Drawing.Font('Segoe UI', 10)
  # The items go in first: setting SelectedIndex on an empty combo throws ("Value of '0'
  # is not valid for 'SelectedIndex'") and the launcher never opens.
  for ($i = 0; $i -lt $options.Count; $i++) { [void]$box.Items.Add($options[$i]) }
  if ($box.Items.Count -gt 0) { $box.SelectedIndex = 0 }
  for ($i = 0; $i -lt $options.Count; $i++) {
    if ($options[$i] -eq $selected) { $box.SelectedIndex = $i }
  }
  return $box
}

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

function Add-DlgRow([string]$text, $control) {
  $label = New-Object System.Windows.Forms.Label
  $label.Text = $text
  $label.AutoSize = $true
  $label.ForeColor = $script:ink
  $label.Margin = New-Object System.Windows.Forms.Padding -ArgumentList 0, 6, 18, 6
  $control.Margin = New-Object System.Windows.Forms.Padding -ArgumentList 0, 4, 0, 4
  $script:dlgGrid.Controls.Add($label, 0, $script:dlgRow)
  $script:dlgGrid.Controls.Add($control, 1, $script:dlgRow)
  $script:dlgRow += 1
}

# Everything the home screen leaves out: sound, MotionPlus, the remotes' attachments, the
# swing profile, the frame rate and the save data. Each has a good default; Done saves them.
function Show-MoreSettings {
  $dlg = New-Object System.Windows.Forms.Form
  $dlg.Text = 'Wii Sports Resort - more settings'
  $dlg.StartPosition = 'CenterParent'
  $dlg.FormBorderStyle = 'FixedDialog'
  $dlg.MaximizeBox = $false
  $dlg.AutoSize = $true
  $dlg.AutoSizeMode = 'GrowAndShrink'
  $dlg.BackColor = $script:page
  $dlg.Padding = New-Object System.Windows.Forms.Padding -ArgumentList 16
  $dlg.Font = New-Object System.Drawing.Font('Segoe UI', 10)

  $script:dlgGrid = New-Object System.Windows.Forms.TableLayoutPanel
  $script:dlgGrid.ColumnCount = 2
  $script:dlgGrid.AutoSize = $true
  $script:dlgGrid.AutoSizeMode = 'GrowAndShrink'
  $dlg.Controls.Add($script:dlgGrid)
  $script:dlgRow = 0

  $soundBox = New-Object System.Windows.Forms.CheckBox
  $soundBox.Text = 'Sound'
  $soundBox.AutoSize = $true
  $soundBox.Checked = ($settings.sound -eq 'yes')

  $motionPlusBox = New-Object System.Windows.Forms.CheckBox
  $motionPlusBox.Text = 'MotionPlus on every remote (this game needs it)'
  $motionPlusBox.AutoSize = $true
  $motionPlusBox.Checked = ($settings.motionplus -eq 'yes')

  $playerBoxes = @()
  for ($p = 1; $p -le 4; $p++) {
    $playerBoxes += (New-Choice $settings["player$p"] $attachments 200)
  }
  $profileBox = New-Choice $settings.profile $profiles 200
  $frameBox = New-Choice $settings.framelimit $framerates 200
  $filterBox = New-Choice $settings.filter $filters 200

  Add-DlgRow '' $soundBox
  Add-DlgRow '' $motionPlusBox
  for ($p = 1; $p -le 4; $p++) { Add-DlgRow "Player $p remote" $playerBoxes[$p - 1] }
  Add-DlgRow 'Swing profile' $profileBox
  Add-DlgRow 'Frame rate (60, 30, 0 = unlimited)' $frameBox
  Add-DlgRow 'Picture filter (off, fxaa, sharp, fxaa+sharp)' $filterBox

  # Save data: pick what the next Play starts from (the current save, a backup to restore,
  # or a fresh Wii save) and back up on demand. Restoring or starting fresh always backs
  # up and checks the current save first.
  $script:saveCombo = $null
  $script:saveInfo = $null
  if (Get-Command Get-SaveBackups -ErrorAction SilentlyContinue) {
    $script:saveCombo = New-Object System.Windows.Forms.ComboBox
    $script:saveCombo.DropDownStyle = 'DropDownList'
    $script:saveCombo.Width = 300

    $script:saveInfo = New-Object System.Windows.Forms.Label
    $script:saveInfo.AutoSize = $true
    $script:saveInfo.ForeColor = $script:muted

    $saveButton = New-FlatButton 'Back up save now' $script:grey $script:greyHover $script:ink (New-Object System.Drawing.Font('Segoe UI', 9.5)) 0 0 160 32
    $savePanel = New-Object System.Windows.Forms.FlowLayoutPanel
    $savePanel.AutoSize = $true
    $savePanel.Controls.Add($saveButton)

    $saveButton.Add_Click({
      try {
        $keep = $script:saveCombo.SelectedIndex
        $id = New-SaveBackup $play 'manual'
        if ($id) { Show-Message "Saved as $id" } else { Show-Message 'There is no save yet to back up.' }
        Update-SaveRows $keep
      } catch {
        Show-Message $_.Exception.Message
      }
    })

    Update-SaveRows
    Add-DlgRow 'Save for this run' $script:saveCombo
    Add-DlgRow '' $savePanel
    Add-DlgRow '' $script:saveInfo
  }

  $doneButton = New-FlatButton 'Done' $script:green $script:greenHover $script:white (New-Object System.Drawing.Font('Segoe UI', 10.5, [System.Drawing.FontStyle]::Bold)) 0 0 120 36
  $doneRow = New-Object System.Windows.Forms.FlowLayoutPanel
  $doneRow.AutoSize = $true
  $doneRow.FlowDirection = 'RightToLeft'
  $doneRow.Margin = New-Object System.Windows.Forms.Padding -ArgumentList 0, 14, 0, 0
  $doneRow.Controls.Add($doneButton)
  $script:dlgGrid.Controls.Add($doneRow, 0, $script:dlgRow)
  $script:dlgGrid.SetColumnSpan($doneRow, 2)

  $doneButton.Add_Click({
    try {
      $settings.sound = if ($script:dlgSoundBox.Checked) { 'yes' } else { 'no' }
      $settings.motionplus = if ($script:dlgMotionBox.Checked) { 'yes' } else { 'no' }
      for ($p = 1; $p -le 4; $p++) { $settings["player$p"] = $script:dlgPlayers[$p - 1].SelectedItem }
      $settings.profile = $script:dlgProfileBox.SelectedItem
      $settings.framelimit = $script:dlgFrameBox.SelectedItem
      $settings.filter = $script:dlgFilterBox.SelectedItem
      if ($script:saveCombo -and $script:saveCombo.SelectedIndex -ge 0 -and $script:saveCombo.SelectedIndex -lt $script:saveChoices.Count) {
        $script:saveChoice = $script:saveChoices[$script:saveCombo.SelectedIndex]
      }
      Save-Config
      $script:dlgForm.Close()
    } catch {
      Show-Message $_.Exception.Message
    }
  })

  $script:dlgForm = $dlg
  $script:dlgSoundBox = $soundBox
  $script:dlgMotionBox = $motionPlusBox
  $script:dlgPlayers = $playerBoxes
  $script:dlgProfileBox = $profileBox
  $script:dlgFrameBox = $frameBox
  $script:dlgFilterBox = $filterBox
  $dlg.AcceptButton = $doneButton
  $dlg.Add_Shown({ $this.AcceptButton.Focus() })
  $dlg.ShowDialog() | Out-Null
}

Read-Config

# The colours of the window.
$ink = [System.Drawing.Color]::FromArgb(17, 24, 39)
$muted = [System.Drawing.Color]::FromArgb(100, 116, 139)
$page = [System.Drawing.Color]::FromArgb(241, 245, 249)
$sea = [System.Drawing.Color]::FromArgb(12, 74, 130)
$seaSoft = [System.Drawing.Color]::FromArgb(191, 219, 254)
$green = [System.Drawing.Color]::FromArgb(22, 163, 74)
$greenHover = [System.Drawing.Color]::FromArgb(21, 128, 61)
$grey = [System.Drawing.Color]::FromArgb(226, 232, 240)
$greyHover = [System.Drawing.Color]::FromArgb(203, 213, 225)
$white = [System.Drawing.Color]::White

$form = New-Object System.Windows.Forms.Form
$form.Text = 'Wii Sports Resort'
$form.ClientSize = New-Object System.Drawing.Size -ArgumentList 560, 512
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedSingle'
$form.MaximizeBox = $false
$form.BackColor = $page
$form.Font = New-Object System.Drawing.Font('Segoe UI', 10.5)

# Header: the game's name and what this is, in one line.
$header = New-Object System.Windows.Forms.Panel
$header.Location = New-Object System.Drawing.Point -ArgumentList 0, 0
$header.Size = New-Object System.Drawing.Size -ArgumentList 560, 104
$header.BackColor = $sea
$form.Controls.Add($header)

$titleLabel = New-Object System.Windows.Forms.Label
$titleLabel.Text = 'Wii Sports Resort'
$titleLabel.Font = New-Object System.Drawing.Font('Segoe UI', 24, [System.Drawing.FontStyle]::Bold)
$titleLabel.ForeColor = $white
$titleLabel.AutoSize = $true
$titleLabel.Location = New-Object System.Drawing.Point -ArgumentList 24, 12
$header.Controls.Add($titleLabel)

$subtitleLabel = New-Object System.Windows.Forms.Label
$subtitleLabel.Text = 'Native PC port  -  buttons only, no motion needed'
$subtitleLabel.Font = New-Object System.Drawing.Font('Segoe UI', 10.5)
$subtitleLabel.ForeColor = $seaSoft
$subtitleLabel.AutoSize = $true
$subtitleLabel.Location = New-Object System.Drawing.Point -ArgumentList 26, 68
$header.Controls.Add($subtitleLabel)

# The one thing to press.
$playButton = New-FlatButton 'Play' $green $greenHover $white (New-Object System.Drawing.Font('Segoe UI', 22, [System.Drawing.FontStyle]::Bold)) 24 124 512 72
$form.Controls.Add($playButton)

$hintLabel = New-Object System.Windows.Forms.Label
$hintLabel.Text = 'Press Enter or click Play. The game opens in its own window.'
$hintLabel.Font = New-Object System.Drawing.Font('Segoe UI', 9.5)
$hintLabel.ForeColor = $muted
$hintLabel.AutoSize = $true
$hintLabel.Location = New-Object System.Drawing.Point -ArgumentList 26, 204
$form.Controls.Add($hintLabel)

# The card with the two settings a beginner might touch.
$card = New-Object System.Windows.Forms.Panel
$card.Location = New-Object System.Drawing.Point -ArgumentList 24, 236
$card.Size = New-Object System.Drawing.Size -ArgumentList 512, 168
$card.BackColor = $white
$form.Controls.Add($card)

$qualityLabel = New-Object System.Windows.Forms.Label
$qualityLabel.Text = 'Picture quality'
$qualityLabel.Font = New-Object System.Drawing.Font('Segoe UI', 10.5, [System.Drawing.FontStyle]::Bold)
$qualityLabel.ForeColor = $ink
$qualityLabel.AutoSize = $true
$qualityLabel.Location = New-Object System.Drawing.Point -ArgumentList 20, 16
$card.Controls.Add($qualityLabel)

$pictureBox = New-Object System.Windows.Forms.ComboBox
$pictureBox.DropDownStyle = 'DropDownList'
$pictureBox.Width = 250
$pictureBox.Location = New-Object System.Drawing.Point -ArgumentList 20, 42
$pictureBox.Font = New-Object System.Drawing.Font('Segoe UI', 10)
foreach ($option in $pictures) { [void]$pictureBox.Items.Add($option.Label) }
$pictureBox.SelectedIndex = 0
for ($i = 0; $i -lt $pictures.Count; $i++) {
  if ($pictures[$i].Value -eq $settings.picture) { $pictureBox.SelectedIndex = $i }
}
$card.Controls.Add($pictureBox)

$qualityNote = New-Object System.Windows.Forms.Label
$qualityNote.Text = 'Sharpest looks best. Pick a lower one if the game runs slowly.'
$qualityNote.Font = New-Object System.Drawing.Font('Segoe UI', 8.5)
$qualityNote.ForeColor = $muted
$qualityNote.Location = New-Object System.Drawing.Point -ArgumentList 286, 40
$qualityNote.Size = New-Object System.Drawing.Size -ArgumentList 210, 44
$card.Controls.Add($qualityNote)

$fullscreenBox = New-Object System.Windows.Forms.CheckBox
$fullscreenBox.Text = 'Start in full screen (F11 or Alt+Enter switches while playing)'
$fullscreenBox.Font = New-Object System.Drawing.Font('Segoe UI', 10)
$fullscreenBox.ForeColor = $ink
$fullscreenBox.AutoSize = $true
$fullscreenBox.Checked = ($settings.fullscreen -eq 'yes')
$fullscreenBox.Location = New-Object System.Drawing.Point -ArgumentList 20, 90
$card.Controls.Add($fullscreenBox)

$controlsButton = New-FlatButton 'Controls...' $grey $greyHover $ink (New-Object System.Drawing.Font('Segoe UI', 10)) 20 120 150 36
$card.Controls.Add($controlsButton)

$moreButton = New-FlatButton 'More settings...' $grey $greyHover $ink (New-Object System.Drawing.Font('Segoe UI', 10)) 182 120 160 36
$card.Controls.Add($moreButton)

$closeButton = New-FlatButton 'Close' $grey $greyHover $ink (New-Object System.Drawing.Font('Segoe UI', 10)) 354 120 138 36
$card.Controls.Add($closeButton)

$tipLabel = New-Object System.Windows.Forms.Label
$tipLabel.Text = 'First time? The opening skydive plays once, then press A and B together (E and Backspace) on the title. Point with the mouse and click to pick a sport.'
$tipLabel.Font = New-Object System.Drawing.Font('Segoe UI', 9)
$tipLabel.ForeColor = $muted
$tipLabel.Location = New-Object System.Drawing.Point -ArgumentList 26, 420
$tipLabel.Size = New-Object System.Drawing.Size -ArgumentList 508, 64
$form.Controls.Add($tipLabel)

$controlsButton.Add_Click({
  try { Show-Message (Get-ControlsText) 'Wii Sports Resort controls' } catch { Show-Message $_.Exception.Message }
})

$closeButton.Add_Click({ $form.Close() })

$moreButton.Add_Click({
  try { Show-MoreSettings } catch { Show-Message $_.Exception.Message }
})

$playButton.Add_Click({
  try {
    $settings.picture = $pictures[$pictureBox.SelectedIndex].Value
    $settings.fullscreen = if ($fullscreenBox.Checked) { 'yes' } else { 'no' }
    Save-Config
    Apply-Controllers
    if ($script:saveChoice -and $script:saveChoice -ne 'current') {
      [void](Prepare-SaveForLaunch $play $script:saveChoice)
    }
    Start-Game
    $form.Close()
  } catch {
    Show-Message $_.Exception.Message
  }
})

$form.AcceptButton = $playButton
$form.CancelButton = $closeButton
$form.Add_Shown({ $playButton.Focus() })
$form.ShowDialog() | Out-Null
