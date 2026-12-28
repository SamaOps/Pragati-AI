# Build Computer Didi (internally Pragati.exe) for the pilot laptops. Run from the pragya-app folder in PowerShell:
#   powershell -ExecutionPolicy Bypass -File tools\build_windows.ps1             -> dist\Pragati\ (folder, models included)
#   powershell -ExecutionPolicy Bypass -File tools\build_windows.ps1 -Installer  -> also dist\ComputerDidiSetup.exe + dist\usb\
#   add -Sign to sign Pragati.exe and the installer (needs PRAGATI_SIGN_PFX and PRAGATI_SIGN_PASSWORD;
#   without a code-signing certificate Windows shows "Unknown publisher" the first time).
param([switch]$Installer, [switch]$Sign)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

#   CI: set PRAGATI_PYTHON to the Python to use, and PRAGATI_VERSION to stamp the version (e.g. from the release tag).
if (-not (Test-Path .venv)) {
  if ($env:PRAGATI_PYTHON) { & $env:PRAGATI_PYTHON -m venv .venv } else { py -3.11 -m venv .venv }
}
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt -c requirements-windows.lock  # fixed versions: small updates
if ($LASTEXITCODE -ne 0) { throw "Installing the libraries failed" }

if (Test-Path tests) {
  .\.venv\Scripts\python -m unittest discover -s tests
  if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
}

# Refresh the school list shipped for laptops set up offline (keeps the old file if Sama's API is unreachable).
.\.venv\Scripts\python -m pragya.schools --write ui\content\schools.json
if ($LASTEXITCODE -ne 0) { Write-Host "School list not refreshed; using ui\content\schools.json as it is." }

# The version people see comes from the release tag (CI sets PRAGATI_VERSION from v0.1.2 -> 0.1.2);
# a local build uses the newest git tag. It is written into pragya\_stamp.py for the exe, then removed.
$version = if ($env:PRAGATI_VERSION) { $env:PRAGATI_VERSION } else { (.\.venv\Scripts\python -c "import pragya; print(pragya.__version__)").Trim() }
Set-Content "pragya\_stamp.py" "VERSION = `"$version`"" -Encoding utf8
$env:PRAGATI_VERSION = $version

.\.venv\Scripts\pyinstaller --noconfirm --clean --windowed --name Pragati `
  --icon "tools\installer\computer_didi.ico" `
  --add-data "ui;ui" `
  --collect-all vosk `
  --collect-all uiautomation `
  --collect-all onnxruntime `
  --collect-data faster_whisper `
  --hidden-import tkinter `
  --hidden-import webview.platforms.edgechromium `
  pragya\__main__.py
Remove-Item "pragya\_stamp.py" -ErrorAction SilentlyContinue

function Sign-File($path) {
  if (-not $env:PRAGATI_SIGN_PFX) { throw "-Sign needs PRAGATI_SIGN_PFX (path to the .pfx) and PRAGATI_SIGN_PASSWORD" }
  signtool sign /f $env:PRAGATI_SIGN_PFX /p $env:PRAGATI_SIGN_PASSWORD /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 $path
  if ($LASTEXITCODE -ne 0) { throw "Signing failed: $path" }
}
if ($Sign) { Sign-File "dist\Pragati\Pragati.exe" }

# The offline AI engine (llama.cpp's llama-server, CPU build). Without it, a laptop with no internet answers only from
# the answer bank ("llm: no llama-server binary" in pragya.log), even with the AI model on the pendrive.
# A fixed, checked version: llama.cpp's "latest" release on GitHub has no Windows files any more, and because the build
# only warned about it, 0.1.15 to 0.1.17 went out without the offline AI. An installer is never built without it now.
# To move to another version, change both lines (or set PRAGATI_LLAMA_TAG and PRAGATI_LLAMA_SHA256).
$llamaTag = if ($env:PRAGATI_LLAMA_TAG) { $env:PRAGATI_LLAMA_TAG } else { "b13304" }
$llamaSha = if ($env:PRAGATI_LLAMA_TAG) { $env:PRAGATI_LLAMA_SHA256 } else { "8faafd3b3c02daf102bfcfba21714a6299b1d71511fea34f28cf6c262e90dead" }
if (-not (Test-Path bin\llama\llama-server.exe)) {
  $llamaZip = "llama-$llamaTag-bin-win-cpu-x64.zip"
  try {
    if (-not $llamaSha) { throw "PRAGATI_LLAMA_TAG also needs PRAGATI_LLAMA_SHA256" }
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = "SilentlyContinue"  # the progress bar makes this download many times slower
    New-Item -ItemType Directory bin\llama -Force | Out-Null
    $zip = Join-Path $env:TEMP "pragati-llama-win.zip"
    Invoke-WebRequest "https://github.com/ggml-org/llama.cpp/releases/download/$llamaTag/$llamaZip" -OutFile $zip -UseBasicParsing
    $got = (Get-FileHash $zip -Algorithm SHA256).Hash
    if ($got -ne $llamaSha) { throw "$llamaZip has the wrong checksum: $got" }
    Expand-Archive $zip -DestinationPath bin\llama -Force
    Remove-Item $zip
    $exe = Get-ChildItem bin\llama -Recurse -Filter llama-server.exe | Select-Object -First 1
    if (-not $exe) { throw "llama-server.exe not in $llamaZip" }
    if ($exe.DirectoryName -ne (Resolve-Path bin\llama).Path) { Get-ChildItem $exe.DirectoryName | Move-Item -Destination bin\llama -Force }
    Get-ChildItem bin\llama -Recurse | Unblock-File
    Write-Host "Offline AI engine: llama.cpp $llamaTag"
  } catch {
    if ($Installer) { throw "Could not get llama-server: $_" }
    Write-Warning "Could not get llama-server ($_). Offline laptops will answer from the answer bank only."
  }
}

