# Builds the native Windows build of Wii Sports Resort from a Wii disc image.
#
#   .\scripts\setup-windows.ps1                  # downloads the USA disc named in game.json
#   .\scripts\setup-windows.ps1 -Disc "D:\game.rvz"   # uses your own disc image
#
# Output: play\ — wii-recomp.exe with its DLLs, games\RZTE01.wrd, play\Play.bat
param(
  [string]$Disc = "",
  [switch]$Fetch
)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $PSScriptRoot
Set-Location $here
$game = Get-Content "$here\game.json" -Raw | ConvertFrom-Json
$id = $game.id

# 1. Tools: MSYS2's CLANG64 clang toolchain and libraries, Python 3, Git.
$msys = if ($env:MSYS2_ROOT) { $env:MSYS2_ROOT } else { "C:\msys64" }
if (-not (Test-Path "$msys\usr\bin\bash.exe")) {
  throw "MSYS2 isn't in $msys. Install it from https://www.msys2.org (or: winget install MSYS2.MSYS2) and run this again."
}
$env:MSYS2_ROOT = $msys
Write-Host "Installing the build packages into MSYS2 (clang, ninja, GLFW, SDL3, Vulkan, shaderc)..."
$env:MSYSTEM = "CLANG64"
& "$msys\usr\bin\bash.exe" -lc "pacman -S --needed --noconfirm mingw-w64-clang-x86_64-clang mingw-w64-clang-x86_64-lld mingw-w64-clang-x86_64-binutils mingw-w64-clang-x86_64-ninja mingw-w64-clang-x86_64-glfw mingw-w64-clang-x86_64-sdl3 mingw-w64-clang-x86_64-vulkan-headers mingw-w64-clang-x86_64-vulkan-loader mingw-w64-clang-x86_64-shaderc"
if ($LASTEXITCODE) { throw "pacman failed" }
$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { throw "Python 3 is missing: winget install Python.Python.3.12" }
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw "Git is missing: winget install Git.Git" }

# 2. The disc: fetch the one in game.json or take the given file.
$sha1 = $game.disc.sha1
if ($Disc) {
  if (-not (Test-Path $Disc)) { throw "Can't find the disc image $Disc" }
} elseif ($Fetch) {
  New-Item -ItemType Directory -Force "$here\disc" | Out-Null
  $archive = "$here\disc\$id.archive"
  $ok = (Test-Path $archive) -and ((Get-FileHash $archive -Algorithm SHA1).Hash -ieq $sha1)
  if (-not $ok) {
    Write-Host "Downloading the disc image..."
    # Resume across attempts. An attempt ends after 20 min or when the speed drops below
    # 200 KB/s for 30 s (a crawling connection that would otherwise run for hours).
    for ($attempt = 1; $attempt -le 8; $attempt++) {
      & curl.exe -fL -C - --max-time 1200 --speed-limit 200000 --speed-time 30 -o $archive $game.disc.source
      if ($LASTEXITCODE -eq 0) {
        $ok = (Get-FileHash $archive -Algorithm SHA1).Hash -ieq $sha1
        if ($ok) { break }
      }
      Write-Host "Download attempt $attempt failed, retrying in 10 s..."
      Start-Sleep 10
    }
  }
  if (-not $ok) { throw "The disc archive doesn't match the SHA-1 in game.json" }
  Write-Host "Disc archive SHA-1 checks out."
  if ($game.disc.source -match '\.zip$') {
    Write-Host "Unpacking the disc archive..."
    $raw = "$here\disc\raw"
    if (Test-Path $raw) { Remove-Item -Recurse -Force $raw }
    Expand-Archive -Path $archive -DestinationPath $raw -Force
    $img = Get-ChildItem $raw -Recurse -File | Where-Object { $_.Extension -in '.iso', '.rvz', '.wbfs', '.gcz', '.wia' } | Select-Object -First 1
    if (-not $img) { throw "No disc image inside the zip ($archive)" }
    $Disc = $img.FullName
  } elseif ($game.disc.source -match '\.7z$') {
    # The archive.org copy of the USA disc is a 7z holding one WBFS image.
    Write-Host "Unpacking the 7z disc archive..."
    $sevenZip = "C:\Program Files\7-Zip\7z.exe"
    if (-not (Test-Path $sevenZip)) { $sevenZip = (Get-Command 7z -ErrorAction SilentlyContinue).Source }
    if (-not $sevenZip) { throw "7-Zip is needed to unpack $archive (winget install 7zip.7zip)" }
    $raw = "$here\disc\raw"
    if (Test-Path $raw) { Remove-Item -Recurse -Force $raw }
    & $sevenZip x -y "-o$raw" $archive | Out-Null
    if ($LASTEXITCODE) { throw "Unpacking the 7z disc archive failed" }
    $img = Get-ChildItem $raw -Recurse -File | Where-Object { $_.Extension -in '.iso', '.rvz', '.wbfs', '.gcz', '.wia' } | Select-Object -First 1
    if (-not $img) { throw "No disc image inside the 7z ($archive)" }
    $Disc = $img.FullName
  } else {
    $Disc = $archive
  }
} else {
  throw "Give -Disc <path to your disc image> or -Fetch to download the USA disc."
}