# llama-server needs Microsoft's Visual C++ runtime, which many school laptops do not have: ship it next to the exe.
if (Test-Path bin\llama\llama-server.exe) {
  foreach ($dll in "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll") {
    if (Test-Path "bin\llama\$dll") { continue }
    $from = Join-Path $env:SystemRoot "System32\$dll"
    if (Test-Path $from) { Copy-Item $from bin\llama\ }
    elseif ($Installer) { throw "$dll not found: install the Visual C++ runtime (https://aka.ms/vs/17/release/vc_redist.x64.exe) on this build machine" }
    else { Write-Warning "$dll not found: the offline AI will not start on laptops without the Visual C++ runtime." }
  }
}

# Every model file and its size, so each laptop can tell a half-copied pendrive from a good one.
if (Test-Path models) { .\.venv\Scripts\python tools\models_manifest.py models }

# Big files stay outside the exe so they can be updated without a rebuild.
foreach ($d in "models", "bin") {
  if (Test-Path $d) { Copy-Item $d "dist\Pragati\$d" -Recurse -Force }
  else { Write-Warning "$d\ not found: Pragati will run without it (see README, 'Models')" }
}
if (Test-Path pragya.config.json) { Copy-Item pragya.config.json dist\Pragati\ }
Write-Host "Done: dist\Pragati\Pragati.exe (version $version)"

if ($Installer) {
  # Never ship an installer without a working offline AI engine.
  $llama = "dist\Pragati\bin\llama\llama-server.exe"
  if (-not (Test-Path $llama)) { throw "$llama is missing: not building an installer without the offline AI" }
  $p = Start-Process (Resolve-Path $llama).Path -ArgumentList "--version" -Wait -PassThru -WindowStyle Hidden
  if ($p.ExitCode -ne 0) { throw "$llama does not start (exit $($p.ExitCode))" }

  $iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
  if (-not $iscc) { throw "Inno Setup 6 not found. Install it from jrsoftware.org, then run again." }
  & $iscc tools\installer\pragati.iss
  if ($LASTEXITCODE -ne 0) { throw "Installer build failed" }
  if ($Sign) { Sign-File "dist\ComputerDidiSetup.exe" }

  # Small auto-updates: the list of this build's files (published with the release), and a patch installer for each
  # older release whose list is in the folder PRAGATI_PREV_LISTS (<version>.json). A laptop downloads the one patch
  # made for its own version, however many releases it missed, instead of the full installer (over 200 MB).
  .\.venv\Scripts\python tools\release_files.py list dist\Pragati dist\files.json
  if ($LASTEXITCODE -ne 0) { throw "Could not list the build's files" }
  if ($env:PRAGATI_PREV_LISTS -and (Test-Path $env:PRAGATI_PREV_LISTS)) {
    $patches = @(.\.venv\Scripts\python tools\release_files.py patches $env:PRAGATI_PREV_LISTS dist\Pragati dist\patches)
    if ($LASTEXITCODE -ne 0) { throw "Making the small updates failed: $patches" }
    foreach ($line in $patches) {
      $from, $mb = $line.Trim() -split " "
      # "ComputerDidiUpdate" sorts after "ComputerDidiSetup": see PATCH_NAMES in pragya/updater.py.
      $patchName = "ComputerDidiUpdate-$from-to-$version"
      $env:PRAGATI_APP_SRC = (Resolve-Path "dist\patches\$from\src").Path
      $env:PRAGATI_PATCH_FILES = (Resolve-Path "dist\patches\$from\base.txt").Path
      $env:PRAGATI_PATCH_BASE = $from
      $env:PRAGATI_SETUP_NAME = $patchName
      & $iscc /Q tools\installer\pragati.iss
      if ($LASTEXITCODE -ne 0) { throw "Patch installer build failed: $patchName" }
      if ($Sign) { Sign-File "dist\$patchName.exe" }
      Write-Host "Done: dist\$patchName.exe ($([math]::Round((Get-Item "dist\$patchName.exe").Length / 1MB, 1)) MB to download)"
    }
    Remove-Item Env:PRAGATI_APP_SRC, Env:PRAGATI_PATCH_FILES, Env:PRAGATI_PATCH_BASE, Env:PRAGATI_SETUP_NAME -ErrorAction SilentlyContinue
  }

  # A ready-to-copy USB folder: setup + models + settings (+ offline WebView2 if you put it in bin\).
  $usb = "dist\usb"
  if (Test-Path $usb) { Remove-Item $usb -Recurse -Force }
  New-Item -ItemType Directory $usb | Out-Null
  Copy-Item dist\ComputerDidiSetup.exe $usb
  if (Test-Path models) {
    Copy-Item models "$usb\models" -Recurse
    Get-ChildItem "$usb\models" -Recurse -Force -Include "._*", ".DS_Store" | Remove-Item -Force -ErrorAction SilentlyContinue
  }
  if (Test-Path pragya.config.json) { Copy-Item pragya.config.json $usb }
  if (Test-Path bin\MicrosoftEdgeWebView2RuntimeInstallerX64.exe) { Copy-Item bin\MicrosoftEdgeWebView2RuntimeInstallerX64.exe $usb }
  Write-Host "Done: $usb  -> copy this folder to a USB stick and run ComputerDidiSetup.exe on each laptop."
}
Write-Host "Before the pilot, on one real laptop: Pragati.exe --pilot-check  (or: python -m pragya --pilot-check)"