# 3. The runtime (the Wii console rebuilt as native software), at the tested commit.
$runtime = "$here\build\runtime"
if (-not (Test-Path "$runtime\.git")) { git clone --quiet $game.runtime.repository $runtime }
git -C $runtime fetch --quiet origin
git -C $runtime checkout --quiet $game.runtime.commit
if ($LASTEXITCODE) { throw "Couldn't check out the runtime" }
# The pinned runtime predates the 2 GB .wrd fix (mingw-w64 stat() returns EOVERFLOW
# without FILE_OFFSET_BITS=64); patch it in place, idempotently.
& $python "$here\scripts\patch-runtime.py" $runtime
if ($LASTEXITCODE) { throw "patch-runtime failed" }
# HD texture loader and button swings: extra runtime sources; build_file.py compiles every runtime\*.c.
Copy-Item "$here\runtime-extra\hd_textures.c", "$here\runtime-extra\hd_textures.h", "$here\runtime-extra\stb_image.h" -Destination "$runtime\recomp\runtime" -Force
Copy-Item "$here\runtime-extra\wsr_swing.c", "$here\runtime-extra\wsr_swing.h" -Destination "$runtime\recomp\runtime" -Force

# 4. Extract the disc to a folder, translate the disc's PowerPC code to C, compile it
#    and pack it as one .wrd image.
if ($game.title_folder -and (Test-Path "$here\profile.txt")) {
  $data = "$runtime\recomp\build\title-data\$($game.title_folder)"
  if (-not (Test-Path "$data\profile.txt")) {
    New-Item -ItemType Directory -Force $data | Out-Null
    Copy-Item "$here\profile.txt" $data
  }
}
$discDir = "$here\build\disc"
& $python "$runtime\recomp\tools\extract_disc.py" $Disc --into $discDir --force
if ($LASTEXITCODE) { throw "Extracting the disc failed" }
if (Test-Path "$here\disc\raw") { Remove-Item -Recurse -Force "$here\disc\raw" }
$add = @("$runtime\recomp\tools\add_game.py", $discDir)
if ($game.fifo_breakpoints) { $add += "--fifo-breakpoints" }
if ($game.scale) { $add += @("--scale", $game.scale) }
& $python @add
if ($LASTEXITCODE) { throw "Building the game failed; see the messages above" }

$gotBoot = "$discDir\sys\boot.bin"
if (Test-Path $gotBoot) {
  $got = [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($gotBoot)[0..5])
  if ($got -ne $id) { Write-Warning "Your disc is $got; this port is configured for $id. It may still work." }
}

# 5. A folder you can play from: the console, the DLLs it loads, the game and a starter.
$play = "$here\play"
if (Test-Path $play) { Remove-Item -Recurse -Force $play }
New-Item -ItemType Directory -Force "$play\games" | Out-Null
Copy-Item "$runtime\recomp\build\wii-recomp.exe" $play -Force
$skip = "kernel32|user32|gdi32|shell32|advapi32|ole32|oleaut32|winmm|ws2_32|vulkan-1|setupapi|imm32|version|ntdll|msvcrt|hid|cfgmgr32|dwmapi|uxtheme|bcrypt|opengl32|api-ms-"
$queue = [Collections.Generic.Queue[string]]::new()
$queue.Enqueue("$play\wii-recomp.exe")
$seen = @{}
$objdump = "$msys\clang64\bin\objdump.exe"
while ($queue.Count) {
  $file = $queue.Dequeue()
  foreach ($line in (& $objdump -p $file | Select-String "DLL Name: (.+)$")) {
    $dll = $line.Matches[0].Groups[1].Value.Trim()
    if ($seen[$dll.ToLower()] -or $dll -match "^($skip)" -or -not (Test-Path "$msys\clang64\bin\$dll")) { continue }
    $seen[$dll.ToLower()] = 1
    Copy-Item "$msys\clang64\bin\$dll" $play -Force
    $queue.Enqueue("$msys\clang64\bin\$dll")
  }
}
Copy-Item "$runtime\games\$id.wrd" "$play\games\" -Force
$playBat = @"
@echo off
cd /d "%~dp0"
wii-recomp.exe "games\$id.wrd" %* > log.txt 2>&1
if errorlevel 1 (
  echo.
  echo The game stopped. Output:
  type log.txt
  echo.
  echo Copy the lines above when asking for help.
  pause
)
"@
Set-Content "$play\Play.bat" $playBat -Encoding ASCII

$debugBat = @"
@echo off
cd /d "%~dp0"
echo Running wii-recomp.exe games\$id.wrd ...
wii-recomp.exe "games\$id.wrd" %*
echo.
echo Exit code: %errorlevel%
pause
"@
Set-Content "$play\Play (debug).bat" $debugBat -Encoding ASCII
Copy-Item "$here\scripts\launcher\Launch.ps1" "$play\Launch.ps1" -Force
Copy-Item "$here\scripts\launcher\Launch.bat" "$play\Launch.bat" -Force
Copy-Item "$here\scripts\controllers.ini" "$play\controllers.ini" -Force
Copy-Item "$here\scripts\Saves.ps1" "$play\Saves.ps1" -Force
Copy-Item "$here\scripts\saves-cli.ps1" "$play\saves-cli.ps1" -Force
Copy-Item "$here\scripts\saves.py" "$play\saves.py" -Force
New-Item -ItemType Directory -Force "$play\mods\textures" | Out-Null
Copy-Item "$here\runtime-extra\HD-TEXTURES.md" "$play\HD-TEXTURES.txt" -Force

Write-Host ""
Write-Host "Done. Double-click $play\Launch.bat and press Play ($play\Play.bat starts the game straight away)."
Write-Host "Picture quality and full screen are on the first window; more settings are behind More settings."
Write-Host "Controls are written to play\controllers.ini on the first start (E = A, mouse = pointer, WASD = swings)."
